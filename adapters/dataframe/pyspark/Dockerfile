FROM python:3.14-slim
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-21-jre-headless procps && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyspark/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY loop.py pyspark/main.py ./
CMD ["python", "main.py"]
