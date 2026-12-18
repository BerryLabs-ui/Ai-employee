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