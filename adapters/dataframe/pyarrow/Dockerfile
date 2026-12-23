FROM python:3.14-slim
WORKDIR /app
COPY pyarrow/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY loop.py pyarrow/main.py ./
CMD ["python", "main.py"]
