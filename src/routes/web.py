"""Rutas HTML principales con control de sesión y roles."""

from __future__ import annotations

from flask import Blueprint, g, redirect, render_template, request, session, url_for

from src.auth import authenticate_user, get_current_user, roles_required
from src.domain import CATEGORIAS_VALIDAS, UNIDADES_VALIDAS, today_santiago
from src.services.dashboard import get_dashboard_summary
from src.services.inventario import get_config, list_products
from src.services.reposicion import ESTADOS_ORDEN, get_suggested_products, list_orders
from src.services.ventas import get_daily_sales

web_bp = Blueprint("web", __name__)


@web_bp.get("/")
def home():
    user = get_current_user()
    if user is None:
        return redirect(url_for("web.login_page"))
    if user["rol"] == "bodega":
        return redirect(url_for("web.reposicion_page"))
    return redirect(url_for("web.inicio_page"))


@web_bp.route("/login", methods=["GET", "POST"])
def login_page():
    if get_current_user() is not None:
        return redirect(url_for("web.home"))

    error = None
    if request.method == "POST":
        username = request.form.get("username", "")
        password = request.form.get("password", "")
        user = authenticate_user(g.db, username, password)
        if user is None:
            error = "Usuario o contraseña incorrectos."
        else:
            session.clear()
            session["user_id"] = user["id"]
            session["user_username"] = user["username"]
            session["user_nombre"] = user["nombre"]
            session["user_rol"] = user["rol"]
            if user["rol"] == "bodega":
                return redirect(url_for("web.reposicion_page"))
            return redirect(url_for("web.inicio_page"))

    return render_template("login.html", error=error, active_nav="")


@web_bp.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("web.login_page"))


@web_bp.get("/inicio")
@roles_required("vendedor", "bodega", "admin")
def inicio_page():
    dashboard = get_dashboard_summary(g.db)
    return render_template(
        "inicio.html",
        active_nav="inicio",
        dashboard=dashboard,
    )


@web_bp.get("/inventario")
@roles_required("vendedor", "bodega", "admin")
def inventario_page():
    q = request.args.get("q", "").strip()
    data = list_products(g.db)
    return render_template(
        "inventario.html",
        active_nav="inventario",
        productos=data["productos"],
        resumen=data["resumen"],
        config=data["config"],
        categorias=CATEGORIAS_VALIDAS,
        unidades=UNIDADES_VALIDAS,
        initial_q=q,
    )


@web_bp.get("/vender")
@roles_required("vendedor", "admin")
def vender_page():
    inv = list_products(g.db)
    diario = get_daily_sales(g.db)
    return render_template(
        "vender.html",
        active_nav="vender",
        productos=inv["productos"],
        diario=diario,
    )


@web_bp.get("/reposicion")
@roles_required("vendedor", "bodega", "admin")
def reposicion_page():
    sug = get_suggested_products(g.db)
    ordenes = list_orders(g.db)
    cfg = get_config(g.db)
    return render_template(
        "reposicion.html",
        active_nav="reposicion",
        sugeridos=sug["sugeridos"],
        en_curso=sug["en_curso"],
        ordenes=ordenes,
        estados_orden=ESTADOS_ORDEN,
        plazo_dias=cfg["plazo_reposicion_dias"],
    )


@web_bp.get("/respaldo")
@roles_required("admin")
def respaldo_page():
    hoy = today_santiago()
    return render_template(
        "respaldo.html",
        active_nav="respaldo",
        fecha_hoy=hoy,
    )
