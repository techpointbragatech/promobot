"""Lógica de deteção de promoções.

Um produto é marcado como promoção quando:
  * a loja mostra um preço antigo riscado com desconto >= MIN_DISCOUNT_PCT, ou
  * o preço atual está HISTORY_DROP_PCT abaixo da mediana dos últimos 30 dias (histórico nosso).

Também marcamos "promoções suspeitas": a loja diz "antes X€", mas nos últimos 30 dias
nunca vimos o produto a X€.
"""
import re
import statistics
from datetime import datetime, timedelta, timezone

from . import config, db


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def evaluate(price: float, old_price: float | None, history: list[tuple[str, float]], now: datetime | None = None,
             old_label: str | None = None) -> dict:
    """history: [(ts_iso, price)] dos últimos 30+ dias, incluindo a observação atual."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=30)
    recent = [(t, p) for t, p in history if _parse(t) >= cutoff] or [(now.isoformat(), price)]
    prices30 = [p for _, p in recent]
    median30 = statistics.median(prices30)
    min30 = min(prices30)
    span_days = (now - min(_parse(t) for t, _ in history)).days if history else 0
    all_prices = [p for _, p in history] or [price]

    store_disc = round((old_price - price) / old_price * 100, 1) if old_price and old_price > price else 0.0
    hist_drop = 0.0
    if len(prices30) >= 3 and span_days >= 3 and median30 > price:
        hist_drop = round((median30 - price) / median30 * 100, 1)

    reasons = []
    if store_disc >= config.MIN_DISCOUNT_PCT:
        reasons.append(f"-{store_disc:.0f}% " + ("vs PVP recomendado" if old_label == "PVPR" else "anunciado pela loja"))
    if hist_drop >= config.HISTORY_DROP_PCT:
        reasons.append(f"-{hist_drop:.0f}% vs média de 30 dias")

    suspicious = False
    if old_price and span_days >= 7 and old_label != "PVPR":
        # a loja diz "antes X€", mas nos últimos 30 dias nunca o vimos perto desse preço
        if max(prices30) < old_price * 0.97:
            suspicious = True

    lowest_ever = span_days >= 7 and price <= min(all_prices) + 0.001
    if lowest_ever and reasons:
        reasons.append("preço mais baixo de sempre")

    return {
        "discount_pct": max(store_disc, hist_drop),
        "median30": round(median30, 2),
        "min30": round(min30, 2),
        "is_deal": 1 if reasons else 0,
        "deal_reason": " · ".join(reasons) or None,
        "suspicious": 1 if suspicious else 0,
        "lowest_ever": 1 if lowest_ever else 0,
    }


def recompute(product_ids: list[int] | None = None) -> int:
    conn = db.get()
    if product_ids is None:
        product_ids = [r[0] for r in conn.execute("SELECT id FROM products")]
    since = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    n = 0
    with db.tx() as c:
        for pid in product_ids:
            row = c.execute("SELECT price, old_price, is_deal, deal_since, old_label FROM products WHERE id=?",
                            (pid,)).fetchone()
            if not row or row["price"] is None:
                continue
            hist = [(r["ts"], r["price"]) for r in
                    c.execute("SELECT ts, price FROM prices WHERE product_id=? AND ts>=? ORDER BY ts", (pid, since))]
            ev = evaluate(row["price"], row["old_price"], hist, old_label=row["old_label"])
            deal_since = row["deal_since"] if (row["is_deal"] and ev["is_deal"]) else (now_iso() if ev["is_deal"] else None)
            c.execute(
                """UPDATE products SET discount_pct=?, median30=?, min30=?, is_deal=?, deal_reason=?,
                   suspicious=?, lowest_ever=?, deal_since=? WHERE id=?""",
                (ev["discount_pct"], ev["median30"], ev["min30"], ev["is_deal"], ev["deal_reason"],
                 ev["suspicious"], ev["lowest_ever"], deal_since, pid),
            )
            n += 1
        # produtos que deixaram de aparecer há mais de 3 dias deixam de contar como promoção
        stale = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
        c.execute("UPDATE products SET is_deal=0, deal_since=NULL WHERE last_seen < ? AND is_deal=1", (stale,))
    return n


# ---------------- datas das promoções («Promoção até 07/12», «Disponível na loja 30.11. - 06.12.») ----------------

_END = re.compile(r"(?:até|-|\ba)\s*(\d{1,2})[./](\d{1,2})\.?\s*$")


def today_pt():
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Europe/Lisbon")).date()


def promo_end(note: str | None, today=None):
    """Último dia da promoção, se a loja o indicar no texto da promoção."""
    if not note:
        return None
    m = _END.search(note.strip())
    if not m:
        return None
    today = today or today_pt()
    d, mth = int(m.group(1)), int(m.group(2))
    year = today.year
    if mth < today.month - 6:  # «até 04/01» visto em dezembro: é do ano seguinte
        year += 1
    elif mth > today.month + 6:
        year -= 1
    try:
        return today.replace(year=year, month=mth, day=d)
    except ValueError:
        return None


def ends_label(note: str | None) -> str:
    """'Acaba hoje' / 'Acaba amanhã' / '' (para mostrar nos cartões)."""
    end = promo_end(note)
    if not end:
        return ""
    left = (end - today_pt()).days
    return {0: "Acaba hoje", 1: "Acaba amanhã"}.get(left, "")
