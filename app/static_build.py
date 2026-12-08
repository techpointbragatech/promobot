"""Gera o site estático (para o GitHub Pages).

    python -m app.static_build --out _site            # só gera as páginas
    python -m app.static_build --crawl --out _site    # primeiro o robô dá uma volta às lojas

Usa a própria app (FastAPI) para desenhar cada página e grava-as como ficheiros:
/  -> index.html, /loja/lidl -> loja/lidl/index.html, /produto/12 -> produto/12/index.html, ...
"""
import argparse
import logging
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from . import config

log = logging.getLogger("promobot.build")

PAGES = ["/", "/melhores", "/tecnologia", "/lista", "/ajustes", "/pesquisa", "/favoritos", "/carrinho", "/sobre", "/termos", "/privacidade", "/instalar",
         "/apoiar", "/anunciar"]
FILES = ["/dados/produtos.json", "/manifest.webmanifest", "/sw.js", "/404.html"]


def target(out: Path, url: str) -> Path:
    if url == "/":
        return out / "index.html"
    if Path(url).suffix:  # ficheiro (json, js, ...)
        return out / url.lstrip("/")
    return out / url.lstrip("/") / "index.html"


def build(out: Path) -> int:
    config.STATIC_SITE = True
    from fastapi.testclient import TestClient

    from anyio.from_thread import start_blocking_portal

    from . import compare, db, main
    from .main import GROUPS, TECH_GROUPS, app, store_counts

    # durante a publicação os dados não mudam: estatísticas e índice de comparação calculados uma vez
    # (antes, cada uma das ~30 mil páginas de produto voltava a percorrer a tabela inteira)
    real_stats, real_matcher = main.site_stats, compare.matcher
    stats, m = real_stats(), real_matcher(db.get())
    main.site_stats, compare.matcher = (lambda: stats), (lambda conn: m)

    out.mkdir(parents=True, exist_ok=True)
    client = TestClient(app)  # sem «with»: não arranca o agendador do robô
    ids = [r[0] for r in db.get().execute("SELECT id FROM products WHERE price IS NOT NULL ORDER BY id")]
    urls = PAGES + [f"/loja/{s['key']}" for s in store_counts(None)] + [f"/categoria/{k}" for k in GROUPS] \
        + [f"/tecnologia/{k}" for k in TECH_GROUPS] + [f"/produto/{i}" for i in ids] + FILES

    t0, n = time.time(), 0
    try:
        with start_blocking_portal(**client.async_backend) as portal:
            client.portal = portal  # um só ciclo de eventos para todas as páginas
            for url in urls:
                r = client.get(url)
                if r.status_code not in (200, 404):
                    raise RuntimeError(f"{url} respondeu {r.status_code}")
                path = target(out, url)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(r.content)
                n += 1
    finally:
        main.site_stats, compare.matcher = real_stats, real_matcher

    # ficheiros fixos (css, js, ícones)
    shutil.copytree(Path(__file__).parent / "static", out / "static", dirs_exist_ok=True)
    domain = config.PUBLIC_BASE_URL.split("://", 1)[-1].strip("/")
    if domain and "localhost" not in domain:
        (out / "CNAME").write_text(domain + "\n")
    (out / ".nojekyll").write_text("")
    base = config.PUBLIC_BASE_URL.rstrip("/")
    if config.ADSENSE_CLIENT:
        pub = config.ADSENSE_CLIENT.removeprefix("ca-")
        (out / "ads.txt").write_text(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n")
    # ficheiros de validação do Google Search Console (não apagar)
    for token in ["google7b492885a94eebf9"]:
        (out / f"{token}.html").write_text(f"google-site-verification: {token}.html")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")
    today = datetime.now(timezone.utc).date().isoformat()
    sitemap = [f"<url><loc>{escape(base + (u if u == '/' else u + '/'))}</loc><lastmod>{today}</lastmod></url>"
               for u in urls if not Path(u).suffix]
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "\n".join(sitemap) + "\n</urlset>\n")
    log.info("site gerado: %d páginas em %.0fs -> %s", n, time.time() - t0, out)
    return n


def checkpoint() -> None:
    """Junta o diário (WAL) ao ficheiro principal, para a base de dados poder ser guardada como um só ficheiro."""
    from . import db
    conn = db.get()
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.commit()


def main(argv=None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="_site")
    ap.add_argument("--crawl", action="store_true", help="o robô dá uma volta às lojas antes de gerar")
    args = ap.parse_args(argv)
    os.environ["STATIC_SITE"] = "1"
    config.STATIC_SITE = True
    if args.crawl:
        from . import crawler
        crawler.run_cycle()
    out = Path(args.out)
    if out.exists():
        shutil.rmtree(out)
    build(out)
    checkpoint()
    return 0


if __name__ == "__main__":
    sys.exit(main())
