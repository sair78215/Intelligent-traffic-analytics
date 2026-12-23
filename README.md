# Intelligent Traffic Analytics System

An ensemble AI framework for real-time automatic vehicle detection, classification, tracking, speed monitoring, and automated number plate recognition (ANPR) with Section 183 E-Challan fine tracking.

## Features
* **Real-Time Vehicle Detection & Classification:** Detects and classifies vehicles (cars, bikes, etc.) using YOLOv8.
* **Multi-Object Tracking:** Tracks vehicles across frames with custom ByteTrack configuration (`bytetrack_bikes.yaml`).
* **Automatic Number Plate Recognition (ANPR):** Extracts license plate text using EasyOCR (`fix_plate.py`).
* **Speed Monitoring & E-Challan Tracking:** Monitors vehicle speeds and logs violations under Section 183 with SQLite storage.
* **Web Dashboard:** Serves a FastAPI backend with an HTML/JavaScript frontend (`app.py`, `index.html`).
* **Reporting & Benchmarking:** Exports traffic summaries to CSV (`latest_traffic_report.csv`) and includes a benchmarking script (`benchmark.py`).

## Tech Stack
* **Backend:** Python, FastAPI, Uvicorn
* **Computer Vision & AI:** YOLOv8 (Ultralytics), ByteTrack, EasyOCR
* **Database:** SQLite
* **Frontend:** HTML, JavaScript

## Project Structure
* `app.py` – FastAPI backend server
* `main.py` – Core traffic analytics pipeline
* `index.html` – Web dashboard interface
* `bytetrack_bikes.yaml` – Custom ByteTrack configuration
* `fix_plate.py` – License plate OCR post-processing utility
* `benchmark.py` – Performance benchmarking script
* `latest_traffic_report.csv` – Sample exported traffic report

## Getting Started

1. **Clone the repository**
   ```bash
   git clone [https://github.com/sair78215/Intelligent-traffic-analytics.git](https://github.com/sair78215/Intelligent-traffic-analytics.git)
   cd Intelligent-traffic-analytics
