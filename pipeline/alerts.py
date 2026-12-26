"""Debounced, stateful driving-behavior alert engine."""

from typing import Dict, List, Optional, Tuple

SEVERITY_INFO = "INFO"
SEVERITY_WARNING = "WARNING"
SEVERITY_CRITICAL = "CRITICAL"


class AlertEngine:
    """
    Reduces false-positive alert storms by requiring:
      - minimum track age before firing behavior/speed alerts
      - consecutive-frame persistence for noisy conditions
      - ignoring stationary/parked vehicles (jitter protection)
      - configurable or auto-inferred dominant flow direction
      - per-(track_id, alert_type) cooldown / deduplication
    """

    def __init__(
        self,
        speed_limit_kmh: float = 60.0,
        flow_direction: str = "DOWN",
        persistence_frames: int = 3,
        min_track_age: int = 4,
        stationary_speed_kmh: float = 3.0,
        rapid_accel_delta_kmh: float = 25.0,
        swerve_ratio_w: float = 0.14,
        zigzag_min_dx: float = 6.0,
        zigzag_reversals: int = 3,
    ) -> None:
        self.speed_limit_kmh = float(speed_limit_kmh)
        self.flow_direction = flow_direction.upper()
        self.persistence_frames = max(1, int(persistence_frames))
        self.min_track_age = max(1, int(min_track_age))
        self.stationary_speed_kmh = float(stationary_speed_kmh)
        self.rapid_accel_delta_kmh = float(rapid_accel_delta_kmh)
        self.swerve_ratio_w = float(swerve_ratio_w)
        self.zigzag_min_dx = float(zigzag_min_dx)
        self.zigzag_reversals = int(zigzag_reversals)

        self._streaks: Dict[Tuple[int, str], int] = {}
        self._fired: set = set()
        self._last_dx_dir: Dict[int, int] = {}
        self._zigzag_count: Dict[int, int] = {}
        self._flow_votes: Dict[str, int] = {"DOWN": 0, "UP": 0}
        self.alerts: List[Dict[str, str]] = []

    def add_alert(self, key: str, alert_type: str, message: str, severity: str = SEVERITY_WARNING) -> bool:
        if key in self._fired:
            return False
        self._fired.add(key)
        self.alerts.append({"type": alert_type, "severity": severity, "message": message})
        return True

    def _effective_flow_direction(self) -> str:
        if self.flow_direction != "AUTO":
            return self.flow_direction
        total = self._flow_votes["DOWN"] + self._flow_votes["UP"]
        if total < 10:
            return "ANY"
        return "DOWN" if self._flow_votes["DOWN"] >= self._flow_votes["UP"] else "UP"

    def _bump_streak(self, tid: int, name: str, active: bool, required: int) -> bool:
        key = (tid, name)
        if active:
            val = self._streaks.get(key, 0) + 1
            self._streaks[key] = val
            return val >= required
        self._streaks[key] = 0
        return False

    def evaluate(
        self,
        tid: int,
        vehicle_label: str,
        age: int,
        dx: float,
        dy: float,
        frame_w: int,
        smoothed_speed: float,
        raw_speed: float,
        prev_speed: float,
    ) -> bool:
        """
        Evaluate driving alerts for one track update.
        Returns True if the track is currently flagged as abnormal.
        """
        if abs(dy) > 3.0 and smoothed_speed >= self.stationary_speed_kmh:
            self._flow_votes["DOWN" if dy > 0 else "UP"] += 1

        if age < self.min_track_age:
            return False

        is_abnormal = False
        is_moving = max(smoothed_speed, prev_speed) >= self.stationary_speed_kmh

        # Sudden stop (only after clearly moving fast)
        sudden_stop = prev_speed > 28.0 and raw_speed < 4.0 and smoothed_speed < 18.0
        if self._bump_streak(tid, "stop", sudden_stop, 2):
            self.add_alert(f"acc_{tid}", "ACCIDENT/ABNORMAL", f"Vehicle ID {tid} ({vehicle_label}) stopped suddenly.", SEVERITY_CRITICAL)
            is_abnormal = True

        # Ignore remaining motion rules for stationary/parked vehicles
        if not is_moving:
            self._bump_streak(tid, "overspeed", False, self.persistence_frames)
            self._bump_streak(tid, "accel", False, 2)
            self._bump_streak(tid, "wrong_way", False, self.persistence_frames)
            return is_abnormal

        # Overspeed (debounced across persistence_frames consecutive frames)
        if self._bump_streak(tid, "overspeed", smoothed_speed > self.speed_limit_kmh, self.persistence_frames):
            self.add_alert(
                f"spd_{tid}",
                "OVERSPEED",
                f"Vehicle ID {tid} ({vehicle_label}) at {smoothed_speed:.1f} km/h.",
                SEVERITY_WARNING,
            )

        # Rapid acceleration (requires genuine moving baseline + persistence)
        rapid_accel = prev_speed >= 8.0 and (raw_speed - prev_speed) > self.rapid_accel_delta_kmh
        if self._bump_streak(tid, "accel", rapid_accel, 2):
            self.add_alert(
                f"accel_{tid}",
                "RAPID ACCELERATION",
                f"Vehicle ID {tid} ({vehicle_label}) accelerated suddenly.",
                SEVERITY_WARNING,
            )

        # Sudden lateral swerve
        if self._bump_streak(tid, "swerve", abs(dx) > frame_w * self.swerve_ratio_w, 1):
            self.add_alert(
                f"swerve_{tid}",
                "ABNORMAL MOVEMENT",
                f"Vehicle ID {tid} ({vehicle_label}) swerved suddenly.",
                SEVERITY_WARNING,
            )
            is_abnormal = True

        # Wrong-way driving (respects configured or AUTO-inferred flow direction)
        eff_dir = self._effective_flow_direction()
        wrong_way = (eff_dir == "DOWN" and dy < -6.0) or (eff_dir == "UP" and dy > 6.0)
        if self._bump_streak(tid, "wrong_way", wrong_way, self.persistence_frames):
            self.add_alert(
                f"wrong_{tid}",
                "WRONG-WAY DRIVING",
                f"Vehicle ID {tid} ({vehicle_label}) moved against traffic flow.",
                SEVERITY_CRITICAL,
            )
            is_abnormal = True

        # Zig-zag / repeated lane weaving
        if abs(dx) >= self.zigzag_min_dx:
            curr_dir = 1 if dx > 0 else -1
            last_dir = self._last_dx_dir.get(tid, 0)
            if last_dir != 0 and curr_dir != last_dir:
                count = self._zigzag_count.get(tid, 0) + 1
                self._zigzag_count[tid] = count
                if count >= self.zigzag_reversals:
                    self.add_alert(
                        f"zig_{tid}",
                        "ZIG-ZAG/RASH DRIVING",
                        f"Vehicle ID {tid} ({vehicle_label}) showed repeated lane weaving.",
                        SEVERITY_CRITICAL,
                    )
                    is_abnormal = True
            self._last_dx_dir[tid] = curr_dir

        return is_abnormal
