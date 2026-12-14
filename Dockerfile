# CyberPulse in one container.
# Stage 1 builds the React web app into plain files.
# Stage 2 is the Python server, which serves those files and collects the news.

# ---- Stage 1: build the web app ----
FROM node:22-slim AS web
WORKDIR /web
# Copy the package list first, so Docker can reuse the installed packages
# when only the app's code changes.
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: the Python server ----
FROM python:3.11-slim
WORKDIR /app/backend

# Where the database lives (a volume, so news survives a restart) and where
# the built web app is.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/cyberpulse.db \
    WEB_APP_DIR=/app/frontend/dist

COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=web /web/dist /app/frontend/dist

# Run as a normal user, not root, and give it a folder for the database.
RUN useradd --create-home cyberpulse && mkdir /data && chown cyberpulse /data
USER cyberpulse

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
