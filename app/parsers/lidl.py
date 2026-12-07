"""Lidl (lidl.pt). O Lidl não tem loja online de supermercado: lemos as páginas semanais de
promoções/campanhas (ex.: «Promoções da semana», «Ofertas Lidl Plus»), que a página inicial lista."""
import html as htmllib
import json
import re
from urllib.parse import urlsplit

from .base import ProductItem, clean_url, soup

STORE = "lidl"
LABEL = "Lidl"
HOST = "www.lidl.pt"
SEEDS = ["https://www.lidl.pt/"]  # só para descobrir as campanhas da semana
PRIORITY_PREFIXES = ["/", "/c/store/promocoes-da-semana", "/c/store/ofertas-lidl-plus"]
CAMPAIGN_PATH = re.compile(r"^/c/(store/)?[a-z0-9-]+/a\d+$")
EXCLUDE = re.compile(r"(parkside|moda|plantas|desporto|casa-e-decoracao|brinquedos|ferramentas)")
GRID_RX = re.compile(r'data-grid-data="([^"]*)"')


def listing_urls(category_url: str):
    yield category_url


def discover_categories(html: str, page_url: str) -> list[str]:
    found = []
    for a in soup(html).find_all("a", href=True):
        href = a["href"]
        if href.startswith("/"):
            href = "https://" + HOST + href
        p = urlsplit(href)
        if p.netloc == HOST and not p.query and CAMPAIGN_PATH.match(p.path) and not EXCLUDE.search(p.path):
            found.append(clean_url(href))
    return list(dict.fromkeys(found))


def _price_block(d: dict) -> tuple[dict | None, str | None, str | None]:
    """Devolve (bloco de preço, nota, texto de desconto tipo "-27%")."""
    p = d.get("price") or {}
    if p.get("price"):
        return p, None, None
    lp = d.get("lidlPlus") or []
    if lp and isinstance(lp, list) and (lp[0].get("price") or {}).get("price"):
        return lp[0]["price"], "Preço com Lidl Plus", lp[0].get("highlightText")
    return None, None, None


def parse_listing(html: str, page_url: str) -> list[ProductItem]:
    items = []
    for raw in GRID_RX.findall(html):
        try:
            d = json.loads(htmllib.unescape(raw))
        except ValueError:
            continue
        block, note, highlight = _price_block(d)
        url = d.get("canonicalUrl") or d.get("canonicalPath")
        if not block or not url:
            continue
        disc = block.get("discount") or {}
        old = block.get("oldPrice") or disc.get("deletedPrice")
        m = re.fullmatch(r"\s*-\s*(\d{1,2})\s*%\s*", highlight or "")
        if not old and m:  # Lidl Plus só mostra a % de desconto: calculamos o preço normal
            old = round(float(block["price"]) / (1 - int(m.group(1)) / 100), 2)
        base = (block.get("basePrice") or {}).get("text")
        pack = (block.get("packaging") or {}).get("text")
        badges = [b.get("text") for b in ((d.get("stockAvailability") or {}).get("badgeInfo") or {}).get("badges", [])
                  if b.get("text")]
        cat = ((d.get("keyfacts") or {}).get("wonCategoryPrimary") or "").split("/")
        notes = [n for n in (note, badges[0] if badges else None) if n]
        items.append(ProductItem(
            store=STORE,
            url=clean_url(url, "https://" + HOST),
            name=d.get("fullTitle") or d.get("title") or "",
            price=float(block["price"]),
            old_price=float(old) if old else None,
            sku=str(d.get("productId") or d.get("erpNumber") or "") or None,
            brand=((d.get("brand") or {}).get("name") or "").title() or None,
            category=" › ".join(c for c in cat[2:] if c) or None,
            image=d.get("image"),
            unit_price=(f"{base} €" if base else pack) or None,
            extra={"promo_note": " · ".join(notes)} if notes else {},
        ).normalized())
    return items
