# Kairo for hospital Linux servers.  Build from the repo root:
#   docker build -f deploy/docker/Dockerfile -t kairo .
FROM python:3.12-slim

WORKDIR /kairo
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY src src
COPY scripts/create_user.py scripts/create_user.py
ENV KAIRO_DB=/data/kairo.db
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "app.server.main:app", "--host", "0.0.0.0", "--port", "8000"]
