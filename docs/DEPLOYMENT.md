# Hướng Dẫn Đóng Gói & Tích Hợp Hệ Thống

## Mục Lục

1. [Đóng Gói Ứng Dụng](#1-đóng-gói-ứng-dụng)
2. [Tích Hợp Vào Hệ Thống Khác](#2-tích-hợp-vào-hệ-thống-khác)
3. [Chuyển Đổi & Export Model](#3-chuyển-đổi--export-model)
4. [Deployment Production](#4-deployment-production)
5. [CI/CD Pipeline](#5-cicd-pipeline)

---

## 1. Đóng Gói Ứng Dụng

### 1.1. Đóng Gói Thành Executable (Windows)

#### Sử Dụng PyInstaller

```bash
# Cài đặt PyInstaller
pip install pyinstaller

# Tạo file .spec
pyi-makespec --onefile --name ComplianceCostAnalyzer src/core/llm.py

# Sửa file ComplianceCostAnalyzer.spec
# Thêm:
datas=[
    ('src', 'src'),
    ('data', 'data'),
    ('.env', '.'),
]

# Build
pyinstaller ComplianceCostAnalyzer.spec

# File executable tại: dist/ComplianceCostAnalyzer.exe
```

#### Tạo Installer với Inno Setup

1. Download Inno Setup: https://jrsoftware.org/isdl.php
2. Tạo file `installer.iss`:

```ini
[Setup]
AppName=Compliance Cost Analyzer
AppVersion=1.1
DefaultDirName={pf}\ComplianceCostAnalyzer
DefaultGroupName=Compliance Cost Analyzer
OutputDir=installer
OutputBaseFilename=ComplianceCostAnalyzer_Setup

[Files]
Source: "dist\ComplianceCostAnalyzer.exe"; DestDir: "{app}"
Source: "data\*"; DestDir: "{app}\data"; Flags: recursesubdirs
Source: "src\*"; DestDir: "{app}\src"; Flags: recursesubdirs
Source: "requirements.txt"; DestDir: "{app}"
Source: "README.md"; DestDir: "{app}"

[Icons]
Name: "{group}\Compliance Cost Analyzer"; Filename: "{app}\ComplianceCostAnalyzer.exe"
```

3. Compile bằng Inno Setup Compiler

### 1.2. Đóng Gói Thành Docker Container

#### Tạo Dockerfile

```dockerfile
# File: Dockerfile
FROM python:3.10-slim

# Install Java (cho HermiT Reasoner)
RUN apt-get update && apt-get install -y default-jre && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source code
COPY src/ src/
COPY data/ data/
COPY .env .env

# Expose port (nếu có web API)
EXPOSE 8000

# Run command
CMD ["python", "src/core/llm.py"]
```

#### Tạo docker-compose.yml

```yaml
version: '3.8'

services:
  compliance-analyzer:
    build: .
    container_name: compliance-cost-analyzer
    volumes:
      - ./data:/app/data
      - ./output:/app/output
    environment:
      - DEEPSEEK_API_KEY=${DEEPSEEK_API_KEY}
    restart: unless-stopped
```

#### Build & Run

```bash
# Build image
docker build -t compliance-analyzer:1.1 .

# Run container
docker-compose up -d

# Xem logs
docker-compose logs -f

# Stop container
docker-compose down
```

### 1.3. Đóng Gói Thành Python Package

#### Tạo setup.py

```python
# File: setup.py
from setuptools import setup, find_packages

setup(
    name="compliance-cost-analyzer",
    version="1.1.0",
    author="Your Name",
    author_email="your.email@example.com",
    description="Hệ thống phân tích chi phí tuân thủ pháp luật",
    long_description=open("README.md", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/compliance-cost-analyzer",
    packages=find_packages(),
    install_requires=[
        "pandas>=2.0.0",
        "openpyxl>=3.1.0",
        "owlready2>=0.46",
        "python-dotenv>=1.0.0",
        "openai>=1.0.0",
        "numpy>=1.24.0",
    ],
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.8",
    entry_points={
        'console_scripts': [
            'compliance-analyze=src.core.llm:main',
            'compliance-build-ontology=src.core.build_ontology:main',
            'compliance-calculate=src.core.calculate:main',
        ],
    },
)
```

#### Build & Publish

```bash
# Build package
python setup.py sdist bdist_wheel

# Install locally
pip install dist/compliance-cost-analyzer-1.1.0.tar.gz

# Upload to PyPI (optional)
pip install twine
twine upload dist/*
```

---

## 2. Tích Hợp Vào Hệ Thống Khác

### 2.1. Tích Hợp API REST

#### Tạo FastAPI Server

```python
# File: src/api/server.py
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse
import pandas as pd
import shutil
import os

app = FastAPI(title="Compliance Cost Analyzer API")

@app.post("/analyze")
async def analyze_document(file: UploadFile = File(...)):
    """Upload Excel file và phân tích"""
    # Save uploaded file
    file_path = f"data/input/uploaded_{file.filename}"
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Run LLM analysis
    from src.core import llm
    llm.INPUT_EXCEL = file_path
    llm.main()

    # Return result
    return FileResponse("data/output/output.xlsx")

@app.post("/build-ontology")
async def build_ontology():
    """Xây dựng ontology từ dữ liệu đã phân tích"""
    from src.core import build_ontology
    build_ontology.main()
    return {"status": "success", "file": "data/output/ontology.owl"}

@app.post("/calculate-cost")
async def calculate_cost():
    """Tính toán chi phí tuân thủ"""
    from src.core import calculate
    calculate.main()
    return FileResponse("data/output/compliance_cost_report.csv")

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

#### Chạy API Server

```bash
pip install fastapi uvicorn python-multipart

# Run server
python src/api/server.py

# Test API
curl -X POST "http://localhost:8000/analyze" -F "file=@data/input/dataset.xlsx"
```

### 2.2. Tích Hợp Python Module

```python
# File: example_integration.py
from src.core import llm, build_ontology, calculate

# Bước 1: Phân tích văn bản
llm.INPUT_EXCEL = "path/to/your/dataset_v.xlsx"
llm.OUTPUT_EXCEL = "path/to/output.xlsx"
llm.main()

# Bước 2: Chuyển đổi sang JSON
from src.utils import excel_to_json
excel_to_json.main()

# Bước 3: Xây dựng ontology
build_ontology.main()

# Bước 4: Tính toán chi phí
calculate.main()

print("✅ Hoàn thành! Xem kết quả tại data/output/compliance_cost_report.csv")
```

### 2.3. Tích Hợp Ontology Vào Hệ Thống Khác

#### SPARQL Query

```python
# File: query_ontology.py
from owlready2 import *

# Load ontology
onto = get_ontology("data/output/ontology.owl").load()

# Query using Python
procedures = list(onto.Procedure.instances())
for proc in procedures:
    print(f"Procedure: {proc.name}")
    print(f"  Affects: {[s.name for s in proc.affects]}")
    print(f"  Actions: {[a.name for a in proc.hasAction]}")
```

#### Export sang RDF/Turtle

```python
from owlready2 import *

onto = get_ontology("data/output/ontology.owl").load()
onto.save(file="output.ttl", format="ntriples")
```

#### Tích Hợp Vào Neo4j (Graph Database)

```python
from neo4j import GraphDatabase
from owlready2 import *

# Load ontology
onto = get_ontology("data/output/ontology.owl").load()

# Connect to Neo4j
driver = GraphDatabase.driver("bolt://localhost:7687", auth=("neo4j", "password"))

def create_graph(tx, procedures):
    for proc in procedures:
        # Create Procedure node
        tx.run("CREATE (p:Procedure {name: $name, id: $id})",
               name=proc.name, id=proc.hasProvisionID[0])

        # Create relationships
        for subject in proc.affects:
            tx.run("MERGE (s:Subject {name: $sname}) "
                   "WITH s MATCH (p:Procedure {name: $pname}) "
                   "CREATE (p)-[:AFFECTS]->(s)",
                   sname=subject.name, pname=proc.name)

with driver.session() as session:
    session.write_transaction(create_graph, onto.Procedure.instances())
```

---

## 3. Chuyển Đổi & Export Model

### 3.1. Export Ontology Sang Các Format Khác

```python
from owlready2 import *

onto = get_ontology("data/output/ontology.owl").load()

# RDF/XML (default)
onto.save(file="output.rdf", format="rdfxml")

# N-Triples
onto.save(file="output.nt", format="ntriples")

# Turtle
onto.save(file="output.ttl", format="turtle")
```

### 3.2. Export Báo Cáo Sang PDF

```python
# File: src/utils/export_pdf.py
import pandas as pd
from reportlab.lib.pagesizes import A4, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle
from reportlab.lib import colors

def create_pdf_report(csv_path, output_pdf):
    df = pd.read_csv(csv_path)

    doc = SimpleDocTemplate(output_pdf, pagesize=landscape(A4))
    elements = []

    # Convert DataFrame to list
    data = [df.columns.tolist()] + df.values.tolist()

    # Create table
    table = Table(data)
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))

    elements.append(table)
    doc.build(elements)

# Usage
create_pdf_report("data/output/compliance_cost_report.csv", "report.pdf")
```

### 3.3. Export Dashboard HTML Interactive

```python
# File: src/utils/create_dashboard.py
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

def create_dashboard(csv_path):
    df = pd.read_csv(csv_path)

    # Create subplots
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=('Chi phí theo chủ thể', 'Chi phí theo loại',
                        'Tần suất thực hiện', 'Top 10 điều khoản tốn kém nhất')
    )

    # Chart 1: Chi phí theo chủ thể
    subject_cost = df.groupby('subjects')['annual_cost_for_all'].sum().reset_index()
    fig.add_trace(
        go.Bar(x=subject_cost['subjects'], y=subject_cost['annual_cost_for_all']),
        row=1, col=1
    )

    # Chart 2: Chi phí theo loại
    cost_type = df.groupby('cost_types')['annual_cost_for_all'].sum().reset_index()
    fig.add_trace(
        go.Pie(labels=cost_type['cost_types'], values=cost_type['annual_cost_for_all']),
        row=1, col=2
    )

    # Chart 3: Tần suất
    freq = df['times_per_year'].value_counts().reset_index()
    fig.add_trace(
        go.Bar(x=freq['index'], y=freq['times_per_year']),
        row=2, col=1
    )

    # Chart 4: Top 10 tốn kém
    top10 = df.nlargest(10, 'annual_cost_for_all')
    fig.add_trace(
        go.Bar(x=top10['provision_id'], y=top10['annual_cost_for_all']),
        row=2, col=2
    )

    fig.update_layout(height=800, showlegend=False, title_text="Dashboard Chi Phí Tuân Thủ")
    fig.write_html("dashboard.html")

# Usage
create_dashboard("data/output/compliance_cost_report.csv")
```

---

## 4. Deployment Production

### 4.1. Deploy Lên Cloud (AWS/GCP/Azure)

#### AWS EC2

```bash
# 1. SSH vào EC2
ssh -i your-key.pem ubuntu@your-ec2-ip

# 2. Cài đặt dependencies
sudo apt update
sudo apt install python3-pip default-jre git -y

# 3. Clone repo
git clone https://github.com/yourusername/compliance-analyzer.git
cd compliance-analyzer

# 4. Setup
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 5. Cấu hình .env
nano .env
# Thêm DEEPSEEK_API_KEY=...

# 6. Chạy API server với systemd
sudo nano /etc/systemd/system/compliance-api.service
```

File service:

```ini
[Unit]
Description=Compliance Cost Analyzer API
After=network.target

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/compliance-analyzer
Environment="PATH=/home/ubuntu/compliance-analyzer/.venv/bin"
ExecStart=/home/ubuntu/compliance-analyzer/.venv/bin/python src/api/server.py
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
# Start service
sudo systemctl daemon-reload
sudo systemctl start compliance-api
sudo systemctl enable compliance-api

# Check status
sudo systemctl status compliance-api
```

### 4.2. Deploy Với Nginx Reverse Proxy

```nginx
# File: /etc/nginx/sites-available/compliance-api

server {
    listen 80;
    server_name your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/compliance-api /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

### 4.3. Deploy Với Kubernetes

```yaml
# File: k8s-deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: compliance-analyzer
spec:
  replicas: 3
  selector:
    matchLabels:
      app: compliance-analyzer
  template:
    metadata:
      labels:
        app: compliance-analyzer
    spec:
      containers:
      - name: api
        image: your-registry/compliance-analyzer:1.1
        ports:
        - containerPort: 8000
        env:
        - name: DEEPSEEK_API_KEY
          valueFrom:
            secretKeyRef:
              name: api-secrets
              key: deepseek-key
        volumeMounts:
        - name: data-volume
          mountPath: /app/data
      volumes:
      - name: data-volume
        persistentVolumeClaim:
          claimName: data-pvc
---
apiVersion: v1
kind: Service
metadata:
  name: compliance-api-service
spec:
  selector:
    app: compliance-analyzer
  ports:
  - protocol: TCP
    port: 80
    targetPort: 8000
  type: LoadBalancer
```

```bash
kubectl apply -f k8s-deployment.yaml
```

---

## 5. CI/CD Pipeline

### 5.1. GitHub Actions

```yaml
# File: .github/workflows/ci-cd.yml
name: CI/CD Pipeline

on:
  push:
    branches: [ main ]
  pull_request:
    branches: [ main ]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3

    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.10'

    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-cov

    - name: Run tests
      run: pytest tests/ --cov=src

  build:
    needs: test
    runs-on: ubuntu-latest
    steps:
    - uses: actions/checkout@v3

    - name: Build Docker image
      run: docker build -t compliance-analyzer:${{ github.sha }} .

    - name: Push to Docker Hub
      run: |
        echo ${{ secrets.DOCKER_PASSWORD }} | docker login -u ${{ secrets.DOCKER_USERNAME }} --password-stdin
        docker tag compliance-analyzer:${{ github.sha }} yourusername/compliance-analyzer:latest
        docker push yourusername/compliance-analyzer:latest

  deploy:
    needs: build
    runs-on: ubuntu-latest
    steps:
    - name: Deploy to production
      uses: appleboy/ssh-action@master
      with:
        host: ${{ secrets.SERVER_HOST }}
        username: ${{ secrets.SERVER_USER }}
        key: ${{ secrets.SSH_PRIVATE_KEY }}
        script: |
          cd /app/compliance-analyzer
          docker-compose pull
          docker-compose up -d
```

### 5.2. GitLab CI/CD

```yaml
# File: .gitlab-ci.yml
stages:
  - test
  - build
  - deploy

test:
  stage: test
  image: python:3.10
  script:
    - pip install -r requirements.txt pytest
    - pytest tests/

build:
  stage: build
  image: docker:latest
  services:
    - docker:dind
  script:
    - docker build -t $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA .
    - docker push $CI_REGISTRY_IMAGE:$CI_COMMIT_SHA

deploy:
  stage: deploy
  script:
    - ssh user@server "cd /app && docker-compose pull && docker-compose up -d"
  only:
    - main
```

---

## 6. Monitoring & Logging

### 6.1. Logging

```python
# File: src/utils/logger.py
import logging
from logging.handlers import RotatingFileHandler

def setup_logger(name, log_file, level=logging.INFO):
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')

    handler = RotatingFileHandler(log_file, maxBytes=10*1024*1024, backupCount=5)
    handler.setFormatter(formatter)

    logger = logging.getLogger(name)
    logger.setLevel(level)
    logger.addHandler(handler)

    return logger

# Usage in modules
from src.utils.logger import setup_logger
logger = setup_logger('llm', 'logs/llm.log')
logger.info("Starting LLM analysis...")
```

### 6.2. Prometheus Metrics

```python
# File: src/api/server.py (thêm metrics)
from prometheus_client import Counter, Histogram, generate_latest
from fastapi import Response

request_count = Counter('api_requests_total', 'Total API requests')
request_duration = Histogram('api_request_duration_seconds', 'Request duration')

@app.get("/metrics")
async def metrics():
    return Response(content=generate_latest(), media_type="text/plain")

@app.middleware("http")
async def add_metrics(request, call_next):
    request_count.inc()
    with request_duration.time():
        response = await call_next(request)
    return response
```

---

## Tổng Kết

Bạn đã học cách:
- ✅ Đóng gói ứng dụng thành executable, Docker, Python package
- ✅ Tích hợp vào hệ thống khác qua API REST, Python module, Ontology
- ✅ Export model/dữ liệu sang nhiều format
- ✅ Deploy production lên cloud
- ✅ Thiết lập CI/CD pipeline
- ✅ Monitoring & logging

**Liên hệ hỗ trợ:** [Email của bạn]

---

**Phiên bản:** 1.1
**Cập nhật:** 2026-06-04
