import httpx

from app.config import settings

BASE = settings.erpnext_base_url.rstrip("/")
H = {"Authorization": f"token {settings.erpnext_api_key}:{settings.erpnext_api_secret}"}
TARGET = {"PVC-ELB-090": 8.5, "PVC-ELB-045": 7.5, "PVC-TEE-090": 10.0, "PVC-CPL-025": 4.25}

r = httpx.get(
    BASE + "/api/resource/Item Price",
    headers=H,
    params={
        "fields": '["name","item_code","price_list","price_list_rate"]',
        "filters": '[["price_list","=","Standard Selling"]]',
        "limit_page_length": 100,
    },
    timeout=20,
)
rows = r.json().get("data", [])
for row in rows:
    code = row["item_code"]
    if code in TARGET:
        want = float(TARGET[code])
        if abs(float(row["price_list_rate"]) - want) > 1e-6:
            rr = httpx.put(
                BASE + "/api/resource/Item Price/" + row["name"],
                headers=H, json={"price_list_rate": want}, timeout=20,
            )
            print(code, row["name"], row["price_list_rate"], "->", want, rr.status_code)
print("prices checked")
