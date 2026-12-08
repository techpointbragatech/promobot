"""O robô: percorre as lojas, grava preços e deteta promoções."""
import ipaddress
import logging
import socket
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import httpx

from . import alertas, cabaz, config, db, deals, notify, repo
from .fetcher import BlockedByRobots, Fetcher
from .parsers import generic
from .stores import STORES

log = logging.getLogger("promobot.crawler")
_running = threading.Lock()
status = {"running": False, "last_finished": None, "current": None, "stores": {}}
MAX_CONSECUTIVE_FAILURES = 3


def _priority(module, url: str) -> int:
    path = urlsplit(url).path
    for i, prefix in enumerate(getattr(module, "PRIORITY_PREFIXES", [])):
        if path.startswith(prefix):
            return i
    return 10


def _add_sources(conn, module, urls: list[str]) -> None:
    conn.executemany(
        "INSERT OR IGNORE INTO sources (url, store, priority) VALUES (?,?,?)",
        [(u, module.STORE, _priority(module, u)) for u in urls],
    )


def crawl_store(module, fetcher: Fetcher, stats: dict, touched: set[int]) -> None:
    with db.tx() as c:
        _add_sources(c, module, module.SEEDS)
    budget = min(config.MAX_LISTING_PAGES_PER_STORE, getattr(module, "MAX_PAGES", 10**6))
    pages = 0
    failures = 0
    store_count = 0
    done: set[str] = set()
    status["stores"][module.STORE] = "a percorrer"
    while pages < budget and failures < MAX_CONSECUTIVE_FAILURES:
        conn = db.get()
        exclude = tuple(done) or ("",)
        row = conn.execute(
            f"""SELECT url FROM sources WHERE store=? AND url NOT IN ({",".join("?" * len(exclude))})
                ORDER BY COALESCE(last_crawled, '') ASC, priority ASC LIMIT 1""",
            (module.STORE, *exclude),
        ).fetchone()
        if not row:
            break
        source = row["url"]
        done.add(source)
        seen_urls: set[str] = set()
        count = 0
        for page_url in module.listing_urls(source):
            if pages >= budget:
                break
            status["current"] = page_url
            try:
                html = fetcher.get(page_url)
            except BlockedByRobots:
                log.info("robots.txt não permite %s; a ignorar", page_url)
                break
            pages += 1
            stats["pages"] += 1
            if not html and fetcher.last_status in (404, 410):
                # página de campanha que já acabou: esquecemos esta fonte
                with db.tx() as c:
                    c.execute("DELETE FROM sources WHERE url=? AND url NOT IN (%s)" % ",".join("?" * len(module.SEEDS)),
                              (source, *module.SEEDS))
                break
            if not html:
                stats["errors"] += 1
                failures += 1
                break
            failures = 0
            if getattr(module, "DISCOVER", True) and page_url == source:
                found = [u for u in module.discover_categories(html, page_url) if fetcher.allowed(u)]
                with db.tx() as c:
                    _add_sources(c, module, found)
            try:
                items = module.parse_listing(html, page_url)
            except Exception:  # um HTML estranho não deve parar o robô
                log.exception("erro a ler %s", page_url)
                stats["errors"] += 1
                break
            new = [i for i in items if i.url not in seen_urls]
            if not new:
                break  # fim da paginação
            for item in new:
                seen_urls.add(item.url)
                touched.add(repo.upsert(item))
            count += len(new)
            store_count += len(new)
            stats["products"] += len(new)
        with db.tx() as c:
            c.execute("UPDATE sources SET last_crawled=?, last_count=? WHERE url=?", (deals.now_iso(), count, source))
        log.info("[%s] %s: %d produtos", module.STORE, source, count)
    if failures >= MAX_CONSECUTIVE_FAILURES:
        code = fetcher.last_status
        msg = "bloqueado pela loja (HTTP 403)" if code == 403 else f"indisponível (HTTP {code})"
        log.warning("[%s] %s; a parar esta loja até à próxima volta", module.STORE, msg)
        status["stores"][module.STORE] = msg
    else:
        status["stores"][module.STORE] = f"ok · {store_count} produtos lidos"


def refresh_user_products(touched: set[int], stats: dict) -> None:
    """Produtos adicionados por utilizadores, de lojas que não percorremos automaticamente."""
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=config.CRAWL_INTERVAL_MINUTES * 0.8)).isoformat()
    rows = db.get().execute(
        "SELECT id, url FROM products WHERE user_added=1 AND last_seen < ? ORDER BY last_seen LIMIT 500", (cutoff,)
    ).fetchall()
    if not rows:
        return
    fetcher = SafeFetcher()
    try:
        for r in rows:
            try:
                item = fetch_product(r["url"], fetcher)
            except Exception as e:  # noqa: BLE001
                log.info("não consegui ler %s: %s", r["url"], e)
                stats["errors"] += 1
                continue
            if item:
                touched.add(repo.upsert(item, user_added=True))
                stats["products"] += 1
    finally:
        fetcher.close()


