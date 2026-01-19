FROM python:3.11-slim

WORKDIR /app

# Install dependencies
RUN pip install --no-cache-dir \
    flask \
    flask-cors \
    flask-sqlalchemy \
    google-auth-oauthlib \
    google-api-python-client \
    requests

# Copy application code
COPY app.py .

# Create data directory for SQLite
RUN mkdir -p /data

EXPOSE 5000

CMD ["python", "app.py"]
