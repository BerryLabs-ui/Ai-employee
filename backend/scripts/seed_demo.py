from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageEnhance

API = "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "docs" / "sample_images"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def make_image(sku: str, title: str, angle_text: str, bg: str, fg: str, shape: str) -> Path:
    img = Image.new("RGB", (512, 512), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([18, 18, 494, 494], outline=fg, width=5)
    d.text((36, 30), "AI EMPLOYEE DEMO CATALOGUE", fill=fg)
    d.text((36, 54), "Example Brand - PVC Pipe & Plumbing", fill=fg)
    d.text((36, 455), sku, fill=fg)
    d.text((36, 475), title, fill=fg)

    cx, cy = 256, 240
    if shape == "elbow90":
        d.rectangle([cx - 28, cy - 110, cx + 28, cy + 80], fill="#cbd5e1", outline=fg, width=4)
        d.rectangle([cx - 28, cy + 24, cx + 110, cy + 80], fill="#cbd5e1", outline=fg, width=4)
        d.arc([cx - 30, cy + 22, cx + 110, cy + 140], 180, 270, fill=fg, width=6)
        d.text((cx + 90, cy - 90), "90 deg", fill=fg)
    elif shape == "elbow45":
        d.line([cx - 90, cy + 100, cx + 90, cy - 100], fill="#cbd5e1", width=58)
        d.line([cx - 90, cy + 100, cx + 90, cy - 100], fill=fg, width=4)
        d.text((cx + 90, cy - 120), "45 deg", fill=fg)
    elif shape == "tee":
        d.rectangle([cx - 120, cy - 28, cx + 120, cy + 28], fill="#cbd5e1", outline=fg, width=4)
        d.rectangle([cx - 28, cy - 110, cx + 28, cy + 110], fill="#cbd5e1", outline=fg, width=4)
        d.text((cx + 90, cy - 110), "TEE", fill=fg)
    else:
        for i in range(-2, 3):
            d.rectangle(
                [cx - 110 + i * 6, cy - 40 + i * 12, cx + 110 - i * 6, cy + 40 + i * 12],
                outline=fg,
                width=4,
                fill="#94a3b8",
            )
        d.text((cx + 90, cy - 110), "25mm", fill=fg)

    d.text((cx - 30, cy + 150), angle_text, fill=fg)
    path = OUT_DIR / f"{sku}.png"
    img.save(path)
    return path


def make_query_from(elbow90_path: Path) -> Path:
    img = Image.open(elbow90_path).convert("RGB").rotate(5, fillcolor="#1e3a5f")
    img = ImageEnhance.Brightness(img).enhance(1.06)
    q = OUT_DIR / "query_pvc_elbow_90.png"
    img.save(q)
    return q


def main():
    with httpx.Client(timeout=60.0) as c:
        r = c.post(f"{API}/api/v1/products/sync")
        print("SYNC:", r.status_code, r.text[:300])

        specs = [
            ("PVC-ELB-090", "PVC Elbow 90 Degree", "90 deg ELBOW", "#1e3a5f", "#e2e8f0", "elbow90"),
            ("PVC-ELB-045", "PVC Elbow 45 Degree", "45 deg ELBOW", "#14532d", "#dcfce7", "elbow45"),
            ("PVC-TEE-090", "PVC Tee Fitting", "TEE FITTING", "#4c1d95", "#ede9fe", "tee"),
            ("PVC-CPL-025", "PVC Coupling", "COUPLING 25MM", "#7c2d12", "#ffedd5", "coupling"),
        ]
        paths = {}
        for sku, title, angle, bg, fg, shape in specs:
            p = make_image(sku, title, angle, bg, fg, shape)
            paths[sku] = p
            with p.open("rb") as fh:
                up = c.post(
                    f"{API}/api/v1/products/{sku}/images",
                    files={"file": (p.name, fh, "image/png")},
                )
            print(f"UPLOAD {sku}:", up.status_code, up.text[:220])

        query = make_query_from(paths["PVC-ELB-090"])
        with query.open("rb") as fh:
            rec = c.post(
                f"{API}/api/v1/recognition/search",
                files={"file": (query.name, fh, "image/png")},
            )
        print("RECOGNITION:", rec.status_code)
        print(rec.text[:1500])


if __name__ == "__main__":
    main()
