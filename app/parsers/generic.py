"""Extrator genérico para qualquer página de produto (JSON-LD, meta tags, microdata)."""
from urllib.parse import urlsplit

from .base import ProductItem, clean_url, find_jsonld_products, parse_price, soup, text_of


def store_from_url(url: str) -> str:
    host = urlsplit(url).netloc.lower()
    host = host[4:] if host.startswith("www.") else host
    return host.split(".")[0] if host.count(".") >= 1 else host


def _offer_price(offers) -> tuple[float | None, float | None]:
    if isinstance(offers, list):
        prices = [p for p in (_offer_price(o)[0] for o in offers) if p]
        return (min(prices) if prices else None), None
    if not isinstance(offers, dict):
        return None, None
    price = parse_price(offers.get("price") or offers.get("lowPrice"))
    old = None
    spec = offers.get("priceSpecification")
    specs = spec if isinstance(spec, list) else [spec] if spec else []
    for sp in specs:
        if isinstance(sp, dict):
            st = str(sp.get("priceType", ""))
            if "ListPrice" in st or "StrikethroughPrice" in st:
                old = parse_price(sp.get("price"))
            elif price is None:
                price = parse_price(sp.get("price"))
    return price, old


def parse_product_page(html: str, url: str) -> ProductItem | None:
    doc = soup(html)
    store = store_from_url(url)
    for p in find_jsonld_products(doc):
        price, old = _offer_price(p.get("offers"))
        if not price:
            continue
        image = p.get("image")
        if isinstance(image, list):
            image = image[0] if image else None
        if isinstance(image, dict):
            image = image.get("url")
        brand = p.get("brand")
        if isinstance(brand, dict):
            brand = brand.get("name")
        return ProductItem(
            store=store, url=clean_url(url), name=str(p.get("name") or "").strip() or url,
            price=price, old_price=old, sku=str(p.get("sku") or p.get("mpn") or "") or None,
            brand=brand, image=image, category=p.get("category") if isinstance(p.get("category"), str) else None,
        ).normalized()

    def meta(*names):
        for n in names:
            el = doc.find("meta", attrs={"property": n}) or doc.find("meta", attrs={"name": n}) \
                or doc.find(attrs={"itemprop": n})
            if el:
                return el.get("content") or text_of(el)
        return None

    price = parse_price(meta("product:price:amount", "og:price:amount", "price"))
    if not price:
        return None
    name = meta("og:title") or text_of(doc.find("h1")) or (doc.title.string if doc.title else url)
    return ProductItem(store=store, url=clean_url(url), name=str(name).strip(), price=price,
                       image=meta("og:image")).normalized()
