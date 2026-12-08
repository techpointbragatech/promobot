"""Base de dados SQLite (um único ficheiro; chega bem para dezenas de milhares de produtos)."""
import os
import sqlite3
import threading
from contextlib import contextmanager

from . import config

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id            INTEGER PRIMARY KEY,
    store         TEXT NOT NULL,
    sku           TEXT,
    name          TEXT NOT NULL,
    brand         TEXT,
    category      TEXT,
    url           TEXT NOT NULL UNIQUE,
    image         TEXT,
    unit_price    TEXT,
    user_added    INTEGER NOT NULL DEFAULT 0,
    first_seen    TEXT NOT NULL,
    last_seen     TEXT NOT NULL,
    -- estado calculado
    price         REAL,
    old_price     REAL,
    discount_pct  REAL,
    median30      REAL,
    min30         REAL,
    is_deal       INTEGER NOT NULL DEFAULT 0,
    deal_reason   TEXT,
    suspicious    INTEGER NOT NULL DEFAULT 0,
    deal_since    TEXT,
    lowest_ever   INTEGER NOT NULL DEFAULT 0,
    old_label     TEXT,
    search_text   TEXT,
    promo_note    TEXT
);
CREATE INDEX IF NOT EXISTS idx_products_deal ON products(is_deal, discount_pct DESC);
CREATE INDEX IF NOT EXISTS idx_products_store ON products(store);
CREATE INDEX IF NOT EXISTS idx_products_name ON products(name);

CREATE TABLE IF NOT EXISTS prices (
    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    ts         TEXT NOT NULL,
    price      REAL NOT NULL,
    old_price  REAL
);
CREATE INDEX IF NOT EXISTS idx_prices_product ON prices(product_id, ts);

CREATE TABLE IF NOT EXISTS alerts_sent (
    product_id INTEGER NOT NULL,
    price      REAL NOT NULL,
    ts         TEXT NOT NULL,
    PRIMARY KEY (product_id, price)
);

-- alertas por produto no Telegram: o número da conversa vai cifrado (a base de dados é pública)
CREATE TABLE IF NOT EXISTS watch (
    chat_hash  TEXT NOT NULL,
    chat_enc   TEXT NOT NULL,
    product_id INTEGER NOT NULL,
    price      REAL,
    ts         TEXT NOT NULL,
    PRIMARY KEY (chat_hash, product_id)
);
CREATE INDEX IF NOT EXISTS idx_watch_product ON watch(product_id);

CREATE TABLE IF NOT EXISTS sources (
    url          TEXT PRIMARY KEY,
    store        TEXT NOT NULL,
    priority     INTEGER NOT NULL DEFAULT 5,
    last_crawled TEXT,
    last_count   INTEGER DEFAULT 0
);

-- patrocínios: só contagens agregadas por dia (sem dados de quem viu ou clicou)
CREATE TABLE IF NOT EXISTS sponsor_stats (
    sponsor_id TEXT NOT NULL,
    day        TEXT NOT NULL,
    views      INTEGER NOT NULL DEFAULT 0,
    clicks     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (sponsor_id, day)
);

-- pedidos de quem quer anunciar (formulário em /anunciar)
CREATE TABLE IF NOT EXISTS sponsor_requests (
    id         INTEGER PRIMARY KEY,
    ts         TEXT NOT NULL,
    negocio    TEXT NOT NULL,
    contacto   TEXT NOT NULL,
    localidade TEXT,
    pacote     TEXT,
    mensagem   TEXT
);

CREATE TABLE IF NOT EXISTS crawl_runs (
    id          INTEGER PRIMARY KEY,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    pages       INTEGER DEFAULT 0,
    products    INTEGER DEFAULT 0,
    errors      INTEGER DEFAULT 0,
    note        TEXT
);
"""


def connect(path: str | None = None) -> sqlite3.Connection:
    path = path or config.DATABASE_PATH
    if path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    _migrate(conn)
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Acrescenta colunas novas a bases de dados criadas por versões anteriores."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(products)")}
    for name, ddl in (("old_label", "TEXT"), ("search_text", "TEXT"), ("promo_note", "TEXT")):
        if name not in cols:
            conn.execute(f"ALTER TABLE products ADD COLUMN {name} {ddl}")
    conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")
    # Até 12/2026 os cêntimos do Continente perdiam-se («2,99» lido como 2): apaga esses preços do histórico,
    # para não aparecerem descontos falsos. Corre uma só vez.
    has_prices = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='prices'").fetchone()
    if has_prices and not conn.execute("SELECT 1 FROM meta WHERE key='fix_continente_cents'").fetchone():
        ids = "SELECT id FROM products WHERE store='continente'"
        conn.execute(f"DELETE FROM prices WHERE product_id IN ({ids}) AND price = CAST(price AS INTEGER)")
        conn.execute("""UPDATE products SET price=NULL, old_price=NULL, is_deal=0, discount_pct=NULL, median30=NULL,
                        min30=NULL, suspicious=0, lowest_ever=0, deal_since=NULL
                        WHERE store='continente' AND price = CAST(price AS INTEGER)""")
        conn.execute("INSERT INTO meta VALUES ('fix_continente_cents', datetime('now'))")
    # 12/2026: a Radio Popular (secção de tecnologia) saiu do site: apaga os produtos dela, uma só vez.
    if has_prices and not conn.execute("SELECT 1 FROM meta WHERE key='remove_radiopopular'").fetchone():
        ids = "SELECT id FROM products WHERE store='radiopopular'"
        for table in ("prices", "alerts_sent"):
            if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
                conn.execute(f"DELETE FROM {table} WHERE product_id IN ({ids})")
        conn.execute("DELETE FROM products WHERE store='radiopopular'")
        conn.execute("INSERT INTO meta VALUES ('remove_radiopopular', datetime('now'))")
    conn.commit()


_conn: sqlite3.Connection | None = None


def get() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            _conn = connect()
        return _conn


def set_connection(conn: sqlite3.Connection) -> None:
    """Usado nos testes."""
    global _conn
    _conn = conn


@contextmanager
def tx():
    conn = get()
    with _lock:
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
