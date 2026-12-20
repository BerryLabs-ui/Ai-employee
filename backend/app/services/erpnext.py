from typing import Any

import httpx

from app.config import settings


class ERPNextError(Exception):
    """Raised when ERPNext returns an error or is unreachable."""


class ERPNextClient:
    def __init__(self) -> None:
        self.base_url = settings.erpnext_base_url.rstrip("/")
        self.headers = {
            "Authorization": f"token {settings.erpnext_api_key}:{settings.erpnext_api_secret}",
            "Accept": "application/json",
        }

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                response = await client.get(url, headers=self.headers, params=params)
        except httpx.RequestError as exc:
            raise ERPNextError(f"Could not reach ERPNext at {url}: {exc}") from exc

        if response.status_code >= 400:
            raise ERPNextError(
                f"ERPNext returned {response.status_code}: {response.text[:500]}"
            )
        return response.json()

    async def test_connection(self) -> Any:
        return await self._get("/api/method/frappe.auth.get_logged_user")

    async def list_items(self) -> list[dict[str, Any]]:
        data = await self._get(
            "/api/resource/Item",
            params={
                "fields": '["name","item_name","item_group","brand","stock_uom","disabled"]',
                "limit_page_length": 100,
            },
        )
        return data.get("data", [])

    async def list_stock_bins(self, warehouse: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "fields": '["item_code","warehouse","actual_qty","reserved_qty","projected_qty"]',
            "limit_page_length": 100,
        }
        if warehouse:
            params["filters"] = f'[["warehouse","=","{warehouse}"]]'

        data = await self._get("/api/resource/Bin", params=params)
        return data.get("data", [])

    async def list_item_prices(self, price_list: str | None = None) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "fields": '["item_code","price_list","price_list_rate","currency","uom"]',
            "limit_page_length": 100,
        }
        if price_list:
            params["filters"] = f'[["price_list","=","{price_list}"]]'

        data = await self._get("/api/resource/Item Price", params=params)
        return data.get("data", [])


erpnext_client = ERPNextClient()