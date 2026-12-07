"""Pingo Doce (pingodoce.pt). O robots.txt proíbe paginação (?start=, ?sz=), por isso lemos a
1.ª página de cada (sub)categoria — há centenas, o que dá boa cobertura."""
import html as htmllib
import json
import re
from urllib.parse import unquote, urlsplit

from .base import ProductItem, clean_url, img_src, parse_price, soup, text_of

STORE = "pingodoce"
LABEL = "Pingo Doce"
HOST = "www.pingodoce.pt"
SEEDS = [
    "https://www.pingodoce.pt/home/produtos/promocoes",
    "https://www.pingodoce.pt/home/produtos/promocoes/poupe-esta-semana",
    "https://www.pingodoce.pt/home/produtos/promocoes/poupe-este-fim-de-semana",
    "https://www.pingodoce.pt/home",
]
PRIORITY_PREFIXES = ["/home/produtos/promocoes"]
CAT_PATH = re.compile(r"^/home/produtos(/[a-z0-9-]+){1,4}$")
EXCLUDE = re.compile(r"^/home/produtos/as-nossas-marcas")


def listing_urls(category_url: str):
    yield category_url


def discover_categories(html: str, page_url: str) -> list[str]:
    found = []
    for a in soup(html).find_all("a", href=True):
        href = a["href"]
        if href.startswith("/"):
            href = "https://" + HOST + href
        p = urlsplit(href)
        path = unquote(p.path).replace("​", "")
        if p.netloc == HOST and not p.query and CAT_PATH.match(path) and not EXCLUDE.match(path):
            found.append("https://" + HOST + path)
    return list(dict.fromkeys(found))


def parse_listing(html: str, page_url: str) -> list[ProductItem]:
    items = []
    for prod in soup(html).select("div.product[data-pid]"):
        tile = prod.select_one(".product-tile-pd") or prod
        info = {}
        try:
            gtm = json.loads(htmllib.unescape(tile.get("data-gtm-info", "{}")))
            info = (gtm.get("items") or [{}])[0]
        except ValueError:
            pass
        link = prod.select_one(".product-name-link a") or prod.select_one("a.product-tile-image-link")
        if not link:
            continue
        sale = prod.select_one(".sales .value")
        price = parse_price(sale.get("content")) if sale else None
        price = price or parse_price(info.get("price"))
        if not price:
            continue
        strike = prod.select_one(".strike-through .value")
        old = parse_price(strike.get("content")) if strike else None
        promo = text_of(prod.select_one(".promo-message")) or None
        unit = text_of(prod.select_one(".product-unit"))
        cats = [c.replace("​", "").strip() for c in (info.get("item_category2"), info.get("item_category")) if c]
        items.append(ProductItem(
            store=STORE,
            url=clean_url(link["href"], page_url),
            name=text_of(link) or info.get("item_name", ""),
            price=price,
            old_price=old,
            sku=prod.get("data-pid"),
            brand=text_of(prod.select_one(".product-brand-name")) or info.get("item_brand") or None,
            category=" › ".join(cats) or None,
            image=img_src(prod.select_one("img.product-tile-component-image") or prod.find("img")),
            unit_price=unit.split("|")[-1].strip() if unit else None,
            extra={"promo_note": promo} if promo else {},
        ).normalized())
    return items
