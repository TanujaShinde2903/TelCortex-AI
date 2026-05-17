import logging
from datetime import datetime
from flask_jwt_extended import create_access_token
from app.extensions import db
from app.models.user import User, VALID_ROLES

logger = logging.getLogger(__name__)


def register_user(username: str, email: str, password: str, role: str = "viewer") -> User:
    if role not in VALID_ROLES:
        raise ValueError(f"Invalid role: {role}. Must be one of {VALID_ROLES}")

    if User.query.filter_by(username=username).first():
        raise ValueError(f"Username '{username}' already exists")

    if User.query.filter_by(email=email).first():
        raise ValueError(f"Email '{email}' already registered")

    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters")

    user = User(username=username, email=email, role=role)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    logger.info("User registered: %s (role=%s)", username, role)
    return user


def authenticate(username: str, password: str) -> dict | None:
    """Validate credentials and return JWT token + user info, or None."""
    user = User.query.filter_by(username=username).first()
    if not user or not user.check_password(password):
        return None

    if not user.is_active:
        return None

    user.last_login = datetime.utcnow()
    db.session.commit()

    token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": user.role, "username": user.username, "operator_id": "default"},
    )
    return {
        "token": token,
        "user": user.to_dict(),
    }


def seed_default_admin():
    """Create a default admin account on first startup if no users exist."""
    if User.query.first() is not None:
        return
    try:
        register_user(
            username="admin",
            email="admin@telcortex.ai",
            password="admin123",
            role="admin",
        )
        logger.info("Default admin user created (admin / admin123)")
    except Exception as e:
        logger.warning("Could not seed default admin: %s", e)
