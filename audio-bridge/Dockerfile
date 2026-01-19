FROM python:3.11-slim

WORKDIR /app

# Install Python dependencies
RUN pip install --no-cache-dir \
    flask \
    flask-socketio \
    requests \
    eventlet

# Copy application code
COPY app.py .

# Expose HTTP/WebSocket port and RTP port
EXPOSE 9001
EXPOSE 5004/udp

# Run the bridge service
CMD ["python", "app.py"]
