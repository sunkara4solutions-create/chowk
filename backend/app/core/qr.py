"""
Worker gate-pass QR codes. The payload is signed so a printed card can't be forged
for another worker: CHOWK1:<worker_id>:<hmac>.
"""
import base64
import hashlib
import hmac
import io
from typing import Optional

import segno

from app.config import settings

PREFIX = "CHOWK1"


def _sign(worker_id: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), f"worker:{worker_id}".encode(), hashlib.sha256).hexdigest()[:16]


def worker_qr_payload(worker_id) -> str:
    worker_id = str(worker_id)
    return f"{PREFIX}:{worker_id}:{_sign(worker_id)}"


def parse_worker_qr(payload: str) -> Optional[str]:
    """Returns the worker_id if the payload is a valid signed Chowk QR, else None."""
    parts = (payload or "").strip().split(":")
    if len(parts) != 3 or parts[0] != PREFIX:
        return None
    _, worker_id, sig = parts
    if not hmac.compare_digest(sig, _sign(worker_id)):
        return None
    return worker_id


def worker_qr_png(worker_id, scale: int = 10) -> bytes:
    buf = io.BytesIO()
    segno.make(worker_qr_payload(worker_id), error="m").save(buf, kind="png", scale=scale, border=2)
    return buf.getvalue()


def worker_qr_data_uri(worker_id, scale: int = 6) -> str:
    return "data:image/png;base64," + base64.b64encode(worker_qr_png(worker_id, scale)).decode()
