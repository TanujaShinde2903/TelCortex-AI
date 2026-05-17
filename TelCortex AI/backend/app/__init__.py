import logging
from flask import Flask, jsonify
from app.config import Config
from app.extensions import db, socketio, cors, limiter, jwt


def create_app(config_class=Config):
    app = Flask(__name__)
    app.url_map.strict_slashes = False
    app.config.from_object(config_class)

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    app.logger.setLevel(logging.INFO)

    db.init_app(app)
    socketio.init_app(
        app,
        cors_allowed_origins=app.config["CORS_ORIGINS"],
        async_mode="threading",
        logger=False,
        engineio_logger=False,
    )
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
    limiter.init_app(app)

    if app.config.get("JWT_SECRET_KEY"):
        jwt.init_app(app)
        app.logger.info("JWT authentication ENABLED")
    else:
        app.logger.info("JWT authentication DISABLED (no JWT_SECRET_KEY set)")

    from app.routes.cdr import cdr_bp
    from app.routes.agents import agents_bp
    from app.routes.alerts import alerts_bp
    from app.routes.metrics import metrics_bp
    from app.routes.query import query_bp
    from app.routes.subscribers import subscribers_bp
    from app.routes.tickets import tickets_bp
    from app.routes.notifications import notifications_bp
    from app.routes.actions import actions_bp
    from app.routes.towers import towers_bp
    from app.routes.agent_config import agent_config_bp
    from app.routes.admin import admin_bp
    from app.routes.auth import auth_bp
    from app.routes.chatbot import chatbot_bp
    from app.routes.dispatch import dispatch_bp
    from app.routes.sim import sim_bp
    from app.routes.command_center import command_center_bp
    from app.routes.operators import operators_bp

    app.register_blueprint(cdr_bp, url_prefix="/api/cdr")
    app.register_blueprint(agents_bp, url_prefix="/api/agents")
    app.register_blueprint(alerts_bp, url_prefix="/api/alerts")
    app.register_blueprint(metrics_bp, url_prefix="/api/metrics")
    app.register_blueprint(query_bp, url_prefix="/api/query")
    app.register_blueprint(subscribers_bp, url_prefix="/api/subscribers")
    app.register_blueprint(tickets_bp, url_prefix="/api/tickets")
    app.register_blueprint(notifications_bp, url_prefix="/api/notifications")
    app.register_blueprint(actions_bp, url_prefix="/api/actions")
    app.register_blueprint(towers_bp, url_prefix="/api/towers")
    app.register_blueprint(agent_config_bp, url_prefix="/api/agents/config")
    app.register_blueprint(admin_bp, url_prefix="/api/admin")
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(chatbot_bp, url_prefix="/api/chatbot")
    app.register_blueprint(dispatch_bp, url_prefix="/api/dispatch")
    app.register_blueprint(sim_bp, url_prefix="/api/sim")
    app.register_blueprint(command_center_bp, url_prefix="/api/command-center")
    app.register_blueprint(operators_bp, url_prefix="/api/operators")

    from app.sockets import events as _events  # noqa: F841

    @app.route("/api/health")
    def health():
        return {"status": "healthy", "service": "TelCortex-ai"}

    with app.app_context():
        db.create_all()
        _apply_migrations(app)
        from app.services.agent_config_service import seed_defaults
        seed_defaults()
        try:
            from app.services.operator_service import seed_operators
            seed_operators()
        except Exception:
            app.logger.exception("Operator seeding skipped at startup")
        try:
            from app.services.operator_demo_data_service import seed_operator_demo_data
            demo_summary = seed_operator_demo_data()
            if not demo_summary.get("skipped"):
                app.logger.info("Operator demo data: %s", demo_summary)
        except Exception:
            app.logger.exception("Operator demo data seeding skipped at startup")
        if app.config.get("JWT_SECRET_KEY"):
            from app.services.auth_service import seed_default_admin
            seed_default_admin()
        try:
            from app.services.cdr_simulator import _ensure_towers
            summary = _ensure_towers()
            app.logger.info(
                "Tower geo sync on startup: %d updated, %d created",
                summary["updated"], summary["created"],
            )
        except Exception:
            app.logger.exception("Tower geo sync skipped at startup")

    return app


def _apply_migrations(app):
    """Add columns that were introduced after the initial schema."""
    import sqlalchemy

    migrations = [
        ("alerts", "correlation_id", "VARCHAR(50)"),
        ("alerts", "feedback", "VARCHAR(20)"),
        ("alerts", "feedback_by", "VARCHAR(50)"),
        ("alerts", "feedback_at", "DATETIME"),
        ("alerts", "feedback_notes", "TEXT"),
        ("alerts", "auto_resolved", "BOOLEAN DEFAULT 0"),
        ("alerts", "resolution_note", "TEXT"),
        ("tickets", "acknowledged_at", "DATETIME"),
        ("tickets", "acknowledged_by", "VARCHAR(50)"),
        # Multi-operator tenancy
        ("cdr_records",        "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("agent_results",      "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("alerts",             "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("network_metrics",    "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("subscriber_profiles","operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("tickets",            "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("actions",            "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("sim_cards",          "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("field_dispatches",   "operator_id", "VARCHAR(50) DEFAULT 'default'"),
    ]
    with db.engine.connect() as conn:
        for table, column, col_type in migrations:
            try:
                conn.execute(sqlalchemy.text(
                    f"ALTER TABLE {table} ADD COLUMN {column} {col_type}"
                ))
                conn.commit()
                app.logger.info("Migration: added %s.%s", table, column)
            except Exception:
                pass
