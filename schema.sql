PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS reward_redemptions;
DROP TABLE IF EXISTS reward_items;
DROP TABLE IF EXISTS points_ledger;
DROP TABLE IF EXISTS recycle_records;
DROP TABLE IF EXISTS care_profiles;
DROP TABLE IF EXISTS scan_events;
DROP TABLE IF EXISTS recycle_options;
DROP TABLE IF EXISTS carbon_stages;
DROP TABLE IF EXISTS supply_chain_nodes;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS users;

CREATE TABLE users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nickname TEXT NOT NULL,
    phone TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE products (
    id TEXT PRIMARY KEY,
    brand TEXT NOT NULL,
    name TEXT NOT NULL,
    sku TEXT NOT NULL,
    category TEXT NOT NULL,
    color TEXT NOT NULL,
    size TEXT NOT NULL,
    material TEXT NOT NULL,
    batch_no TEXT NOT NULL,
    qr_id TEXT NOT NULL UNIQUE,
    production_date TEXT NOT NULL,
    low_carbon_tags TEXT NOT NULL,
    story TEXT NOT NULL,
    image_main TEXT NOT NULL,
    image_hover TEXT NOT NULL
);

CREATE TABLE supply_chain_nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    step_order INTEGER NOT NULL,
    node_name TEXT NOT NULL,
    location TEXT NOT NULL,
    process TEXT NOT NULL,
    low_carbon_highlight TEXT NOT NULL,
    carbon_kg REAL NOT NULL,
    FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE carbon_stages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    stage_name TEXT NOT NULL,
    carbon_kg REAL NOT NULL,
    description TEXT NOT NULL,
    FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE recycle_options (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    method_code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    points INTEGER NOT NULL,
    active INTEGER DEFAULT 1
);

CREATE TABLE scan_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE care_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    wash_frequency TEXT NOT NULL,
    water_temp TEXT NOT NULL,
    drying_method TEXT NOT NULL,
    years_used REAL NOT NULL,
    estimated_use_carbon REAL NOT NULL,
    baseline_use_carbon REAL NOT NULL,
    estimated_saving REAL NOT NULL,
    advice TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE recycle_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id TEXT NOT NULL,
    user_id INTEGER NOT NULL,
    method_code TEXT NOT NULL,
    status TEXT NOT NULL,
    points_awarded INTEGER NOT NULL,
    certificate_no TEXT NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE CASCADE,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(method_code) REFERENCES recycle_options(method_code)
);

CREATE TABLE points_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    product_id TEXT,
    action TEXT NOT NULL,
    points INTEGER NOT NULL,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(product_id) REFERENCES products(id) ON DELETE SET NULL
);


CREATE TABLE reward_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_code TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    item_type TEXT NOT NULL,
    points_required INTEGER NOT NULL,
    stock INTEGER NOT NULL,
    active INTEGER DEFAULT 1,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE reward_redemptions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    reward_item_id INTEGER NOT NULL,
    points_spent INTEGER NOT NULL,
    status TEXT NOT NULL,
    redeem_code TEXT NOT NULL UNIQUE,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY(reward_item_id) REFERENCES reward_items(id) ON DELETE CASCADE
);
