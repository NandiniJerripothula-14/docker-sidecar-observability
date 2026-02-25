# Centralized Logging and Metrics Collection with Docker Sidecars

This project implements the sidecar pattern for observability using Docker Compose.

## Architecture

The stack contains:

- 3 app services: `user-service`, `product-service`, `order-service`
- 1 logging sidecar per app service
- 1 metrics sidecar per app service
- 1 mock `log-aggregator`

### Logging flow

1. Each app writes JSON logs to `/var/log/app/app.log`.
2. A logging sidecar mounts the same volume as read-only.
3. The sidecar tails the log file, enriches each log with `service_name` and `environment`, and sends it to `log-aggregator` at `POST /logs`.

### Metrics flow

1. Each app exposes `/metrics` in Prometheus text format.
2. A metrics sidecar scrapes app metrics every `SCRAPE_INTERVAL_SECONDS`.
3. The sidecar enriches each metric sample with labels `service_name` and `environment`.
4. The sidecar exposes enriched metrics on its own `/metrics` endpoint.

## Project structure

- `docker-compose.yml`
- `.env.example`
- `README.md`
- `user-service/` (`app.py`, `Dockerfile`)
- `product-service/` (`app.py`, `Dockerfile`)
- `order-service/` (`app.py`, `Dockerfile`)
- `logging-sidecar/` (`sidecar.py`, `Dockerfile`)
- `metrics-sidecar/` (`sidecar.py`, `Dockerfile`)
- `log-aggregator/` (`aggregator.py`, `Dockerfile`)

## Run locally

1. Copy env file:
   - `cp .env.example .env` (Linux/macOS)
   - `copy .env.example .env` (Windows CMD)
2. Start everything:
   - `docker compose up -d --build`
3. Check health:
   - `docker compose ps`

## Verification commands

### 1) Services are reachable

- User health: `curl http://localhost:3001/health`
- Product health: `curl http://localhost:3002/health`
- Order health: `curl http://localhost:3003/health`

### 2) App metrics endpoint works

- `curl http://localhost:3001/metrics`
- `curl http://localhost:3002/metrics`
- `curl http://localhost:3003/metrics`

Expected: `200 OK`, `Content-Type: text/plain`, and metric lines like `app_http_requests_total{...} <value>`.

### 3) Metrics sidecar enrichment works

- `curl http://localhost:9101/metrics`
- `curl http://localhost:9102/metrics`
- `curl http://localhost:9103/metrics`

Expected metric samples include labels `service_name` and `environment`, for example:

`app_http_requests_total{method="GET",path="/health",service_name="user-service",environment="development"} 3`

### 4) Logging pipeline works

1. Generate logs:
   - `curl http://localhost:3001/health`
   - `curl http://localhost:3002/health`
   - `curl http://localhost:3003/health`
2. Query aggregator:
   - `curl http://localhost:8080/logs`

Expected: array of up to last 10 enriched log objects with fields:

- `level`
- `message`
- `timestamp`
- `service_name`
- `environment`

### 5) Check log file inside app container

- `docker compose exec user-service sh -c "ls -l /var/log/app && tail -n 5 /var/log/app/app.log"`

Expected: one JSON object per line with fields `level`, `message`, `timestamp`.

## Notes

- App services remain observability-agnostic beyond local file logs and local metrics endpoint.
- Sidecars contain all log forwarding and metrics enrichment logic.
- All services in `docker-compose.yml` include `healthcheck` and sidecars use `depends_on` with `service_healthy`.
