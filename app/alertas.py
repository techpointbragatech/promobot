"""Alertas por produto no Telegram: «avisa-me quando este produto baixar de preço».

Como funciona (sem servidor ligado o tempo todo):
1. No site, o botão «Avisa-me» abre o bot no Telegram com /start p<ID do produto>.
2. Em cada volta, o robô lê as mensagens novas do bot (getUpdates), regista os pedidos e responde.
3. Depois da volta às lojas, quem segue um produto que baixou de preço recebe uma mensagem privada.

A base de dados é pública (ramo «dados» de um repositório público), por isso o número da conversa de
Telegram nunca fica em claro: guarda-se cifrado (Fernet) e, para procurar, só uma impressão digital (HMAC).
A chave está no segredo ALERTS_KEY do repositório.
"""
import base64
import hashlib
import hmac
import html
import json
import logging
import re

import httpx

from . import config, db
from .deals import now_iso
from .stores import label

log = logging.getLogger("promobot.alertas")

MAX_PER_CHAT = 30
_username: str | None = None


def _key() -> bytes:
    if config.ALERTS_KEY:
        return config.ALERTS_KEY.encode()
    # sem segredo próprio: deriva a chave do token do bot (que também é secreto)
    digest = hashlib.sha256(("promobot-alertas:" + config.TELEGRAM_BOT_TOKEN).encode()).digest()
    return base64.urlsafe_b64encode(digest)


def _fernet():
    from cryptography.fernet import Fernet
    return Fernet(_key())


def chat_hash(chat_id) -> str:
    return hmac.new(_key(), str(chat_id).encode(), hashlib.sha256).hexdigest()[:32]


def encrypt_chat(chat_id) -> str:
    return _fernet().encrypt(str(chat_id).encode()).decode()


