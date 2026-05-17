import hashlib
import time
from functools import wraps
from flask import jsonify


def timed(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        start = time.perf_counter()
        result = fn(*args, **kwargs)
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        if isinstance(result, dict):
            result["processing_time_ms"] = elapsed_ms
        return result
    return wrapper


def generate_batch_id(prefix="batch"):
    import uuid
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def phone_hash(number: str) -> str:
    return hashlib.sha256(number.encode()).hexdigest()[:16]


def api_response(data=None, message="success", status=200, error=None):
    body = {"status": "ok" if status < 400 else "error", "message": message}
    if data is not None:
        body["data"] = data
    if error is not None:
        body["error"] = error
    return jsonify(body), status


def paginate_query(query, page=1, per_page=50):
    page = max(1, page)
    per_page = min(100, max(1, per_page))
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    return {
        "items": [item.to_dict() for item in pagination.items],
        "total": pagination.total,
        "page": pagination.page,
        "per_page": pagination.per_page,
        "pages": pagination.pages,
        "has_next": pagination.has_next,
        "has_prev": pagination.has_prev,
    }
