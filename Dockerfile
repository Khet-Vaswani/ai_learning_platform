# StudyWise — production image (Flask app served by gunicorn)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first so code changes don't invalidate this layer
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Run as a non-root user
RUN useradd --create-home studywise && chown -R studywise /app
USER studywise

EXPOSE 8000

# Apply the schema (safe to re-run), then start the web server
CMD ["sh", "-c", "python migrate_schema.py && gunicorn --bind 0.0.0.0:8000 --workers 2 --threads 4 --timeout 120 run:app"]
