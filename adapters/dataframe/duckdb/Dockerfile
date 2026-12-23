FROM python:3.14-slim
WORKDIR /app
COPY duckdb/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY loop.py duckdb/main.py ./
CMD ["python", "main.py"]
