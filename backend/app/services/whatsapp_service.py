import httpx

from app.config import settings

GRAPH = "https://graph.facebook.com/v20.0"


def _headers() -> dict:
    return {"Authorization": "Bearer " + settings.whatsapp_token}


async def _download_media(media_id: str) -> bytes:
    async with httpx.AsyncClient(timeout=60.0) as client:
        meta = await client.get(GRAPH + "/" + media_id, headers=_headers())
        meta.raise_for_status()
        url = meta.json().get("url")
        r = await client.get(url, headers=_headers())
        r.raise_for_status()
        return r.content


async def _send_text(phone_number_id: str, to: str, text: str) -> None:
    async with httpx.AsyncClient(timeout=30.0) as client:
        await client.post(
            GRAPH + "/" + phone_number_id + "/messages",
            headers=_headers(),
            json={"messaging_product": "whatsapp", "to": to, "type": "text",
                  "text": {"body": text[:4000]}},
        )


async def process_whatsapp_payload(payload: dict) -> None:
    if not settings.whatsapp_token or not settings.whatsapp_phone_number_id:
        return
    try:
        entry = (payload.get("entry") or [])[0]
        change = (entry.get("changes") or [])[0]
        value = change.get("value") or {}
        messages = value.get("messages") or []
        if not messages:
            return
        msg = messages[0]
        sender = msg.get("from")
        phone_number_id = settings.whatsapp_phone_number_id
        if msg.get("type") == "text":
            text = (msg.get("text") or {}).get("body", "").strip().lower()
            if text in ("hi", "hello", "help", "start"):
                await _send_text(phone_number_id, sender,
                                 "AI Employee ready. Send a product photo to get SKU, live stock, selling price and warehouse.")
            else:
                await _send_text(phone_number_id, sender, "Please send a product photo (image).")
            return
        if msg.get("type") != "image":
            await _send_text(phone_number_id, sender, "Please send a product photo (image).")
            return
        media_id = (msg.get("image") or {}).get("id")
        content = await _download_media(media_id)
        from app.services.telegram_service import format_result, recognize_bytes
        data = await recognize_bytes(content, filename="whatsapp.jpg")
        await _send_text(phone_number_id, sender, format_result(data))
    except Exception as exc:
        print("whatsapp processing error:", exc)
