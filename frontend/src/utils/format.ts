export const VEHICLE_COLORS: Record<string, string> = {
  Car: "#22C55E",        // Emerald green
  Motorcycle: "#F59E0B", // Amber
  Bicycle: "#06B6D4",    // Cyan
  Bus: "#A78BFA",        // Purple
  Truck: "#60A5FA",      // Slate/sky blue
};

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat("en-IN").format(value);
}

export function formatCurrencyINR(amount: number | null | undefined): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return "₹0";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(amount);
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "—";
  const mins = Math.floor(seconds / 60);
  const secs = Math.floor(seconds % 60);
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function formatDateTime(raw?: string | null): string {
  if (!raw) return "—";
  return raw.replace("T", " ").slice(0, 16);
}

export function totalFromDetections(det?: { Car: number; Motorcycle: number; Bus: number; Truck: number } | null): number {
  if (!det) return 0;
  return (det.Car || 0) + (det.Motorcycle || 0) + (det.Bus || 0) + (det.Truck || 0);
}

export function getInitials(name?: string | null): string {
  if (!name) return "?";
  return name.slice(0, 2).toUpperCase();
}
