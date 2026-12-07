"""Publica as melhores promoções novas num canal público de Telegram (opcional)."""
import html
import logging

import httpx

from . import config, db
from .deals import now_iso
from .stores import label

log = logging.getLogger("promobot.notify")


def format_message(p) -> str:
    name = html.escape(p["name"])
    lines = [f"🔥 <b>{name}</b>", f"🏪 {label(p['store'])}"]
    price = f"{p['price']:.2f}€".replace(".", ",")
    if p["old_price"]:
        old = f"{p['old_price']:.2f}€".replace(".", ",")
        lines.append(f"💰 <b>{price}</b> <s>{old}</s> (-{p['discount_pct']:.0f}%)")
    else:
        lines.append(f"💰 <b>{price}</b> (-{p['discount_pct']:.0f}%)")
    if p["deal_reason"]:
        lines.append(f"📉 {html.escape(p['deal_reason'])}")
    if p["suspicious"]:
        lines.append("⚠️ O «preço antigo» não foi praticado nos últimos 30 dias")
    link = f"{config.PUBLIC_BASE_URL.rstrip('/')}/produto/{p['id']}" if config.PUBLIC_BASE_URL else p["url"]
    lines.append(f'<a href="{html.escape(link)}">Ver promoção</a>')
    return "\n".join(lines)


def send_new_deals() -> int:
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID):
        return 0
    rows = db.get().execute(
        """SELECT p.* FROM products p
           WHERE p.is_deal=1 AND p.suspicious=0 AND p.discount_pct >= ?
             AND NOT EXISTS (SELECT 1 FROM alerts_sent a WHERE a.product_id=p.id AND a.price=p.price)
           ORDER BY p.discount_pct DESC LIMIT ?""",
        (config.TELEGRAM_MIN_DISCOUNT_PCT, config.TELEGRAM_MAX_PER_CYCLE),
    ).fetchall()
    sent = 0
    api = f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}"
    with httpx.Client(timeout=20) as client:
        for p in rows:
            payload = {"chat_id": config.TELEGRAM_CHAT_ID, "parse_mode": "HTML"}
            try:
                if p["image"]:
                    r = client.post(f"{api}/sendPhoto", data={**payload, "photo": p["image"], "caption": format_message(p)})
                else:
                    r = client.post(f"{api}/sendMessage", data={**payload, "text": format_message(p)})
                r.raise_for_status()
            except httpx.HTTPError as e:
                log.warning("falha a enviar para o Telegram: %s", e)
                continue
            with db.tx() as c:
                c.execute("INSERT OR IGNORE INTO alerts_sent (product_id, price, ts) VALUES (?,?,?)",
                          (p["id"], p["price"], now_iso()))
            sent += 1
    log.info("Telegram: %d promoções enviadas", sent)
    return sent
