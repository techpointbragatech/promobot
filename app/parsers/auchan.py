"""Auchan (auchan.pt). As páginas de categoria permitem paginação (?start=&sz=)."""
import html as htmllib
import json
import re
from urllib.parse import urlsplit

from .base import ProductItem, clean_url, img_src, parse_price, soup, text_of

STORE = "auchan"
LABEL = "Auchan"
HOST = "www.auchan.pt"
SEEDS = [
    "https://www.auchan.pt/pt/promocoes-auchan/",
    "https://www.auchan.pt/pt/alimentacao/",
    "https://www.auchan.pt/pt/produtos-frescos/",
    "https://www.auchan.pt/pt/bebidas-e-garrafeira/",
    "https://www.auchan.pt/pt/limpeza-da-casa-e-roupa/",
    "https://www.auchan.pt/pt/beleza-e-higiene/",
    "https://www.auchan.pt/pt/o-mundo-do-bebe/",
    "https://www.auchan.pt/pt/animais/",
]
PRIORITY_PREFIXES = ["/pt/promocoes", "/pt/alimentacao/", "/pt/produtos-frescos/", "/pt/bebidas"]
PAGE_SIZE = 48
MAX_PAGES_PER_CATEGORY = 40  # até ~1900 produtos por categoria-raiz
CAT_PATH = re.compile(r"^/pt/[a-z0-9-]+(/[a-z0-9-]+){0,3}/$")
EXCLUDE = re.compile(r"^/pt/(conta|perfil|favoritos|carrinho|checkout|lojas|folhetos|receitas|servicos|campanhas-e-passatempos)(/|$)")
# Seeds já paginam a categoria inteira (subcategorias incluídas): não precisamos de descobrir mais.
DISCOVER = False


def listing_urls(category_url: str):
    yield category_url
    for page in range(1, MAX_PAGES_PER_CATEGORY):
        yield f"{category_url}?start={page * PAGE_SIZE}&sz={PAGE_SIZE}"


def discover_categories(html: str, page_url: str) -> list[str]:
    doc = soup(html)
    found = []
    for a in doc.find_all("a", href=True):
        href = a["href"]
        if href.startswith("/"):
            href = "https://" + HOST + href
        p = urlsplit(href)
        if p.netloc == HOST and not p.query and CAT_PATH.match(p.path) and not EXCLUDE.match(p.path):
            found.append(clean_url(href))
    return list(dict.fromkeys(found))


def parse_listing(html: str, page_url: str) -> list[ProductItem]:
    doc = soup(html)
    items = []
    for prod in doc.select("div.product[data-pid]"):
        tile = prod.select_one(".product-tile") or prod
        gtm = {}
        raw = tile.get("data-gtm-new") or tile.get("data-gtm")
        if raw:
            try:
                gtm = json.loads(htmllib.unescape(raw))
            except ValueError:
                gtm = {}
        url = None
        try:
            urls = json.loads(htmllib.unescape(tile.get("data-urls", "{}")))
            url = urls.get("absoluteProductUrl") or urls.get("productUrl")
        except ValueError:
            pass
        if not url:
            a = prod.select_one(".auc-product-tile__name a, .pdp-link a")
            url = a["href"] if a else None
        if not url:
            continue
        sale = prod.select_one(".sales .value")
        price = parse_price(sale.get("content") if sale and sale.get("content") else text_of(sale))
        strike = prod.select_one(".strike-through.value, .strike-through")
        old = parse_price(strike.get("content") if strike and strike.get("content") else text_of(strike)) if strike else None
        if not price and gtm.get("price"):
            list_price = parse_price(gtm.get("price"))
            disc = parse_price(gtm.get("discount")) or 0
            if list_price:
                price = round(list_price - disc, 2)
                old = list_price if disc else None
        if not price:
            continue
        name_el = prod.select_one(".auc-product-tile__name a, .pdp-link a")
        cats = [gtm.get(k) for k in ("item_category", "item_category2", "item_category3", "item_category4") if gtm.get(k)]
        unit = prod.select_one(".auc-measures--price-per-unit")
        promo = prod.select_one(".auc-price__promotion__label")
        items.append(ProductItem(
            store=STORE,
            url=clean_url(url, page_url),
            name=(text_of(name_el) or gtm.get("item_name") or "").strip().capitalize(),
            price=price,
            old_price=old,
            sku=prod.get("data-pid"),
            brand=(gtm.get("item_brand") or "").title() or None,
            category=" › ".join(cats) or None,
            image=img_src(prod.select_one("img.tile-image") or prod.find("img")),
            unit_price=re.sub(r"(\d)\.(\d)", r"\1,\2", text_of(unit)) or None,
            extra={"promo_label": text_of(promo)} if promo else {},
        ).normalized())
    return items
