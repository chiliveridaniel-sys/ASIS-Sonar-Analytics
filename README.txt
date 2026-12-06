# ASIS – Autonomous Side-Scan Sonar Hazard Analytics

## About the Project
ASIS is a Python-based desktop application designed to analyze side-scan sonar images using AI-based image classification.

It helps identify underwater seabed features, potential hazards, debris, pipelines, cables and platforms.

## Features
- Operator login system
- Single sonar image upload
- Bulk folder scanning
- YOLO-based AI image analysis
- AI confidence filtering
- Color-coded hazard classification
- Image zoom functionality
- Scan history management
- PDF report generation

## Technologies Used
- Python
- CustomTkinter
- YOLO (Ultralytics)
- OpenCV
- Pillow
- ReportLab

## Installation

Install Python dependencies:

```bash
pip install -r requirements.txt
```

## Run the Application

```bash
python desktop_app.py
```

## AI Model
The application uses a trained YOLO model named `best.pt`.

Place the model in the project directory so the application can load it.

## Project Type
AI-Based Desktop Application

## Developer
ASIS Project
