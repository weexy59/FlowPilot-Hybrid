import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import event
from werkzeug.exceptions import HTTPException

from .extensions import db, jwt

ROOT = Path(__file__).resolve().parents[1]


def create_app(config=None):
    load_dotenv(ROOT / ".env")
    app = Flask(__name__, instance_path=str(ROOT / "instance"))
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///flowpilot.sqlite").replace("postgres://", "postgresql+psycopg://", 1).replace("postgresql://", "postgresql+psycopg://", 1),
        JWT_SECRET_KEY=os.getenv("JWT_SECRET_KEY"),
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(hours=8),
        MAX_CONTENT_LENGTH=4 * 1024 * 1024,
        AI_MODE=os.getenv("AI_MODE", "hybrid").strip().lower().replace("-", "_"),
        ML_CONFIDENCE_THRESHOLD=float(os.getenv("ML_CONFIDENCE_THRESHOLD", "0.70")),
        GROQ_API_KEY=os.getenv("GROQ_API_KEY"),
        GROQ_MODEL=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
    )
    app.config.update(config or {})
    # Keep existing deployments bootable while switching provider configuration.
    app.config["AI_MODE"] = {
        "gemini_disabled": "groq_disabled", "gemini_fallback": "groq_fallback",
    }.get(app.config["AI_MODE"], app.config["AI_MODE"])
    if app.config["AI_MODE"] not in {"local_only", "hybrid", "groq_disabled", "groq_fallback"}:
        raise RuntimeError("AI_MODE must be local_only, hybrid, groq_disabled or groq_fallback.")
    if not 0 < app.config["ML_CONFIDENCE_THRESHOLD"] <= 1:
        raise RuntimeError("ML_CONFIDENCE_THRESHOLD must be between 0 and 1.")
    if not app.config["JWT_SECRET_KEY"] or len(app.config["JWT_SECRET_KEY"]) < 32:
        raise RuntimeError("Set JWT_SECRET_KEY to at least 32 characters.")
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    jwt.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")}})
    with app.app_context():
        if db.engine.dialect.name == "sqlite":
            @event.listens_for(db.engine, "connect")
            def configure_sqlite(connection, _):
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("PRAGMA busy_timeout=5000")

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    @app.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(error=error.description), error.code

    @app.errorhandler(500)
    def internal_error(_):
        db.session.rollback()
        return jsonify(error="The server could not complete the request."), 500

    @jwt.unauthorized_loader
    @jwt.invalid_token_loader
    def bad_token(_):
        return jsonify(error="Sign in to continue."), 401

    @jwt.expired_token_loader
    def expired_token(_, __):
        return jsonify(error="Your session expired. Sign in again."), 401

    from .routes import auth, workflows, operations, intelligence, ml
    for module in (auth, workflows, operations, intelligence, ml):
        app.register_blueprint(module.api)
    from .manage import register_commands
    register_commands(app)
    return app
