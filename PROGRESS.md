# Project Progress Log — Building Materials AI Employee

## Session 1
- Confirmed Mac: macOS 13.7.8, x86_64, 16 GB RAM
- Confirmed Python 3.12.7, Git 2.49.0, Docker 27.5.1, Compose v2.32.4
- Confirmed Docker daemon running (Server 27.5.1, 8 CPUs, 7.66 GiB RAM)
- Existing Docker containers: Apache Airflow stack only (7 containers). Leave untouched.
- Celeryp is NOT in Docker. Do not touch Celeryp. Will keep separate.
- Port 8080 occupied by Airflow webserver. Do not use 8080 for ERPNext.
- Project folder: /Users/macbook/ai employee
- Created Python venv (.venv) with Python 3.12.7
- Created folders: backend, frontend, docs, data

## Session 2 — ERPNext + FastAPI Integration Complete
- ERPNext site name inside Docker: `frontend` (port 8081)
- Company: `tmgt Building Materials LLC` (Abbr: `TBML`, Currency: `AED`)
- Warehouse: `Dubai Warehouse - TBML`
- Created 4 synthetic items: `PVC-ELB-090`, `PVC-ELB-045`, `PVC-TEE-090`, `PVC-CPL-025`
- Selling prices set in AED: 8.50, 7.50, 10.00, 4.25
- Opening stock submitted (146, 80, 65, 210)
- Generated API keys for Administrator on site `frontend`
- FastAPI backend running on port 8000 with endpoints:
  - /health
  - /api/v1/erpnext/status
  - /api/v1/products
  - /api/v1/stock
  - /api/v1/prices
- Verified stock and price data returned accurately from ERPNext
## Session 3 — Messaging, Dashboards, Zoho Adapter
- Telegram bot + webhook
- WhatsApp Cloud webhook
- React dashboard /dashboard + frontend/ Vite app
- Zoho Books OAuth2 read-only adapter
- /api/v1/integrations/status
