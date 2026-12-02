# Production image: builds the SPA, then serves it and the API from one gunicorn process.
FROM node:24-slim AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build  # writes ../bigbucks/static/app

FROM python:3.15-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 BIGBUCKS_ENV=production
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY alembic.ini ./
COPY bigbucks/ bigbucks/
COPY --from=web /src/bigbucks/static/app bigbucks/static/app
RUN useradd --system --user-group --no-create-home --shell /usr/sbin/nologin bigbucks && chown -R bigbucks /app
USER bigbucks
EXPOSE 8000
# Run `flask --app bigbucks db upgrade` as a release step before starting new containers.
CMD ["gunicorn", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", "--access-logfile", "-", "--access-logformat", "%(h)s %(l)s %(u)s %(t)s \"%(m)s %(U)s %(H)s\" %(s)s %(b)s", "--no-control-socket", "bigbucks:create_app()"]
