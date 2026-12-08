"""Punto de entrada del prototipo MundoTex (escucha solo en 127.0.0.1)."""

from __future__ import annotations

from flask import Flask, g

from src.auth import get_current_user
from src.config import BASE_DIR, get_host, get_port, get_secret_key, is_debug
from src.db import get_connection
from src.routes.api import api_bp
from src.routes.web import web_bp
from src.seed import seed_db


def create_app(db_path=None) -> Flask:
    """Crea y configura la aplicación Flask."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "src" / "templates"),
        static_folder=str(BASE_DIR / "src" / "static"),
    )
    app.config["JSON_AS_ASCII"] = False
    app.config["DB_PATH"] = db_path
    app.config["SECRET_KEY"] = get_secret_key()
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    seed_db(db_path=db_path)

    @app.context_processor
    def inject_auth_user():
        user = get_current_user()
        alert_count = 0
        if user is not None and hasattr(g, "db"):
            row = g.db.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM productos
                WHERE activo = 1
                  AND (stock_actual_x100 * 100) <= (umbral_reposicion_pct * capacidad_max_x100)
                """
            ).fetchone()
            alert_count = int(row["cnt"]) if row else 0
        return {"current_user": user, "nav_alert_count": alert_count}

    @app.before_request
    def open_db():
        g.db = get_connection(app.config.get("DB_PATH"))

    @app.teardown_request
    def close_db(_exc=None):
        conn = g.pop("db", None)
        if conn is not None:
            conn.close()

    @app.get("/salud")
    def health():
        return {"ok": True, "servicio": "mundotex-prototype"}

    app.register_blueprint(web_bp)
    app.register_blueprint(api_bp)
    return app


if __name__ == "__main__":
    application = create_app()
    application.run(host=get_host(), port=get_port(), debug=is_debug())
