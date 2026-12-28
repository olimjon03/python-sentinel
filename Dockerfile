FROM python:3.12-slim
WORKDIR /app
COPY requirements-api.txt requirements-db.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt
COPY sentinel/ sentinel/
USER 65534:65534
CMD ["uvicorn","sentinel.api:create_app","--factory","--host","0.0.0.0","--port","8000"]
