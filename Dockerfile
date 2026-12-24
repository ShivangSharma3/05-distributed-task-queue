FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY task_queue/ ./task_queue/
COPY frontend/ ./frontend/
COPY core/ ./core/
RUN useradd --create-home dispatch && mkdir /data && chown dispatch /data
USER dispatch
EXPOSE 8004
CMD ["python","-m","uvicorn","core.main:app","--host","0.0.0.0","--port","8004","--no-access-log"]
