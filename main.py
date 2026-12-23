import time
import csv
import cv2
from ultralytics import YOLO

# Load the stronger model for accurate tracking + unique IDs
model = YOLO("yolov8s.pt")

VEHICLE_CLASSES = {2: "Car", 3: "Motorcycle", 5: "Bus", 7: "Truck"}
COLORS = {2: (0, 255, 0), 3: (255, 165, 0), 5: (255, 0, 0), 7: (0, 0, 255)}

cap = cv2.VideoCapture("traffic.mp4")
if not cap.isOpened():
    print("ERROR: Could not open traffic.mp4")
    exit()

w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
fps_in = cap.get(cv2.CAP_PROP_FPS) or 25.0

out = cv2.VideoWriter("output_counted.mp4", cv2.VideoWriter_fourcc(*"mp4v"), fps_in, (w, h))

# Sets store UNIQUE vehicle IDs so each vehicle is counted ONLY ONCE
counted_ids = {2: set(), 3: set(), 5: set(), 7: set()}

csv_file = open("unique_count_report.csv", mode="w", newline="")
csv_writer = csv.writer(csv_file)
csv_writer.writerow(["Frame", "Unique_Cars", "Unique_Bikes", "Unique_Buses", "Unique_Trucks", "Total_Unique"])

frame_count = 0
print("Tracking unique vehicles... Press 'q' to stop.")

while True:
    ret, frame = cap.read()
    if not ret:
        break
    frame_count += 1

    # ByteTrack assigns persistent unique IDs across frames
    # conf=0.40 removes false detections; iou=0.50 prevents duplicate boxes
    results = model.track(frame, persist=True, tracker="bytetrack.yaml",
                          conf=0.40, iou=0.50, classes=[2, 3, 5, 7], verbose=False)[0]

    if results.boxes.id is not None:
        boxes = results.boxes.xyxy.cpu().numpy()
        ids = results.boxes.id.int().cpu().numpy()
        clss = results.boxes.cls.int().cpu().numpy()
        confs = results.boxes.conf.cpu().numpy()

        for box, track_id, cls_id, conf in zip(boxes, ids, clss, confs):
            counted_ids[cls_id].add(track_id)
            x1, y1, x2, y2 = map(int, box)
            color = COLORS[cls_id]
            label = f"ID:{track_id} {VEHICLE_CLASSES[cls_id]} {conf:.2f}"
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(frame, label, (x1, max(20, y1 - 8)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)

    c_car = len(counted_ids[2])
    c_bike = len(counted_ids[3])
    c_bus = len(counted_ids[5])
    c_truck = len(counted_ids[7])
    total = c_car + c_bike + c_bus + c_truck

    # Top overlay showing TRUE unique counts
    cv2.rectangle(frame, (0, 0), (w, 38), (0, 0, 0), -1)
    cv2.putText(frame, f"UNIQUE TOTAL: {total} | Car:{c_car} Bike:{c_bike} Bus:{c_bus} Truck:{c_truck}",
                (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)

    out.write(frame)
    csv_writer.writerow([frame_count, c_car, c_bike, c_bus, c_truck, total])

    cv2.imshow("Unique Vehicle Tracking & Counting", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
out.release()
csv_file.close()
cv2.destroyAllWindows()

print("\n=== FINAL UNIQUE COUNTS ===")
print(f"Cars: {len(counted_ids[2])} | Motorcycles: {len(counted_ids[3])} | Buses: {len(counted_ids[5])} | Trucks: {len(counted_ids[7])}")