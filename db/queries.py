from pathlib import Path
import sqlite3

DB_PATH = Path(__file__).resolve().parent / "remtech.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_categories():
    with get_connection() as conn:
        return conn.execute("SELECT * FROM categories ORDER BY name").fetchall()


def get_models(category_slug="", search_query=""):
    sql = """
        SELECT dm.*, c.name AS category_name, c.slug AS category_slug
        FROM device_models dm
        JOIN categories c ON c.id = dm.category_id
        WHERE 1=1
    """
    params = []
    if category_slug:
        sql += " AND c.slug = ?"
        params.append(category_slug)
    if search_query:
        sql += " AND (dm.brand LIKE ? OR dm.model_name LIKE ?)"
        like = f"%{search_query}%"
        params.extend([like, like])
    sql += " ORDER BY dm.brand, dm.model_name"
    with get_connection() as conn:
        return conn.execute(sql, params).fetchall()


def get_model_by_id(model_id):
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT dm.*, c.name AS category_name
            FROM device_models dm
            JOIN categories c ON c.id = dm.category_id
            WHERE dm.id = ?
            """,
            (model_id,),
        ).fetchone()


def get_free_slots():
    with get_connection() as conn:
        return conn.execute(
            """
            SELECT ss.*, u.full_name AS technician_name
            FROM service_slots ss
            JOIN technicians t ON t.id = ss.technician_id
            JOIN users u ON u.id = t.user_id
            WHERE ss.is_booked = 0
            ORDER BY ss.slot_date, ss.start_time
            """
        ).fetchall()


def create_order(client_id, model_id, slot_id, symptoms):
    with get_connection() as conn:
        model = conn.execute("SELECT base_price_rub FROM device_models WHERE id = ?", (model_id,)).fetchone()
        if not model:
            raise ValueError("Модель не найдена")
        cur = conn.execute(
            """
            INSERT INTO repair_orders (client_id, model_id, slot_id, symptoms, labor_price_rub)
            VALUES (?, ?, ?, ?, ?)
            """,
            (client_id, model_id, slot_id, symptoms, model["base_price_rub"]),
        )
        return cur.lastrowid


def get_client_orders(client_id):
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM v_orders_detailed WHERE client_id = ? ORDER BY created_at DESC",
            (client_id,),
        ).fetchall()


def get_dashboard_summary():
    with get_connection() as conn:
        return conn.execute("SELECT * FROM v_dashboard_summary").fetchone()


def get_all_orders():
    with get_connection() as conn:
        return conn.execute("SELECT * FROM v_orders_detailed ORDER BY created_at DESC").fetchall()


def update_order_status(order_id, new_status):
    with get_connection() as conn:
        conn.execute("UPDATE repair_orders SET status = ? WHERE id = ?", (new_status, order_id))


def get_parts_stock():
    with get_connection() as conn:
        return conn.execute("SELECT * FROM v_parts_stock ORDER BY name").fetchall()


def get_sqlite_inspector():
    with get_connection() as conn:
        tables = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        ).fetchall()
        views = conn.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'view' ORDER BY name"
        ).fetchall()
        triggers = conn.execute(
            "SELECT name, tbl_name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name"
        ).fetchall()
        table_info = []
        for t in tables:
            fks = conn.execute(f"PRAGMA foreign_key_list({t['name']})").fetchall()
            count = conn.execute(f"SELECT COUNT(*) AS cnt FROM {t['name']}").fetchone()["cnt"]
            table_info.append({
                "name": t["name"],
                "rows": count,
                "fk_count": len(fks),
                "sql": t["sql"],
            })
        return {
            "tables": table_info,
            "views": [dict(v) for v in views],
            "triggers": [dict(tr) for tr in triggers],
        }
