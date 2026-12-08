"""Autenticación por sesión y control de acceso basado en roles (RBAC)."""

from __future__ import annotations

import sqlite3
from functools import wraps
from typing import Any, Optional

from flask import jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash

ROLE_LABELS = {
    "vendedor": "Vendedor Viña",
    "bodega": "Bodega Santiago",
    "admin": "Administrador/Dueño",
}


def get_current_user() -> Optional[dict[str, Any]]:
    """Retorna el usuario autenticado en la sesión actual o None."""
    user_id = session.get("user_id")
    if user_id is None:
        return None
    rol = session.get("user_rol", "")
    return {
        "id": int(user_id),
        "username": session.get("user_username", ""),
        "nombre": session.get("user_nombre", ""),
        "rol": rol,
        "rol_label": ROLE_LABELS.get(rol, rol),
    }


def authenticate_user(
    conn: sqlite3.Connection,
    username: str,
    password: str,
) -> Optional[dict[str, Any]]:
    """Valida credenciales contra la tabla usuarios y retorna los datos del usuario."""
    clean_user = (username or "").strip().lower()
    if not clean_user or not password:
        return None
    row = conn.execute(
        "SELECT id, username, nombre, rol, password_hash, activo FROM usuarios WHERE username = ?",
        (clean_user,),
    ).fetchone()
    if row is None or int(row["activo"]) != 1:
        return None
    if not check_password_hash(str(row["password_hash"]), password):
        return None
    return {
        "id": int(row["id"]),
        "username": row["username"],
        "nombre": row["nombre"],
        "rol": row["rol"],
        "rol_label": ROLE_LABELS.get(row["rol"], row["rol"]),
    }


def login_required(view):
    """Exige sesión autenticada para rutas web y API."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        if get_current_user() is None:
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "error": "Debes iniciar sesión."}), 401
            return redirect(url_for("web.login_page"))
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles: str):
    """Exige sesión autenticada y pertenencia a uno de los roles permitidos."""

    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if user is None:
                if request.path.startswith("/api/"):
                    return jsonify({"ok": False, "error": "Debes iniciar sesión."}), 401
                return redirect(url_for("web.login_page"))
            if user["rol"] not in allowed_roles:
                if request.path.startswith("/api/"):
                    return (
                        jsonify(
                            {
                                "ok": False,
                                "error": "No tienes permisos para realizar esta acción.",
                            }
                        ),
                        403,
                    )
                return render_template("403.html", active_nav=""), 403
            return view(*args, **kwargs)

        return wrapped

    return decorator
