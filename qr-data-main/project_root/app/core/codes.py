from typing import Optional, List, Dict
from PIL import Image
import io
import os

def _scale_nearest_exact(img: Image.Image, target: int) -> Image.Image:
    w, h = img.size
    if w == h and w != 0:
        k = max(1, round(target / w))
        out = img.resize((w * k, h * k), Image.NEAREST)
        if out.size[0] != target:
            out = out.resize((target, target), Image.NEAREST)
        return out
    return img.resize((target, target), Image.NEAREST)

def generate_qr(text: str, size: int = 300, preferred_ecc: str = "H") -> Image.Image:
    import qrcode
    from PIL import Image
    from qrcode.constants import ERROR_CORRECT_L, ERROR_CORRECT_M, ERROR_CORRECT_Q, ERROR_CORRECT_H

    ecc_map = {
        "L": ERROR_CORRECT_L,
        "M": ERROR_CORRECT_M,
        "Q": ERROR_CORRECT_Q,
        "H": ERROR_CORRECT_H,
    }
    order = ["H", "Q", "M", "L"]
    start = order.index(preferred_ecc) if preferred_ecc in order else 0
    try_levels = order[start:]

    last_err: Optional[Exception] = None
    for lvl in try_levels:
        try:
            qr = qrcode.QRCode(
                version=None,
                error_correction=ecc_map[lvl],
                box_size=10,
                border=4
            )
            qr.add_data(text)
            qr.make(fit=True)
            n_modules = len(qr.get_matrix())
            border = qr.border
            total_modules = n_modules + border * 2
            box_size = max(1, size // total_modules)
            qr.box_size = box_size
            img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
            out_w = total_modules * box_size
            if out_w != size:
                img = _scale_nearest_exact(img, size)

            # ---- вставляем логотип ----
            logo_path = os.path.join(os.path.dirname(__file__), "..", "static", "star.png")
            logo_path = os.path.abspath(logo_path)
            if os.path.exists(logo_path):
                logo = Image.open(logo_path).convert("RGBA")
                logo_size = size // 5
                logo = logo.resize((logo_size, logo_size), Image.LANCZOS)
                pos = ((img.size[0] - logo.size[0]) // 2, (img.size[1] - logo.size[1]) // 2)
                img.paste(logo, pos, mask=logo)

            return img
        except Exception as e:
            last_err = e
            continue
    raise ValueError("Слишком длинный текст для QR даже на уровне L") from last_err
def generate_dm(text: str, size: int = 300) -> Image.Image:
    from pylibdmtx.pylibdmtx import encode as dm_encode
    en = dm_encode(text.encode("utf-8"))
    base = Image.frombytes('RGB', (en.width, en.height), en.pixels)
    return _scale_nearest_exact(base, size)

def save_image(img: Image.Image, full_path: str) -> None:
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    img.save(full_path, "PNG", optimize=True)

def decode_qr(pil_img: Image.Image) -> Optional[str]:
    import numpy as np
    import cv2
    img = pil_img.convert("RGB")
    arr = np.array(img)
    detector = cv2.QRCodeDetector()
    data, points, _ = detector.detectAndDecode(arr)
    if data:
        return data.strip()
    return None

def decode_dm(pil_img: Image.Image) -> Optional[str]:
    from pylibdmtx.pylibdmtx import decode as dm_decode
    res = dm_decode(pil_img)
    if res:
        try:
            return res[0].data.decode("utf-8").strip()
        except Exception:
            return res[0].data.decode("latin-1", errors="replace").strip()
    return None

def decode_auto(pil_img: Image.Image) -> List[Dict]:
    out: List[Dict] = []
    dm = decode_dm(pil_img)
    if dm:
        out.append({"type": "DM", "text": dm})
        return out
    qr = decode_qr(pil_img)
    if qr:
        out.append({"type": "QR", "text": qr})
        return out
    for angle in (90, 180, 270):
        rotated = pil_img.rotate(angle, expand=True)
        dm = decode_dm(rotated)
        if dm:
            out.append({"type": "DM", "text": dm})
            break
        qr = decode_qr(rotated)
        if qr:
            out.append({"type": "QR", "text": qr})
            break
    return out