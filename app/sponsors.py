"""Destaques patrocinados.

Os patrocínios vivem num ficheiro JSON (config.SPONSORS_FILE), que se edita à mão e é relido
sozinho quando muda — não é preciso reiniciar. Cada entrada:

    {"id": "talho-ze", "nome": "Talho do Zé", "texto": "Carne fresca, -10% com o PromoBot",
     "link": "https://...", "imagem": "https://.../logo.png", "loja": "",
     "inicio": "2026-12-01", "fim": "2026-12-31", "ativo": true}

«loja» (opcional) mostra o destaque só no separador desse supermercado; vazio = em todo o lado.
Contamos só visualizações e cliques por dia, sem guardar nada sobre quem viu ou clicou.
"""
import json
import logging
import os
import random
import re
from datetime import date

from . import config, db

log = logging.getLogger("promobot.sponsors")
_cache: dict = {"mtime": None, "path": None, "items": []}
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,40}$")


def _valid(it: dict) -> dict | None:
    sid = str(it.get("id", "")).strip().lower()
    link = str(it.get("link", "")).strip()
    nome = str(it.get("nome", "")).strip()
    img = str(it.get("imagem", "") or "").strip()
    if not _ID.match(sid) or not nome or not link.startswith("https://"):
        log.warning("patrocínio ignorado (id, nome ou link https em falta): %r", it.get("id"))
        return None
    if img and not (img.startswith("https://") or img.startswith("/static/")):
        img = ""
    return {
        "id": sid, "nome": nome[:60], "texto": str(it.get("texto", "")).strip()[:140], "link": link,
        "imagem": img, "loja": str(it.get("loja", "") or "").strip(),
        "inicio": str(it.get("inicio", "") or ""), "fim": str(it.get("fim", "") or ""),
        "ativo": bool(it.get("ativo", True)),
    }


def load() -> list[dict]:
    path = config.SPONSORS_FILE
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        _cache.update(mtime=None, path=path, items=[])
        return []
    if _cache["mtime"] != mtime or _cache["path"] != path:
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            items = [v for v in (_valid(x) for x in (raw if isinstance(raw, list) else []) if isinstance(x, dict)) if v]
        except (OSError, ValueError):
            log.exception("não consegui ler %s", path)
            items = []
        _cache.update(mtime=mtime, path=path, items=items)
    return _cache["items"]


def active(loja: str = "", today: date | None = None) -> list[dict]:
    d = (today or date.today()).isoformat()
    out = []
    for s in load():
        if not s["ativo"] or (s["inicio"] and d < s["inicio"]) or (s["fim"] and d > s["fim"]):
            continue
        if s["loja"] and s["loja"] != loja:
            continue
        out.append(s)
    return out


def pick(loja: str = "", n: int | None = None) -> list[dict]:
    """Até n destaques para mostrar agora (ordem rodada, para todos terem a sua vez) e conta a visualização."""
    n = n or config.SPONSOR_SLOTS
    items = active(loja)
    if len(items) > n:
        items = random.sample(items, n)
    else:
        items = random.sample(items, len(items))
    if not config.STATIC_SITE:  # no site estático não há servidor para contar
        for s in items:
            _count(s["id"], "views")
    return items


def find(sid: str) -> dict | None:
    return next((s for s in load() if s["id"] == sid), None)


def _count(sid: str, col: str) -> None:
    try:
        with db.tx() as conn:
            conn.execute(
                f"INSERT INTO sponsor_stats(sponsor_id, day, {col}) VALUES (?, ?, 1) "
                f"ON CONFLICT(sponsor_id, day) DO UPDATE SET {col} = {col} + 1",
                (sid, date.today().isoformat()))
    except Exception:
        log.exception("contagem de patrocínio falhou")


def click(sid: str) -> None:
    _count(sid, "clicks")


def report() -> list[dict]:
    rows = db.get().execute(
        "SELECT sponsor_id, SUM(views) v, SUM(clicks) c, MIN(day) d0, MAX(day) d1 FROM sponsor_stats "
        "GROUP BY sponsor_id ORDER BY v DESC").fetchall()
    known = {s["id"]: s for s in load()}
    return [{"id": r["sponsor_id"], "nome": known.get(r["sponsor_id"], {}).get("nome", "(removido)"),
             "views": r["v"], "clicks": r["c"], "desde": r["d0"], "ate": r["d1"],
             "ctr": round(100 * r["c"] / r["v"], 1) if r["v"] else 0.0} for r in rows]


# ---------- pedidos para anunciar ----------
REQUEST_KEEP_DAYS = 365


def packages() -> list[dict]:
    from .stores import STORES
    out = [{"key": "inicio", "nome": "Destaque na página inicial", "preco": config.SPONSOR_PRICE_HOME}]
    out += [{"key": f"loja:{k}", "nome": f"Destaque no separador {m.LABEL}", "preco": config.SPONSOR_PRICE_STORE}
            for k, m in STORES.items()]
    return out


def add_request(negocio: str, contacto: str, localidade: str, pacote: str, mensagem: str) -> None:
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    valid = {p["key"] for p in packages()} | {"nao-sei"}
    with db.tx() as conn:
        conn.execute("DELETE FROM sponsor_requests WHERE ts < ?", ((now - timedelta(days=REQUEST_KEEP_DAYS)).isoformat(),))
        conn.execute(
            "INSERT INTO sponsor_requests(ts, negocio, contacto, localidade, pacote, mensagem) VALUES (?,?,?,?,?,?)",
            (now.isoformat(), negocio.strip()[:80], contacto.strip()[:120], localidade.strip()[:60],
             pacote if pacote in valid else "nao-sei", mensagem.strip()[:600]))


def requests_list(limit: int = 200) -> list[dict]:
    names = {p["key"]: p["nome"] for p in packages()}
    rows = db.get().execute("SELECT * FROM sponsor_requests ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [{**dict(r), "pacote_nome": names.get(r["pacote"], "Ainda não sabe")} for r in rows]
