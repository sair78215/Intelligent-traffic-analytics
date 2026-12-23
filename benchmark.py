import time
import csv
import cv2
from ultralytics import YOLO
from ensemble_boxes import weighted_boxes_fusion

VIDEO_PATH = "traffic.mp4"
MAX_FRAMES = 100  # Tests the first 100 frames for a quick, fair comparison
VEHICLE_CLASSES = {2, 3, 5, 7}  # Car, Motorcycle, Bus, Truck

print("Loading models for benchmarking...")
model_n = YOLO("yolov8n.pt")
model_s = YOLO("yolov8s.pt")

def get_preds(model, frame, w, h, conf_thresh=0.25):
    results = model.predict(frame, conf=conf_thresh, verbose=False)[0]
    boxes, scores, labels = [], [], []
    for box in results.boxes:
        cls_id = int(box.cls[0])
        if cls_id not in VEHICLE_CLASSES:
            continue
        x1, y1, x2, y2 = box.xyxy[0].tolist()
        boxes.append([max(0.0, x1 / w), max(0.0, y1 / h), min(1.0, x2 / w), min(1.0, y2 / h)])
        scores.append(float(box.conf[0]))
        labels.append(cls_id)
    return boxes, scores, labels

def run_benchmark(mode):
    cap = cv2.VideoCapture(VIDEO_PATH)
    if not cap.isOpened():
        print(f"ERROR: Could not open '{VIDEO_PATH}'.")
        exit()

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    frame_count = 0
    total_time = 0.0
    total_detections = 0
    total_conf = 0.0

    print(f"Running {mode}...")
    while frame_count < MAX_FRAMES:
        ret, frame = cap.read()
        if not ret:
            break

        t0 = time.time()
        if mode == "YOLOv8n_Only":
            _, scores, _ = get_preds(model_n, frame, w, h)
        elif mode == "YOLOv8s_Only":
            _, scores, _ = get_preds(model_s, frame, w, h)
        else:  # Ensemble_WBF
            b1, s1, l1 = get_preds(model_n, frame, w, h)
            b2, s2, l2 = get_preds(model_s, frame, w, h)
            _, scores, _ = weighted_boxes_fusion(
                [b1, b2], [s1, s2], [l1, l2],
                weights=[1.0, 1.5], iou_thr=0.55, skip_box_thr=0.30
            )
        total_time += (time.time() - t0)
        total_detections += len(scores)
        total_conf += sum(scores)
        frame_count += 1

    cap.release()
    avg_fps = frame_count / total_time if total_time > 0 else 0
    avg_det = total_detections / frame_count if frame_count > 0 else 0
    avg_conf = total_conf / total_detections if total_detections > 0 else 0
    return [mode, frame_count, round(avg_fps, 2), total_detections, round(avg_det, 2), round(avg_conf, 3)]

# Run all 3 tests
results = [
    run_benchmark("YOLOv8n_Only"),
    run_benchmark("YOLOv8s_Only"),
    run_benchmark("Ensemble_WBF"),
]

# Save results to CSV
with open("benchmark_comparison.csv", mode="w", newline="") as f:
    writer = csv.writer(f)
    writer.writerow(["Model", "Frames_Tested", "Avg_FPS", "Total_Detections", "Avg_Detections_Per_Frame", "Avg_Confidence"])
    writer.writerows(results)

# Print clean summary table in CMD
print("\n=== BENCHMARK RESULTS ===")
print(f"{'Model':<16} {'Avg FPS':<10} {'Total Det':<12} {'Avg Conf':<10}")
print("-" * 48)
for row in results:
    print(f"{row[0]:<16} {row[2]:<10} {row[3]:<12} {row[5]:<10}")
print("\nSaved full table to 'benchmark_comparison.csv'!")