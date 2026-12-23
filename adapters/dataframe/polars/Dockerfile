FROM python:3.14-slim
WORKDIR /app
COPY polars/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY loop.py polars/main.py ./
CMD ["python", "main.py"]
