"""Continente (continente.pt). Lê as grelhas de produtos das páginas de categoria.

O robots.txt proíbe pesquisa e paginação (?start=, ?sz=), por isso lemos apenas a 1.ª página
de cada (sub)categoria. Como há centenas de subcategorias, a cobertura é boa na mesma.
"""
import json
import re
from urllib.parse import urlsplit

from .base import ProductItem, clean_url, img_src, parse_price, soup, text_of

STORE = "continente"
LABEL = "Continente"
HOST = "www.continente.pt"
SEEDS = [
    "https://www.continente.pt/oportunidades/",
    "https://www.continente.pt/supermercado/",
    "https://www.continente.pt/bebe/",
    "https://www.continente.pt/animais/",
    "https://www.continente.pt/beleza/",
    "https://www.continente.pt/casa-e-jardim/",
]
# prioridade: supermercado primeiro
PRIORITY_PREFIXES = ["/oportunidades/", "/supermercado/", "/bebe/", "/animais/", "/beleza/"]
EXCLUDE = re.compile(
    r"^/(login|conta|carrinho|checkout|contactos|lojas|folhetos|marcas|sitemap|siga|negocios|servicos|loja-online|"
    r"produto|pesquisa|receitas|cultura-e-lazer)(/|$)"
)
CAT_PATH = re.compile(r"^/[a-z0-9-]+(/[a-z0-9-]+){0,4}/$")


def listing_urls(category_url: str):
    yield category_url  # sem paginação (proibida pelo robots.txt)


def discover_categories(html: str, page_url: str) -> list[str]:
    doc = soup(html)
    found = []
    for a in doc.find_all("a", href=True):
        href = a["href"]
        if href.startswith("/"):
            href = "https://" + HOST + href
        p = urlsplit(href)
        if p.netloc != HOST or p.query or p.fragment:
            continue
        if CAT_PATH.match(p.path) and not EXCLUDE.match(p.path):
            found.append(clean_url(href))
    return list(dict.fromkeys(found))


def parse_listing(html: str, page_url: str) -> list[ProductItem]:
    doc = soup(html)
    items = []
    for tile in doc.select("div.product-tile[data-product-tile-impression]"):
        try:
            info = json.loads(tile["data-product-tile-impression"])
        except (ValueError, KeyError):
            continue
        link = tile.select_one('a[href*="/produto/"]')
        if not link:
            continue
        price_el = tile.select_one(".pwc-tile--price-primary")
        price = parse_price(text_of(price_el)) or parse_price(info.get("price"))
        if not price:
            continue
        old = None
        list_el = tile.select_one(".prices-wrapper .list, .pwc-price-wrap .list")
        old_label = None
        if list_el:
            t = text_of(list_el)
            old = parse_price(t)
            old_label = "PVPR" if "PVPR" in t else None
        unit = tile.select_one(".pwc-tile--price-secondary:not(.d-none)")
        img = tile.select_one(".ct-image-container img") or tile.find("img", class_=re.compile("tile-image|ct-tile-image"))
        image = img_src(img)
        if not image and tile.get("data-confirmation-image"):
            try:
                image = json.loads(tile["data-confirmation-image"]).get("url")
            except ValueError:
                pass
        items.append(ProductItem(
            store=STORE,
            url=clean_url(link["href"], page_url),
            name=info.get("name") or text_of(link),
            price=price,
            old_price=old,
            sku=str(info.get("id") or "") or None,
            brand=info.get("brand") or None,
            category=(info.get("category") or "").replace("/", " › ") or None,
            image=image,
            unit_price=text_of(unit) or None,
            extra={"old_label": old_label} if old_label else {},
        ).normalized())
    return items
