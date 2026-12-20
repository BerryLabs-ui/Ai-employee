import asyncio
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse

from app.config import settings
from app.services.telegram_service import process_update
from app.services.whatsapp_service import process_whatsapp_payload
from app.services.zoho_books import ZohoBooksClient, ZohoNotConfigured

router = APIRouter()

STATIC_DIR = Path(__file__).resolve().parents[2] / "static"


@router.get("/dashboard")
async def dashboard_page():
    path = STATIC_DIR / "dashboard.html"
    if not path.exists():
        raise HTTPException(status_code=404, detail="dashboard.html not found")
    return FileResponse(path)


@router.post("/api/v1/telegram/webhook")
async def telegram_webhook(request: Request, x_telegram_bot_api_secret_token: str | None = None):
    secret = settings.telegram_webhook_secret
    if secret and x_telegram_bot_api_secret_token != secret:
        raise HTTPException(status_code=403, detail="Invalid Telegram secret token")
    update = await request.json()
    asyncio.create_task(process_update(update))
    return {"ok": True}


@router.get("/api/v1/whatsapp/webhook")
async def whatsapp_verify(
    hub_mode: str = Query(alias="hub.mode", default=""),
    hub_verify_token: str = Query(alias="hub.verify_token", default=""),
    hub_challenge: str = Query(alias="hub.challenge", default=""),
):
    if settings.whatsapp_verify_token and hub_verify_token == settings.whatsapp_verify_token:
        return PlainTextResponse(hub_challenge)
    raise HTTPException(status_code=403, detail="Invalid WhatsApp verify token")


@router.post("/api/v1/whatsapp/webhook")
async def whatsapp_webhook(request: Request):
    payload = await request.json()
    asyncio.create_task(process_whatsapp_payload(payload))
    return {"ok": True}


@router.get("/api/v1/zoho/status")
async def zoho_status() -> dict:
    if not ZohoBooksClient.is_configured():
        return {"configured": False, "connected": False,
                "detail": "Set ZOHO_CLIENT_ID, ZOHO_CLIENT_SECRET, ZOHO_REFRESH_TOKEN, ZOHO_ORGANIZATION_ID"}
    try:
        client = ZohoBooksClient()
        items = await client.list_items()
        return {"configured": True, "connected": True, "items_count": len(items)}
    except ZohoNotConfigured as exc:
        return {"configured": False, "connected": False, "detail": str(exc)}
    except Exception as exc:
        return {"configured": True, "connected": False, "detail": str(exc)}


@router.get("/api/v1/integrations/status")
async def integrations_status() -> dict:
    return {
        "erpnext": {"base_url": settings.erpnext_base_url,
                    "configured": bool(settings.erpnext_api_key and settings.erpnext_api_secret),
                    "read_only": True},
        "telegram": {"configured": bool(settings.telegram_bot_token),
                     "webhook_path": "/api/v1/telegram/webhook",
                     "run": "python scripts/telegram_bot.py"},
        "whatsapp": {"configured": bool(settings.whatsapp_token and settings.whatsapp_phone_number_id),
                     "webhook_path": "/api/v1/whatsapp/webhook",
                     "mode": "WhatsApp Cloud API webhook (needs Meta credentials + HTTPS)"},
        "zoho_books": {"configured": ZohoBooksClient.is_configured(),
                       "status_endpoint": "/api/v1/zoho/status"},
        "dashboard": {"url": "/dashboard", "demo_ui": "/demo", "api_docs": "/docs"},
    }
