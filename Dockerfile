
# Stage 1: Build the React frontend
FROM node:22-alpine AS frontend-builder

WORKDIR /frontend

COPY package*.json ./
RUN npm ci

COPY . .
RUN npm run build


# Stage 2: Prepare the Python backend
FROM python:3.12-slim

WORKDIR /app/backend

# Install backend dependencies
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy the FastAPI application
COPY backend/ ./

# Copy the production React build
COPY --from=frontend-builder /frontend/dist /app/frontend/dist

# Python application configuration
ENV PYTHONPATH=/app/backend
ENV PYTHONUNBUFFERED=1
ENV PORT=8080

# Start FastAPI
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