def decrypt_chat(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()


def _api() -> str:
    return f"https://api.telegram.org/bot{config.TELEGRAM_BOT_TOKEN}"


def bot_username(client: httpx.Client | None = None) -> str:
    """Nome do bot (para os links t.me/<bot>?start=...). Pergunta ao Telegram uma vez por execução."""
    global _username
    if config.TELEGRAM_BOT_USERNAME:
        return config.TELEGRAM_BOT_USERNAME.lstrip("@")
    if _username is not None:
        return _username
    _username = ""
    if not config.TELEGRAM_BOT_TOKEN:
        return _username
    try:
        c = client or httpx.Client(timeout=15)
        r = c.get(f"{_api()}/getMe")
        r.raise_for_status()
        _username = r.json()["result"].get("username", "") or ""
    except (httpx.HTTPError, KeyError, ValueError) as e:
        log.warning("não consegui saber o nome do bot: %s", e)
    return _username


def _euro(v) -> str:
    return f"{v:.2f} €".replace(".", ",")


def _link(pid: int) -> str:
    return f"{config.PUBLIC_BASE_URL.rstrip('/')}/produto/{pid}"


def _send(client: httpx.Client, chat_id, text: str) -> httpx.Response:
    return client.post(f"{_api()}/sendMessage", data={
        "chat_id": chat_id, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true"})


def handle(chat_id, text: str) -> str:
    """Trata uma mensagem privada enviada ao bot e devolve a resposta."""
    conn = db.get()
    h = chat_hash(chat_id)
    text = (text or "").strip()
    m = re.fullmatch(r"/start(?:@\w+)?\s+p(\d+)", text)
    if m:
        p = conn.execute("SELECT id, name, store, price FROM products WHERE id=?", (int(m.group(1)),)).fetchone()
        if not p:
            return "Não encontrei esse produto. Abre-o outra vez no site e carrega em «Avisa-me»."
        n = conn.execute("SELECT COUNT(*) FROM watch WHERE chat_hash=?", (h,)).fetchone()[0]
        exists = conn.execute("SELECT 1 FROM watch WHERE chat_hash=? AND product_id=?", (h, p["id"])).fetchone()
        if not exists and n >= MAX_PER_CHAT:
            return f"Já segues {MAX_PER_CHAT} produtos, o máximo. Escreve /lista para veres ou /parar para recomeçar."
        with db.tx() as c:
            c.execute("INSERT OR REPLACE INTO watch (chat_hash, chat_enc, product_id, price, ts) VALUES (?,?,?,?,?)",
                      (h, encrypt_chat(chat_id), p["id"], p["price"], now_iso()))
        price = f" de {_euro(p['price'])}" if p["price"] else ""
        return (f"✅ Combinado! Aviso-te quando <b>{html.escape(p['name'])}</b> ({label(p['store'])}) baixar{price}.\n\n"
                "Escreve /lista para veres o que segues e /parar para cancelar tudo.")
    if re.fullmatch(r"/lista(?:@\w+)?", text):
        rows = conn.execute("""SELECT p.id, p.name, p.store, p.price FROM watch w JOIN products p ON p.id=w.product_id
                               WHERE w.chat_hash=? ORDER BY w.ts""", (h,)).fetchall()
        if not rows:
            return "Ainda não segues nenhum produto. Abre um produto no site e carrega em «Avisa-me quando baixar»."
        lines = [f'• <a href="{_link(r["id"])}">{html.escape(r["name"])}</a> ({label(r["store"])})'
                 + (f" {_euro(r['price'])}" if r["price"] else "") for r in rows]
        return "🔔 Produtos que segues:\n" + "\n".join(lines) + "\n\nEscreve /parar para cancelar tudo."
    if re.fullmatch(r"/(parar|stop)(?:@\w+)?", text):
        with db.tx() as c:
            n = c.execute("DELETE FROM watch WHERE chat_hash=?", (h,)).rowcount
        return f"🛑 Cancelei {n} aviso{'s' if n != 1 else ''}. Já não te envio mensagens." if n else \
            "Não tinhas avisos ativos."
    return (f"Olá! Sou o robô do {config.SITE_NAME}. Abre um produto em "
            f'<a href="{config.PUBLIC_BASE_URL}">{config.PUBLIC_BASE_URL.split("//")[-1]}</a> '
            "e carrega em «🔔 Avisa-me quando baixar». Eu aviso-te aqui quando o preço descer.\n\n"
            "/lista mostra o que segues · /parar cancela tudo.")


def process_updates(client: httpx.Client) -> int:
    """Lê as mensagens novas enviadas ao bot e responde. Devolve quantas tratou."""
    conn = db.get()
    row = conn.execute("SELECT value FROM meta WHERE key='tg_offset'").fetchone()
    params = {"timeout": 0, "allowed_updates": json.dumps(["message"])}
    if row:
        params["offset"] = int(row["value"]) + 1
    r = client.get(f"{_api()}/getUpdates", params=params)
    r.raise_for_status()
    updates = r.json().get("result", [])
    done = 0
    last = None
    for u in updates:
        last = u["update_id"]
        msg = u.get("message") or {}
        chat = msg.get("chat") or {}
        if chat.get("type") != "private" or "text" not in msg:
            continue
        try:
            _send(client, chat["id"], handle(chat["id"], msg["text"]))
            done += 1
        except httpx.HTTPError as e:
            log.warning("falha a responder no Telegram: %s", e)
    if last is not None:
        with db.tx() as c:
            c.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('tg_offset', ?)", (str(last),))
        # confirma ao Telegram que já lemos estas mensagens
        try:
            client.get(f"{_api()}/getUpdates", params={"offset": last + 1, "timeout": 0, "limit": 1})
        except httpx.HTTPError:
            pass
    return done


def check_drops(client: httpx.Client) -> int:
    """Avisa quem segue um produto que baixou de preço desde o último aviso."""
    conn = db.get()
    rows = conn.execute("""SELECT w.chat_hash, w.chat_enc, w.price AS was, p.id, p.name, p.store, p.price, p.old_price,
                                  p.is_deal, p.suspicious, p.lowest_ever
                           FROM watch w JOIN products p ON p.id=w.product_id
                           WHERE p.price IS NOT NULL AND (w.price IS NULL OR p.price < w.price - 0.005)""").fetchall()
    sent = 0
    gone: set[str] = set()
    for r in rows:
        if r["chat_hash"] in gone:
            continue
        lines = [f"📉 <b>Baixou de preço!</b>", f"<b>{html.escape(r['name'])}</b> · {label(r['store'])}"]
        lines.append(f"Agora: <b>{_euro(r['price'])}</b>" + (f" (era {_euro(r['was'])})" if r["was"] else ""))
        if r["lowest_ever"]:
            lines.append("⭐ O preço mais baixo que o robô já viu.")
        if r["suspicious"]:
            lines.append("⚠️ Atenção: o «preço antigo» anunciado pela loja não foi praticado nos últimos 30 dias.")
        lines.append(f'<a href="{_link(r["id"])}">Ver no {config.SITE_NAME}</a> · /parar para cancelar')
        try:
            resp = _send(client, decrypt_chat(r["chat_enc"]), "\n".join(lines))
        except Exception as e:  # rede ou chave errada: tenta na próxima volta
            log.warning("falha a enviar aviso: %s", e)
            continue
        if resp.status_code in (400, 403):  # bloqueou o bot ou apagou a conversa: deixa de seguir
            gone.add(r["chat_hash"])
            with db.tx() as c:
                c.execute("DELETE FROM watch WHERE chat_hash=?", (r["chat_hash"],))
            continue
        if resp.is_success:
            with db.tx() as c:
                c.execute("UPDATE watch SET price=? WHERE chat_hash=? AND product_id=?",
                          (r["price"], r["chat_hash"], r["id"]))
            sent += 1
    return sent


def run() -> None:
    if not config.TELEGRAM_BOT_TOKEN:
        return
    with httpx.Client(timeout=20) as client:
        n = process_updates(client)
        s = check_drops(client)
    log.info("alertas: %d mensagens tratadas, %d avisos de descida enviados", n, s)


if __name__ == "__main__":  # python -m app.alertas: só responde às mensagens, sem ir às lojas
    logging.basicConfig(level=logging.INFO)
    if config.TELEGRAM_BOT_TOKEN:
        with httpx.Client(timeout=20) as cl:
            log.info("mensagens tratadas: %d", process_updates(cl))
