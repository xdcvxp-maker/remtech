PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role_id INTEGER NOT NULL REFERENCES roles(id),
    full_name TEXT NOT NULL,
    phone TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    slug TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS device_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    brand TEXT NOT NULL,
    model_name TEXT NOT NULL,
    base_price_rub REAL NOT NULL CHECK (base_price_rub >= 0),
    warranty_months INTEGER NOT NULL DEFAULT 6 CHECK (warranty_months >= 0),
    svg_name TEXT NOT NULL,
    UNIQUE (brand, model_name)
);

CREATE TABLE IF NOT EXISTS technicians (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
    specialization TEXT NOT NULL,
    experience_years INTEGER NOT NULL DEFAULT 1 CHECK (experience_years >= 0),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS service_slots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    technician_id INTEGER NOT NULL REFERENCES technicians(id),
    slot_date TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    is_booked INTEGER NOT NULL DEFAULT 0 CHECK (is_booked IN (0, 1)),
    UNIQUE (technician_id, slot_date, start_time)
);

CREATE TABLE IF NOT EXISTS repair_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES users(id),
    model_id INTEGER NOT NULL REFERENCES device_models(id),
    slot_id INTEGER NOT NULL UNIQUE REFERENCES service_slots(id),
    symptoms TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'diagnostics', 'in_repair', 'done', 'cancelled')),
    labor_price_rub REAL NOT NULL DEFAULT 0 CHECK (labor_price_rub >= 0),
    parts_total_rub REAL NOT NULL DEFAULT 0 CHECK (parts_total_rub >= 0),
    total_price_rub REAL NOT NULL DEFAULT 0 CHECK (total_price_rub >= 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS spare_parts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    price_rub REAL NOT NULL CHECK (price_rub >= 0),
    stock_qty INTEGER NOT NULL DEFAULT 0 CHECK (stock_qty >= 0)
);

CREATE TABLE IF NOT EXISTS order_parts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES repair_orders(id) ON DELETE CASCADE,
    part_id INTEGER NOT NULL REFERENCES spare_parts(id),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price_rub REAL NOT NULL CHECK (unit_price_rub >= 0),
    UNIQUE (order_id, part_id)
);

CREATE TABLE IF NOT EXISTS warranties (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL UNIQUE REFERENCES repair_orders(id),
    certificate_number TEXT NOT NULL UNIQUE,
    valid_until TEXT NOT NULL,
    issued_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS order_status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES repair_orders(id) ON DELETE CASCADE,
    old_status TEXT,
    new_status TEXT NOT NULL,
    changed_by INTEGER REFERENCES users(id),
    changed_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TRIGGER IF NOT EXISTS trg_order_insert_slot_check
BEFORE INSERT ON repair_orders
BEGIN
    SELECT RAISE(ABORT, 'Слот уже занят или не найден')
    WHERE NOT EXISTS (
        SELECT 1 FROM service_slots WHERE id = NEW.slot_id AND is_booked = 0
    );
END;

CREATE TRIGGER IF NOT EXISTS trg_order_after_insert
AFTER INSERT ON repair_orders
BEGIN
    UPDATE service_slots SET is_booked = 1 WHERE id = NEW.slot_id;
    UPDATE repair_orders
    SET total_price_rub = NEW.labor_price_rub + NEW.parts_total_rub
    WHERE id = NEW.id;
    INSERT INTO order_status_history (order_id, old_status, new_status, changed_by)
    VALUES (NEW.id, NULL, NEW.status, NEW.client_id);
END;

CREATE TRIGGER IF NOT EXISTS trg_order_parts_insert
BEFORE INSERT ON order_parts
BEGIN
    SELECT RAISE(ABORT, 'Недостаточно запчастей на складе')
    WHERE (SELECT stock_qty FROM spare_parts WHERE id = NEW.part_id) < NEW.quantity;
END;

CREATE TRIGGER IF NOT EXISTS trg_order_parts_after_insert
AFTER INSERT ON order_parts
BEGIN
    UPDATE spare_parts
    SET stock_qty = stock_qty - NEW.quantity
    WHERE id = NEW.part_id;
    UPDATE repair_orders
    SET parts_total_rub = (
        SELECT COALESCE(SUM(quantity * unit_price_rub), 0)
        FROM order_parts
        WHERE order_id = NEW.order_id
    ),
    total_price_rub = labor_price_rub + (
        SELECT COALESCE(SUM(quantity * unit_price_rub), 0)
        FROM order_parts
        WHERE order_id = NEW.order_id
    )
    WHERE id = NEW.order_id;
END;

CREATE TRIGGER IF NOT EXISTS trg_order_status_history
AFTER UPDATE OF status ON repair_orders
WHEN OLD.status != NEW.status
BEGIN
    INSERT INTO order_status_history (order_id, old_status, new_status)
    VALUES (NEW.id, OLD.status, NEW.status);
END;

CREATE VIEW IF NOT EXISTS v_dashboard_summary AS
SELECT
    COUNT(*) AS total_orders,
    SUM(CASE WHEN status = 'new' THEN 1 ELSE 0 END) AS new_orders,
    SUM(CASE WHEN status IN ('diagnostics', 'in_repair') THEN 1 ELSE 0 END) AS active_orders,
    SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) AS done_orders,
    COALESCE(SUM(CASE WHEN status != 'cancelled' THEN total_price_rub ELSE 0 END), 0) AS revenue_rub
FROM repair_orders;

CREATE VIEW IF NOT EXISTS v_orders_detailed AS
SELECT
    ro.id,
    ro.client_id,
    u.full_name AS client_name,
    dm.brand,
    dm.model_name,
    c.name AS category_name,
    ss.slot_date,
    ss.start_time,
    ro.symptoms,
    ro.status,
    ro.labor_price_rub,
    ro.parts_total_rub,
    ro.total_price_rub,
    ro.created_at
FROM repair_orders ro
JOIN users u ON u.id = ro.client_id
JOIN device_models dm ON dm.id = ro.model_id
JOIN categories c ON c.id = dm.category_id
JOIN service_slots ss ON ss.id = ro.slot_id;

CREATE VIEW IF NOT EXISTS v_parts_stock AS
SELECT
    id,
    name,
    price_rub,
    stock_qty,
    CASE
        WHEN stock_qty = 0 THEN 'Нет в наличии'
        WHEN stock_qty < 5 THEN 'Мало'
        ELSE 'В норме'
    END AS stock_state
FROM spare_parts;
