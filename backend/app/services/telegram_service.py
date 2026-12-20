import os
from typing import Any

import httpx

from app.config import settings

TELEGRAM_API = "https://api.telegram.org"


def bot_token() -> str:
    return settings.telegram_bot_token


def api_base() -> str:
    return os.getenv("AI_EMPLOYEE_API_BASE", "http://127.0.0.1:8000")


async def tg(method: str, **payload: Any) -> dict:
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(f"{TELEGRAM_API}/bot{bot_token()}/{method}", json=payload)
        return r.json()


async def _download_file(file_id: str) -> bytes:
    token = bot_token()
    async with httpx.AsyncClient(timeout=60.0) as client:
        meta = await client.get(f"{TELEGRAM_API}/bot{token}/getFile", params={"file_id": file_id})
        file_path = (meta.json().get("result") or {}).get("file_path")
        if not file_path:
            raise RuntimeError("getFile failed")
        r = await client.get(f"{TELEGRAM_API}/file/bot{token}/{file_path}")
        r.raise_for_status()
        return r.content


def format_result(data: dict) -> str:
    status = data.get("status", "unknown")
    top = data.get("top_match")
    if not top:
        return "Product not recognized. " + str(data.get("message", ""))
    lines = []
    if status == "matched":
        lines.append("MATCHED - " + str(round(top.get("confidence", 0) * 100)) + "% confidence")
    elif status == "uncertain":
        lines.append("PLEASE CONFIRM - best match " + str(round(top.get("confidence", 0) * 100)) + "%")
    else:
        lines.append("NOT RECOGNIZED - rejected (below threshold)")
    lines.append(str(data.get("message", "")))
    lines.append("")
    lines.append("Product: " + str(top.get("product_name")))
    lines.append("SKU: " + str(top.get("sku")))
    lines.append("Brand: " + str(top.get("brand") or "-"))
    lines.append("Size / UOM: " + str(top.get("uom")))
    lines.append("Available stock: " + str(top.get("available_stock")) + " " + str(top.get("uom")))
    lines.append("Selling price: " + str(top.get("selling_price")) + " " + str(top.get("currency")))
    lines.append("Warehouse: " + str(top.get("warehouse") or "N/A"))
    similar = data.get("similar_products") or []
    if similar:
        lines.append("")
        lines.append("Similar products:")
        for s in similar[:3]:
            lines.append("- " + str(s.get("product_name")) + " (" + str(s.get("sku")) + ")")
    return "\n".join(lines)


async def recognize_bytes(content: bytes, filename: str = "photo.jpg") -> dict:
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.post(
            api_base() + "/api/v1/recognition/search",
            files={"file": (filename, content, "image/jpeg")},
        )
        r.raise_for_status()
        return r.json()


async def process_update(update: dict) -> None:
    if not bot_token():
        return
    message = update.get("message") or update.get("edited_message") or {}
    chat_id = (message.get("chat") or {}).get("id")
    if not chat_id:
        return
    text = (message.get("text") or "").strip()
    if text in ("/start", "/help"):
        await tg("sendMessage", chat_id=chat_id,
                 text="AI Employee ready.\nSend a product photo to get SKU, live stock, selling price and warehouse from the company ERP.")
        return
    photos = message.get("photo") or []
    document = message.get("document") or {}
    file_id = None
    if photos:
        file_id = photos[-1].get("file_id")
    elif str(document.get("mime_type") or "").startswith("image/"):
        file_id = document.get("file_id")
    if not file_id:
        if text:
            await tg("sendMessage", chat_id=chat_id, text="Please send a product photo (image).")
        return
    try:
        content = await _download_file(file_id)
        data = await recognize_bytes(content)
        reply = format_result(data)
    except Exception as exc:
        reply = "Error contacting AI Employee backend: " + str(exc)
    await tg("sendMessage", chat_id=chat_id, text=reply)
