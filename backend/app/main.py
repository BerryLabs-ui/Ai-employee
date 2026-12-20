import hashlib
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Query, UploadFile
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Base, engine, get_db
from app.models import Company, Product, ProductImage, RecognitionEvent
from app.services.embeddings import image_to_embedding
from app.routers.integrations import router as integrations_router
from app.services.erpnext import ERPNextError, erpnext_client

BASE_DIR = Path(__file__).resolve().parent.parent
MEDIA_DIR = BASE_DIR / "media"
PRODUCTS_MEDIA_DIR = MEDIA_DIR / "products"
STATIC_DIR = BASE_DIR / "static"
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
PRODUCTS_MEDIA_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="AI Employee API",
    description="AI Employee platform - visual product recognition + live ERPNext stock/price lookup",
    version="0.2.0",
    lifespan=lifespan,
)

app.mount("/media", StaticFiles(directory=str(MEDIA_DIR)), name="media")
app.include_router(integrations_router)
app.mount("/demo", StaticFiles(directory=str(STATIC_DIR), html=True), name="demo")


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/erpnext/status")
async def erpnext_status() -> dict:
    try:
        result = await erpnext_client.test_connection()
        return {"connected": True, "erpnext_response": result}
    except ERPNextError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/products")
async def get_products() -> dict:
    try:
        items = await erpnext_client.list_items()
        return {"count": len(items), "items": items}
    except ERPNextError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/stock")
async def get_stock(warehouse: str | None = Query(default=None)) -> dict:
    try:
        bins = await erpnext_client.list_stock_bins(warehouse=warehouse)
        return {"count": len(bins), "stock": bins}
    except ERPNextError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/prices")
async def get_prices(price_list: str | None = Query(default="Standard Selling")) -> dict:
    try:
        prices = await erpnext_client.list_item_prices(price_list=price_list)
        return {"count": len(prices), "prices": prices}
    except ERPNextError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def get_or_create_default_company(db: Session) -> Company:
    company = db.scalar(select(Company).where(Company.name == "tmgt Building Materials LLC"))
    if company is None:
        company = Company(
            name="tmgt Building Materials LLC",
            erpnext_company_name="tmgt Building Materials LLC",
        )
        db.add(company)
        db.commit()
        db.refresh(company)
    return company


@app.post("/api/v1/products/sync")
async def sync_products_from_erpnext(db: Session = Depends(get_db)) -> dict:
    try:
        items = await erpnext_client.list_items()
    except ERPNextError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    company = get_or_create_default_company(db)
    created = 0
    updated = 0
    for item in items:
        sku = item.get("name")
        if not sku:
            continue
        product = db.scalar(
            select(Product).where(Product.company_id == company.id, Product.sku == sku)
        )
        if product is None:
            product = Product(
                company_id=company.id,
                sku=sku,
                name=item.get("item_name") or sku,
                item_group=item.get("item_group"),
                brand=item.get("brand"),
                uom=item.get("stock_uom"),
                disabled=bool(item.get("disabled")),
            )
            db.add(product)
            created += 1
        else:
            product.name = item.get("item_name") or product.name
            product.item_group = item.get("item_group")
            product.brand = item.get("brand")
            product.uom = item.get("stock_uom")
            product.disabled = bool(item.get("disabled"))
            updated += 1
    db.commit()
    return {
        "company": company.name,
        "created": created,
        "updated": updated,
        "total_from_erpnext": len(items),
    }


@app.post("/api/v1/products/{sku}/images")
async def upload_product_image(
    sku: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    product = db.scalar(select(Product).where(Product.sku == sku))
    if product is None:
        raise HTTPException(
            status_code=404,
            detail=f"Product SKU '{sku}' not found. Run POST /api/v1/products/sync first.",
        )
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed.")

    sku_dir = PRODUCTS_MEDIA_DIR / sku
    sku_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "upload.jpg").suffix.lower() or ".jpg"
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    destination = sku_dir / stored_name

    content = await file.read()
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image must be under 15 MB.")

    destination.write_bytes(content)
    embedding = image_to_embedding(content)
    sha256_hash = hashlib.sha256(content).hexdigest()
    relative_path = destination.relative_to(BASE_DIR).as_posix()

    image_record = ProductImage(
        product_id=product.id,
        file_path=relative_path,
        original_filename=file.filename,
        content_type=file.content_type,
        file_size=len(content),
        sha256=sha256_hash,
        embedding=embedding,
    )
    db.add(image_record)
    db.commit()
    db.refresh(image_record)

    return {
        "id": image_record.id,
        "sku": product.sku,
        "file_path": image_record.file_path,
        "url": f"/{relative_path}",
        "sha256": image_record.sha256,
        "file_size": image_record.file_size,
        "embedding_dim": len(embedding),
    }


