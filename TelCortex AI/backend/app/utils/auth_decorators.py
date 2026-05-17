from functools import wraps
from flask import current_app, request
from flask_jwt_extended import verify_jwt_in_request, get_jwt
from app.utils.helpers import api_response


def auth_required(fn):
    """Require a valid JWT if auth is enabled. Pass through if disabled."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_app.config.get("JWT_SECRET_KEY"):
            return fn(*args, **kwargs)
        try:
            verify_jwt_in_request()
        except Exception:
            return api_response(message="Authentication required", status=401)
        return fn(*args, **kwargs)
    return wrapper


def role_required(*allowed_roles):
    """Require JWT with one of the allowed roles. Pass through if auth disabled."""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if not current_app.config.get("JWT_SECRET_KEY"):
                return fn(*args, **kwargs)
            try:
                verify_jwt_in_request()
            except Exception:
                return api_response(message="Authentication required", status=401)
            claims = get_jwt()
            user_role = claims.get("role", "")
            if user_role not in allowed_roles:
                return api_response(
                    message=f"Insufficient permissions. Required: {', '.join(allowed_roles)}",
                    status=403,
                )
            return fn(*args, **kwargs)
        return wrapper
    return decorator
