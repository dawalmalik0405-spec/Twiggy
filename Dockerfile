# Build the browser bundle with the versions recorded in package-lock.json.
FROM node:24-bookworm-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# FastAPI serves the compiled website, API, OAuth endpoints and MCP together.
FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ENVIRONMENT=production
WORKDIR /app/backend
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && pip check

COPY backend/app/ ./app/
COPY backend/agent/ ./agent/
COPY backend/mcp_server/ ./mcp_server/
COPY --from=frontend-builder /app/frontend/dist/ /app/frontend/dist/

RUN useradd --create-home --uid 10001 twiggy
USER twiggy
EXPOSE 8000
# Keep approvals in one worker. Render supplies PORT at runtime.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --no-access-log"]
