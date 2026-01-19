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

# Expose HTTP/WebSocket port
EXPOSE 9100

# Run the gateway service
CMD ["python", "app.py"]
