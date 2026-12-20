# AI Employee

**Every company should have its own AI employee.**

AI Employee is a commercial AI business platform. An employee sends a photo of a product; the AI recognizes it against the company catalogue and returns **verified live stock, selling price, SKU and warehouse from the accounting/ERP system**.

First vertical: **Building Materials** (synthetic company in ERPNext). Long-term: multi-company SaaS.

## What works in this MVP

- **ERPNext REST adapter** (read-only, token auth): `/api/v1/products`, `/api/v1/stock`, `/api/v1/prices`, `/api/v1/erpnext/status`
- **PostgreSQL 16 + pgvector** product knowledge base: Companies, Products, ProductImages (512-dim embeddings), RecognitionEvents
- **Product sync**: `POST /api/v1/products/sync`
- **Image registration**: `POST /api/v1/products/{sku}/images`
- **Visual recognition**: `POST /api/v1/recognition/search` — pgvector cosine similarity + confidence thresholds:
  - `matched` — exact match + live ERPNext stock/price/warehouse
  - `uncertain` — "Please confirm product size or SKU"
  - `unknown` — rejected, never fabricates data
- **Demo UI**: `/demo` — upload photo → matched product card + similar products
- **API docs**: `/docs`

## Quick start

1. `cd infra/db && docker compose up -d`
2. Start ERPNext on port 8081 (site `frontend`) — `infra/erpnext-pwd.yml`
3. `cd backend && pip install -r requirements.txt && cp .env.example .env` (fill keys)
4. `uvicorn app.main:app --reload --port 8000`
5. `python scripts/seed_demo.py`
6. Open `http://localhost:8000/demo`

## Safety

- Never invents stock, prices, SKUs or availability — all from ERPNext
- Read-only accounting integration; secrets in `.env` (ignored by git)
- Multi-tenant-ready schema (`company_id` isolation)
- Upload validation: image-only, 15 MB limit, isolated media folders


## Integrations

### Telegram bot
- Long-polling bot: `python scripts/telegram_bot.py` (photo → SKU card with live stock/price/warehouse)
- Webhook ready: `POST /api/v1/telegram/webhook` (header `X-Telegram-Bot-Api-Secret-Token`)
- Requires `TELEGRAM_BOT_TOKEN` (from @BotFather) in `backend/.env`

### WhatsApp Cloud API
- Webhook: `GET/POST /api/v1/whatsapp/webhook` (verify token + media download + reply)
- Requires Meta credentials: `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN` + public HTTPS

### React dashboard
- Works now: `http://localhost:8000/dashboard`
- Full Vite + React + TypeScript project in `frontend/`: `cd frontend && npm install && npm run dev` → `http://localhost:5173`

### Zoho Books adapter (read-only, OAuth2 refresh token)
- `backend/app/services/zoho_books.py`
- Status: `GET /api/v1/zoho/status`
- Env: `ZOHO_CLIENT_ID`, `ZOHO_CLIENT_SECRET`, `ZOHO_REFRESH_TOKEN`, `ZOHO_ORGANIZATION_ID`

### Integrations status
- `GET /api/v1/integrations/status`
