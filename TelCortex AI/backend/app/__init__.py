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
    from app.routes.churn import churn_bp
    from app.routes.congestion import congestion_bp
    from app.routes.unified_analysis import unified_analysis_bp
    from app.routes.llm_health import llm_health_bp
    from app.routes.predictions import predictions_bp
    from app.routes.model_health import model_health_bp
    from app.routes.retention_campaigns import retention_bp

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
    app.register_blueprint(churn_bp, url_prefix="/api/churn")
    app.register_blueprint(congestion_bp, url_prefix="/api/congestion")
    app.register_blueprint(unified_analysis_bp, url_prefix="/api/unified-analysis")
    app.register_blueprint(llm_health_bp, url_prefix="/api/llm")
    app.register_blueprint(predictions_bp, url_prefix="/api/predictions")
    app.register_blueprint(model_health_bp, url_prefix="/api/model-health")
    app.register_blueprint(retention_bp, url_prefix="/api/retention")

    from app.sockets import events as _events  # noqa: F841

    @app.route("/api/health")
    def health():
        return {"status": "healthy", "service": "TelCortex-ai"}

    with app.app_context():
        # Apply LLM rate-limiter config (must run before any agent calls)
        from app.agents.base import _configure_rate_limiter
        _configure_rate_limiter(
            max_concurrent=app.config.get("LLM_CONCURRENCY", 1),
            min_gap=app.config.get("LLM_MIN_GAP_SECONDS", 4.0),
        )
        app.logger.info(
            "LLM rate-limiter: concurrency=%d, min_gap=%.1fs (~%d req/min)",
            app.config.get("LLM_CONCURRENCY", 1),
            app.config.get("LLM_MIN_GAP_SECONDS", 4.0),
            int(60 / max(app.config.get("LLM_MIN_GAP_SECONDS", 4.0), 0.1)),
        )

        # Import ML model tables so they are included in create_all()
        from app.models import churn_ml_models as _churn_models  # noqa: F401
        from app.models import congestion_models as _cong_models  # noqa: F401
        from app.models import model_health as _model_health  # noqa: F401
        from app.models import retention_campaign as _retention  # noqa: F401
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

        # Warm the churn ML model cache â silent fail if no model trained yet
        try:
            from app.services.churn_scoring_service import load_model_on_startup
            load_model_on_startup()
        except Exception:
            app.logger.info("Churn model warm-up skipped (no model trained yet)")

        # Warm the congestion forecasting model cache
        try:
            from app.services.congestion_service import load_models_on_startup
            load_models_on_startup()
        except Exception:
            app.logger.info("Congestion model warm-up skipped (no model trained yet)")

        # Populate the unified model_health table from existing churn metrics
        try:
            from app.services.model_health_service import get_model_health_service
            mh_result = get_model_health_service().auto_populate()
            app.logger.info("Model health auto-populate: %s", mh_result)
        except Exception:
            app.logger.info("Model health auto-populate skipped at startup")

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
        # model_metrics CV + threshold + report columns
        ("model_metrics", "cv_roc_auc_mean",       "FLOAT"),
        ("model_metrics", "cv_roc_auc_std",        "FLOAT"),
        ("model_metrics", "cv_f1_mean",            "FLOAT"),
        ("model_metrics", "cv_f1_std",             "FLOAT"),
        ("model_metrics", "optimal_threshold",     "FLOAT DEFAULT 0.5"),
        ("model_metrics", "feature_importances",   "TEXT"),
        ("model_metrics", "confusion_matrix",      "TEXT"),
        ("model_metrics", "classification_report", "TEXT"),
        ("model_metrics", "algorithm",             "VARCHAR(30) DEFAULT 'xgboost'"),
        # congestion forecasting tables (additive migrations)
        ("tower_congestion_forecasts", "current_packet_loss_pct", "FLOAT"),
        ("tower_congestion_forecasts", "top_drivers",             "TEXT"),
        ("congestion_model_versions",  "congestion_auc",          "FLOAT"),
        # subscriber_churn_scores missing columns
        ("subscriber_churn_scores", "operator_id",       "VARCHAR(50) DEFAULT 'default'"),
        ("subscriber_churn_scores", "retention_action",  "VARCHAR(30)"),
        ("subscriber_churn_scores", "shap_top_drivers",  "TEXT"),
        ("subscriber_churn_scores", "feature_snapshot",  "TEXT"),
        ("subscriber_churn_scores", "model_version",     "VARCHAR(20)"),
        # LLM-first architecture audit columns
        ("agent_results", "engine",          "VARCHAR(30) DEFAULT 'rule_based'"),
        ("agent_results", "fallback_reason", "TEXT"),
        ("agent_results", "llm_latency_ms",  "INTEGER DEFAULT 0"),
        ("agent_results", "rule_latency_ms", "INTEGER DEFAULT 0"),
        # Multi-operator tenancy
        ("cdr_records",        "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("agent_results",      "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("alerts",             "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("network_metrics",    "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("subscriber_profiles","operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("tickets",            "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("actions",            "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("sim_cards",          "operator_id", "VARCHAR(50) DEFAULT 'default'"),
        ("field_dispatches",   "operator_id",       "VARCHAR(50) DEFAULT 'default'"),
        ("field_dispatches",   "technician_email",  "VARCHAR(120)"),
        ("field_dispatches",   "email_sent_at",     "DATETIME"),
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
