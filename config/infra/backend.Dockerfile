FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/__init__.py ./backend/__init__.py
COPY backend/app ./backend/app
COPY backend/migrations ./backend/migrations
COPY config/__init__.py ./config/__init__.py
COPY config/backend ./config/backend
COPY scripts ./scripts
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
