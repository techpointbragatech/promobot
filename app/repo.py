"""Gravação de produtos e histórico de preços."""
import unicodedata
from datetime import datetime, timedelta, timezone

from . import db
from .deals import now_iso
from .parsers import ProductItem

# grava nova linha de histórico quando o preço muda, ou pelo menos 1x por dia
HISTORY_REFRESH = timedelta(hours=20)


def normalize(text: str) -> str:
    """'Café Délta' -> 'cafe delta' (para pesquisa sem acentos)."""
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def upsert(item: ProductItem, user_added: bool = False) -> int:
    ts = now_iso()
    old_label = item.extra.get("old_label") if item.old_price else None
    promo_note = item.extra.get("promo_note")
    search = normalize(" ".join(filter(None, [item.name, item.brand, item.category])))
    with db.tx() as c:
        row = c.execute("SELECT id FROM products WHERE url=?", (item.url,)).fetchone()
        if row:
            pid = row["id"]
            c.execute(
                """UPDATE products SET name=?, brand=COALESCE(?, brand), category=COALESCE(?, category),
                   image=COALESCE(?, image), unit_price=COALESCE(?, unit_price), sku=COALESCE(?, sku),
                   price=?, old_price=?, old_label=?, search_text=?, promo_note=?, last_seen=?, user_added=MAX(user_added, ?)
                   WHERE id=?""",
                (item.name, item.brand, item.category, item.image, item.unit_price, item.sku,
                 item.price, item.old_price, old_label, search, promo_note, ts, int(user_added), pid),
            )
        else:
            cur = c.execute(
                """INSERT INTO products (store, sku, name, brand, category, url, image, unit_price, user_added,
                   first_seen, last_seen, price, old_price, old_label, search_text, promo_note)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (item.store, item.sku, item.name, item.brand, item.category, item.url, item.image,
                 item.unit_price, int(user_added), ts, ts, item.price, item.old_price, old_label, search, promo_note),
            )
            pid = cur.lastrowid
        last = c.execute("SELECT ts, price, old_price FROM prices WHERE product_id=? ORDER BY ts DESC LIMIT 1",
                         (pid,)).fetchone()
        changed = (not last or abs(last["price"] - item.price) > 0.001
                   or (last["old_price"] or 0) != (item.old_price or 0))
        stale = last and datetime.fromisoformat(last["ts"]) < datetime.now(timezone.utc) - HISTORY_REFRESH
        if changed or stale:
            c.execute("INSERT INTO prices (product_id, ts, price, old_price) VALUES (?,?,?,?)",
                      (pid, ts, item.price, item.old_price))
    return pid