@app.get("/api/v1/products/{sku}/images")
def list_product_images(sku: str, db: Session = Depends(get_db)) -> dict:
    product = db.scalar(select(Product).where(Product.sku == sku))
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product SKU '{sku}' not found.")
    images = db.scalars(
        select(ProductImage).where(ProductImage.product_id == product.id)
    ).all()
    return {
        "sku": sku,
        "count": len(images),
        "images": [
            {
                "id": img.id,
                "file_path": img.file_path,
                "url": f"/{img.file_path}",
                "original_filename": img.original_filename,
                "file_size": img.file_size,
                "has_embedding": img.embedding is not None,
            }
            for img in images
        ],
    }


@app.post("/api/v1/recognition/search")
async def recognize_product(
    file: UploadFile = File(...),
    top_k: int = Query(default=5, ge=1, le=10),
    db: Session = Depends(get_db),
) -> dict:
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Only image files are allowed.")
    content = await file.read()
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image must be under 15 MB.")

    query_vec = image_to_embedding(content)
    distance_expr = ProductImage.embedding.cosine_distance(query_vec)

    rows = db.execute(
        select(ProductImage, Product, distance_expr)
        .join(Product, Product.id == ProductImage.product_id)
        .where(ProductImage.embedding.is_not(None))
        .order_by(distance_expr)
        .limit(30)
    ).all()

    best_by_product: dict[int, dict] = {}
    for img, prod, dist in rows:
        score = 1.0 - float(dist)
        current = best_by_product.get(prod.id)
        if current is None or score > current["confidence"]:
            best_by_product[prod.id] = {
                "product": prod,
                "image": img,
                "confidence": score,
            }

    candidates = sorted(
        best_by_product.values(), key=lambda x: x["confidence"], reverse=True
    )[:top_k]

    if not candidates:
        return {
            "status": "unknown",
            "message": "No registered product images found. Upload product images first.",
            "top_match": None,
            "similar_products": [],
        }

    try:
        items = await erpnext_client.list_items()
        bins = await erpnext_client.list_stock_bins()
        prices = await erpnext_client.list_item_prices("Standard Selling")
    except ERPNextError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Cannot verify live ERPNext stock/price: {exc}",
        ) from exc

    item_map = {i.get("name"): i for i in items}
    price_map = {p.get("item_code"): p for p in prices}

    stock_map: dict[str, dict] = {}
    for b in bins:
        sku_code = b.get("item_code")
        qty = float(b.get("actual_qty") or 0)
        wh = b.get("warehouse") or ""
        current = stock_map.get(sku_code)
        if (
            current is None
            or ("Dubai" in wh and qty > 0)
            or qty > current.get("available_stock", 0)
        ):
            stock_map[sku_code] = {
                "available_stock": qty,
                "warehouse": wh,
                "reserved_qty": float(b.get("reserved_qty") or 0),
                "projected_qty": float(b.get("projected_qty") or 0),
            }

    def enrich(cand: dict) -> dict:
        prod: Product = cand["product"]
        sku = prod.sku
        item = item_map.get(sku, {})
        st = stock_map.get(sku, {})
        pr = price_map.get(sku, {})
        return {
            "sku": sku,
            "product_name": prod.name,
            "brand": prod.brand or item.get("brand") or "Example Brand",
            "item_group": prod.item_group or item.get("item_group"),
            "uom": prod.uom or item.get("stock_uom") or "Nos",
            "confidence": round(float(cand["confidence"]), 4),
            "available_stock": st.get("available_stock"),
            "warehouse": st.get("warehouse"),
            "selling_price": pr.get("price_list_rate"),
            "currency": pr.get("currency", "AED"),
            "image_url": f"/{cand['image'].file_path}",
        }

    enriched = [enrich(c) for c in candidates]
    top = enriched[0]

    if top["confidence"] < 0.55:
        status = "unknown"
        message = (
            "Product not recognized in the company catalogue. "
            "Please upload a clearer photo or check the SKU."
        )
    elif top["confidence"] >= 0.86 and (
        len(enriched) == 1 or top["confidence"] - enriched[1]["confidence"] >= 0.03
    ):
        status = "matched"
        message = "Exact product match verified against catalogue and live ERPNext data."
    else:
        status = "uncertain"
        message = "I found multiple possible matches. Please confirm the product size or SKU."

    company = get_or_create_default_company(db)
    event = RecognitionEvent(
        company_id=company.id,
        image_path="inline_upload",
        matched_product_id=candidates[0]["product"].id if status == "matched" else None,
        confidence=top["confidence"],
        status=status,
    )
    db.add(event)
    db.commit()

    return {
        "status": status,
        "message": message,
        "top_match": top,
        "similar_products": enriched[1:],
    }
