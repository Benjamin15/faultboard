FROM python:3.14-slim
WORKDIR /app
COPY dask/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY loop.py dask/main.py ./
CMD ["python", "main.py"]