def run_cycle() -> dict | None:
    if not _running.acquire(blocking=False):
        log.info("já há um ciclo a correr")
        return None
    status["running"] = True
    stats = {"pages": 0, "products": 0, "errors": 0}
    touched: set[int] = set()
    with db.tx() as c:
        run_id = c.execute("INSERT INTO crawl_runs (started_at) VALUES (?)", (deals.now_iso(),)).lastrowid
    try:
        threads = []
        fetchers = []
        for name in config.ENABLED_STORES:
            module = STORES.get(name)
            if not module:
                continue
            f = Fetcher()
            fetchers.append(f)
            t = threading.Thread(target=_safe, args=(crawl_store, module, f, stats, touched), name=f"crawl-{name}")
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        for f in fetchers:
            f.close()
        _safe(refresh_user_products, touched, stats)
        deals.recompute(list(touched))
        _safe(notify.send_new_deals)
        _safe(alertas.run)
        _safe(cabaz.record, db.get())
    finally:
        note = "; ".join(f"{k}: {v}" for k, v in status["stores"].items())
        with db.tx() as c:
            c.execute("UPDATE crawl_runs SET finished_at=?, pages=?, products=?, errors=?, note=? WHERE id=?",
                      (deals.now_iso(), stats["pages"], stats["products"], stats["errors"], note, run_id))
        status.update(running=False, current=None, last_finished=deals.now_iso())
        _running.release()
    log.info("ciclo terminado: %s", stats)
    return stats


def _safe(fn, *args):
    try:
        fn(*args)
    except Exception:
        log.exception("erro em %s", getattr(fn, "__name__", fn))


# ---------- produtos adicionados por utilizadores (com proteção SSRF) ----------

class UnsafeURL(ValueError):
    pass


def _check_host(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443)
    except socket.gaierror as e:
        raise UnsafeURL("domínio inválido") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise UnsafeURL("endereço não permitido")


class SafeFetcher(Fetcher):
    """Fetcher para links de utilizadores: só https, só IPs públicos, páginas até 5 MB."""

    def __init__(self):
        super().__init__(delay=1.0)

        def guard(request: httpx.Request):
            if request.url.scheme != "https":
                raise UnsafeURL("só são aceites links https")
            _check_host(request.url.host)

        self.client.event_hooks["request"] = [guard]

    def get(self, url: str) -> str | None:
        if not self.allowed(url):
            raise BlockedByRobots(url)
        self._wait(urlsplit(url).netloc)
        with self.client.stream("GET", url) as r:
            if r.status_code != 200:
                return None
            chunks, size = [], 0
            for chunk in r.iter_bytes():
                size += len(chunk)
                if size > 5_000_000:
                    raise UnsafeURL("página demasiado grande")
                chunks.append(chunk)
            return b"".join(chunks).decode(r.encoding or "utf-8", errors="replace")


def fetch_product(url: str, fetcher: Fetcher | None = None):
    p = urlsplit(url.strip())
    if p.scheme != "https" or not p.netloc:
        raise UnsafeURL("o link tem de começar por https://")
    own = fetcher is None
    fetcher = fetcher or SafeFetcher()
    try:
        html = fetcher.get(url.strip())
    finally:
        if own:
            fetcher.close()
    if not html:
        return None
    return generic.parse_product_page(html, url.strip())


def track_url(url: str) -> int:
    """Chamado pelo site quando alguém cola um link. Devolve o id do produto."""
    existing = db.get().execute("SELECT id FROM products WHERE url=?", (generic.clean_url(url.strip()),)).fetchone()
    if existing:
        return existing["id"]
    total = db.get().execute("SELECT COUNT(*) FROM products WHERE user_added=1").fetchone()[0]
    if total >= config.MAX_USER_PRODUCTS:
        raise UnsafeURL("limite de produtos atingido")
    try:
        item = fetch_product(url)
    except BlockedByRobots as e:
        raise UnsafeURL("essa loja não permite robôs nesta página") from e
    except httpx.HTTPError as e:
        raise UnsafeURL("não consegui abrir o link") from e
    if not item:
        raise UnsafeURL("não encontrei um preço nessa página")
    pid = repo.upsert(item, user_added=True)
    deals.recompute([pid])
    return pid
