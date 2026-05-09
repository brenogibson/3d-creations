# Backend image. Uses opencv-headless; add libGL/libglib if you swap to
# the regular opencv-python (but headless is all we need for FastAPI).
FROM python:3.11-slim AS runtime

# Minimal system deps for ffmpeg (video decoding) and ultralytics.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ffmpeg \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Run as non-root (security).
RUN useradd --create-home --shell /bin/bash app
WORKDIR /app

COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY backend /app/backend

RUN mkdir -p /app/backend/uploads /app/backend/.cache && chown -R app:app /app
USER app
ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    UPLOAD_DIR=/app/backend/uploads \
    YOLO_CONFIG_DIR=/app/backend/.cache

EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
