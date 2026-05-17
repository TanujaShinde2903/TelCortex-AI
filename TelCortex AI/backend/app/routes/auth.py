import logging
from flask import Blueprint, request, current_app
from app.extensions import db
from app.models.user import User, VALID_ROLES
from app.services.auth_service import register_user, authenticate
from app.utils.helpers import api_response
from app.utils.auth_decorators import role_required

logger = logging.getLogger(__name__)

auth_bp = Blueprint("auth", __name__)


def _auth_enabled() -> bool:
    return bool(current_app.config.get("JWT_SECRET_KEY"))


@auth_bp.route("/login", methods=["POST"])
def login():
    if not _auth_enabled():
        return api_response(
            data={"token": "", "user": {"username": "dev", "role": "admin"}},
            message="Auth disabled — dev mode",
        )

    body = request.get_json(silent=True) or {}
    username = body.get("username", "").strip()
    password = body.get("password", "")

    if not username or not password:
        return api_response(message="Username and password required", status=400)

    result = authenticate(username, password)
    if not result:
        return api_response(message="Invalid credentials", status=401)

    return api_response(data=result, message="Login successful")


@auth_bp.route("/register", methods=["POST"])
@role_required("admin")
def register():
    if not _auth_enabled():
        return api_response(message="Auth disabled — cannot register", status=400)

    body = request.get_json(silent=True) or {}
    username = body.get("username", "").strip()
    email = body.get("email", "").strip()
    password = body.get("password", "")
    role = body.get("role", "viewer")

    if not all([username, email, password]):
        return api_response(message="username, email, and password are required", status=400)

    try:
        user = register_user(username, email, password, role)
        return api_response(data=user.to_dict(), message="User registered", status=201)
    except ValueError as e:
        return api_response(message=str(e), status=400)


@auth_bp.route("/me", methods=["GET"])
def get_current_user():
    if not _auth_enabled():
        return api_response(data={"username": "dev", "role": "admin", "email": "dev@telcortex.ai"})

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        return api_response(message="Not authenticated", status=401)

    from flask_jwt_extended import decode_token
    try:
        decoded = decode_token(auth_header.split(" ", 1)[1])
        user_id = decoded.get("sub")
        user = db.session.get(User, int(user_id))
        if not user:
            return api_response(message="User not found", status=404)
        return api_response(data=user.to_dict())
    except Exception:
        return api_response(message="Invalid or expired token", status=401)


@auth_bp.route("/users", methods=["GET"])
@role_required("admin")
def list_users():
    if not _auth_enabled():
        return api_response(data=[])

    users = User.query.order_by(User.created_at.desc()).all()
    return api_response(data=[u.to_dict() for u in users])


@auth_bp.route("/status", methods=["GET"])
def auth_status():
    """Public endpoint to check if auth is enabled."""
    return api_response(data={
        "auth_enabled": _auth_enabled(),
        "roles": list(VALID_ROLES),
    })
