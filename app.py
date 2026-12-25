import os
from functools import wraps
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
import requests
from werkzeug.security import check_password_hash, generate_password_hash

from db import init_db, queries
from project_api import get_currency_rates

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-remtech-key")


def login_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)
    return wrapped


def admin_required(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Доступ разрешен только администратору")
            return redirect(url_for("index"))
        return view_func(*args, **kwargs)
    return wrapped


@app.route("/")
def index():
    models = queries.get_models()[:3]
    categories = queries.get_categories()
    return render_template("index.html", models=models, categories=categories)


@app.route("/catalog")
def catalog():
    category_slug = request.args.get("category", "").strip()
    search_query = request.args.get("q", "").strip()
    models = queries.get_models(category_slug, search_query)
    categories = queries.get_categories()
    return render_template(
        "catalog.html",
        models=models,
        categories=categories,
        active_category=category_slug,
        search_query=search_query,
    )


@app.route("/models/<int:model_id>", methods=["GET", "POST"])
def model_detail(model_id):
    model = queries.get_model_by_id(model_id)
    if not model:
        return redirect(url_for("catalog"))
    slots = queries.get_free_slots()
    if request.method == "POST":
        if not session.get("user_id"):
            flash("Войдите в аккаунт для оформления заявки")
            return redirect(url_for("login"))
        slot_id = int(request.form["slot_id"])
        symptoms = request.form["symptoms"].strip()
        try:
            order_id = queries.create_order(session["user_id"], model_id, slot_id, symptoms)
            flash(f"Заявка номер {order_id} принята")
            return redirect(url_for("cabinet"))
        except Exception as exc:
            flash(str(exc))
    return render_template("model_detail.html", model=model, slots=slots)


@app.route("/cabinet")
@login_required
def cabinet():
    orders = queries.get_client_orders(session["user_id"])
    return render_template("cabinet.html", orders=orders)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        phone = request.form["phone"].strip()
        password = request.form["password"]
        with queries.get_connection() as conn:
            row = conn.execute(
                """
                SELECT u.id, u.full_name, u.password_hash, r.name AS role_name
                FROM users u
                JOIN roles r ON r.id = u.role_id
                WHERE u.phone = ?
                """,
                (phone,),
            ).fetchone()
        if row and check_password_hash(row["password_hash"], password):
            session["user_id"] = row["id"]
            session["user_name"] = row["full_name"]
            session["role"] = row["role_name"]
            if row["role_name"] == "admin":
                return redirect(url_for("admin_dashboard"))
            return redirect(url_for("cabinet"))
        flash("Неверный телефон или пароль")
    return render_template("auth.html", mode="login")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        full_name = request.form["full_name"].strip()
        phone = request.form["phone"].strip()
        password = request.form["password"]
        with queries.get_connection() as conn:
            client_role_id = conn.execute(
                "SELECT id FROM roles WHERE name = 'client'"
            ).fetchone()["id"]
            try:
                cur = conn.execute(
                    "INSERT INTO users (role_id, full_name, phone, password_hash) VALUES (?, ?, ?, ?)",
                    (client_role_id, full_name, phone, generate_password_hash(password)),
                )
                session["user_id"] = cur.lastrowid
                session["user_name"] = full_name
                session["role"] = "client"
                return redirect(url_for("cabinet"))
            except Exception:
                flash("Пользователь с таким телефоном уже зарегистрирован")
    return render_template("auth.html", mode="register")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.route("/admin")
@login_required
@admin_required
def admin_dashboard():
    summary = queries.get_dashboard_summary()
    orders = queries.get_all_orders()
    parts = queries.get_parts_stock()
    return render_template("admin/dashboard.html", summary=summary, orders=orders, parts=parts)


@app.route("/admin/orders/<int:order_id>/status", methods=["POST"])
@login_required
@admin_required
def admin_order_status(order_id):
    status = request.form["status"]
    queries.update_order_status(order_id, status)
    flash("Статус заявки обновлен")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/database")
@login_required
@admin_required
def admin_database():
    inspector = queries.get_sqlite_inspector()
    return render_template("admin/database.html", inspector=inspector)


@app.route("/api/rates")
def api_rates():
    amount = request.args.get("amount", 1000.0, type=float)
    try:
        data = get_currency_rates(amount)
        return jsonify({"ok": True, "data": data})
    except requests.RequestException as exc:
        return jsonify({"ok": False, "error": str(exc)}), 503


@app.route("/api/models")
def api_models():
    category_slug = request.args.get("category", "").strip()
    search_query = request.args.get("q", "").strip()
    rows = queries.get_models(category_slug, search_query)
    return jsonify([dict(r) for r in rows])


@app.route("/api/models/<int:model_id>")
def api_model_detail(model_id):
    row = queries.get_model_by_id(model_id)
    if not row:
        return jsonify({"error": "Не найдено"}), 404
    return jsonify(dict(row))


if __name__ == "__main__":
    init_db.init_database()
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
