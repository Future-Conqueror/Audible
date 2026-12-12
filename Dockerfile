# Multi-stage Dockerfile for single-URL deployment on Render (Frontend + Backend together)

# Stage 1: Build React + Vite frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: Slim Python backend serving API + built frontend
FROM python:3.11-slim
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

COPY backend/requirements-render.txt ./requirements-render.txt
RUN pip install --no-cache-dir -r requirements-render.txt

COPY backend/ ./
COPY --from=frontend-builder /frontend/dist ./static

RUN mkdir -p ./data/media

ENV PORT=10000
EXPOSE 10000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-10000}"]
