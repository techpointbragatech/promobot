"""Aldi (aldi.pt). Lemos a página «Oportunidades da semana» (~200 produtos)."""
import re

from .base import ProductItem, clean_url, img_src, parse_price, soup, text_of

STORE = "aldi"
LABEL = "Aldi"
HOST = "www.aldi.pt"
SEEDS = ["https://www.aldi.pt/oportunidades-da-semana.html"]
PRIORITY_PREFIXES = ["/oportunidades"]
DISCOVER = False


def listing_urls(category_url: str):
    yield category_url


def discover_categories(html: str, page_url: str) -> list[str]:
    return []


def parse_listing(html: str, page_url: str) -> list[ProductItem]:
    items = []
    for tile in soup(html).select("div.product-tile"):
        link = tile.select_one("a.product-tile__action[href]")
        price = parse_price(text_of(tile.select_one('[data-testid="tag-current-price-amount"]')))
        if not link or not price:
            continue
        old = parse_price(text_of(tile.select_one('[data-testid="tag-cross-price-label"]')))
        unit = text_of(tile.select_one('[data-testid="tag-base-price"]'))
        img = tile.select_one('img[data-testid="image"]')
        name = text_of(tile.select_one('[data-testid="product-name"]')) or link.get("title", "")
        sku = re.search(r"-(\d+)\.html$", link["href"])
        items.append(ProductItem(
            store=STORE,
            url=clean_url(link["href"], page_url),
            name=name,
            price=price,
            old_price=old,
            sku=sku.group(1) if sku else None,
            brand=text_of(tile.select_one('[data-testid="brand-name"]')) or None,
            image=(img.get("src") if img else None) or img_src(img),
            unit_price=re.sub(r"(\d)\.(\d)", r"\1,\2", unit.replace(" =", " =")) + " €" if unit else None,
            extra={"promo_note": "Oportunidade da semana"},
        ).normalized())
    return items
