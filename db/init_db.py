from pathlib import Path
import sqlite3
from werkzeug.security import generate_password_hash

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "db" / "remtech.db"
SCHEMA_PATH = BASE_DIR / "db" / "schema.sql"


def init_database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)

    conn.executemany(
        "INSERT OR IGNORE INTO roles (name, title) VALUES (?, ?)",
        [("client", "Клиент"), ("admin", "Администратор")],
    )

    admin_role_id = conn.execute("SELECT id FROM roles WHERE name = 'admin'").fetchone()[0]
    client_role_id = conn.execute("SELECT id FROM roles WHERE name = 'client'").fetchone()[0]

    users = [
        (admin_role_id, "Игорь Соколов", "+79001112233", generate_password_hash("AdminPass123!")),
        (client_role_id, "Мария Орлова", "+79004445566", generate_password_hash("ClientPass123!")),
        (client_role_id, "Алексей Волков", "+79007778899", generate_password_hash("ClientPass123!")),
    ]
    for role_id, name, phone, pw_hash in users:
        conn.execute(
            "INSERT OR IGNORE INTO users (role_id, full_name, phone, password_hash) VALUES (?, ?, ?, ?)",
            (role_id, name, phone, pw_hash),
        )

    categories = [
        ("Ноутбуки", "laptops", "Диагностика, замена матриц, цепей питания и чистка систем охлаждения"),
        ("Смартфоны", "phones", "Замена дисплеев, аккумуляторов, разъемов зарядки и восстановление после влаги"),
        ("Приставки и ПК", "consoles", "Обслуживание видеокарт, блоков питания и игровых консолей"),
    ]
    for name, slug, desc in categories:
        conn.execute(
            "INSERT OR IGNORE INTO categories (name, slug, description) VALUES (?, ?, ?)",
            (name, slug, desc),
        )

    cat_map = {row[1]: row[0] for row in conn.execute("SELECT id, slug FROM categories").fetchall()}

    models = [
        (cat_map["laptops"], "ASUS", "VivoBook 15", 2400, 6, "model-laptop.svg"),
        (cat_map["laptops"], "Lenovo", "ThinkPad T14", 2900, 12, "model-ultrabook.svg"),
        (cat_map["phones"], "Apple", "iPhone 14", 2200, 6, "model-phone.svg"),
        (cat_map["phones"], "Samsung", "Galaxy S23", 2100, 6, "model-android.svg"),
        (cat_map["consoles"], "Sony", "PlayStation 5", 3200, 6, "model-console.svg"),
        (cat_map["consoles"], "Custom", "Игровой системный блок", 2700, 12, "model-pc.svg"),
    ]
    for cat_id, brand, model_name, price, warranty, svg in models:
        conn.execute(
            """
            INSERT OR IGNORE INTO device_models
            (category_id, brand, model_name, base_price_rub, warranty_months, svg_name)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (cat_id, brand, model_name, price, warranty, svg),
        )

    admin_id = conn.execute("SELECT id FROM users WHERE phone = '+79001112233'").fetchone()[0]
    conn.execute(
        "INSERT OR IGNORE INTO technicians (user_id, specialization, experience_years, is_active) VALUES (?, ?, ?, 1)",
        (admin_id, "Плата питания и BGA", 7),
    )
    tech_id = conn.execute("SELECT id FROM technicians WHERE user_id = ?", (admin_id,)).fetchone()[0]

    slots = [
        (tech_id, "2026-12-24", "10:00", "11:00"),
        (tech_id, "2026-12-24", "12:00", "13:00"),
        (tech_id, "2026-12-24", "15:00", "16:00"),
        (tech_id, "2026-12-25", "11:00", "12:00"),
    ]
    for t_id, d, s, e in slots:
        conn.execute(
            "INSERT OR IGNORE INTO service_slots (technician_id, slot_date, start_time, end_time) VALUES (?, ?, ?, ?)",
            (t_id, d, s, e),
        )

    parts = [
        ("Аккумуляторная батарея", 3100, 12),
        ("Дисплейный модуль", 6400, 6),
        ("Термопаста и прокладки", 950, 20),
        ("Разъем USB-C", 1450, 4),
    ]
    for name, price, qty in parts:
        conn.execute(
            "INSERT OR IGNORE INTO spare_parts (name, price_rub, stock_qty) VALUES (?, ?, ?)",
            (name, price, qty),
        )

    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_database()
