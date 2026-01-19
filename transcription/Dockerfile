FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for audio processing
RUN apt-get update && apt-get install -y \
    ffmpeg \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
RUN pip install --no-cache-dir \
    faster-whisper \
    flask \
    flask-socketio \
    websockets \
    argostranslate \
    requests \
    eventlet

# Create directories for models and data
RUN mkdir -p /models /data

# Copy application code
COPY app.py .

# Expose HTTP/WebSocket port
EXPOSE 9000

# Run with eventlet for async WebSocket support
CMD ["python", "app.py"]
