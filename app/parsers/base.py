import json
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup


@dataclass
class ProductItem:
    store: str
    url: str
    name: str
    price: float
    old_price: float | None = None
    sku: str | None = None
    brand: str | None = None
    category: str | None = None
    image: str | None = None
    unit_price: str | None = None
    extra: dict = field(default_factory=dict)

    def normalized(self) -> "ProductItem":
        if self.old_price is not None and self.old_price <= self.price + 0.001:
            self.old_price = None
        self.name = " ".join(self.name.split())
        return self


# (?!\d): «1049.99» não pode ser lido como «104» (preços de 4 dígitos sem separador de milhares)
_PRICE_RX = re.compile(r"(\d{1,3}(?:[ . ]\d{3})*(?:[.,]\d{1,2})?(?!\d)|\d+(?:[.,]\d{1,2})?)")


def parse_price(value) -> float | None:
    """'1.299,99 €' -> 1299.99 ; '0.85' -> 0.85 ; 5.28 -> 5.28"""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    text = str(value).replace("€", " ").strip()
    text = re.sub(r"(\d)\s+([.,]\d)", r"\1\2", text)  # «2 ,99» (cêntimos noutro elemento) -> «2,99»
    m = _PRICE_RX.search(text)
    if not m:
        return None
    num = m.group(1).replace(" ", "").replace(" ", "")
    if "," in num and "." in num:
        num = num.replace(".", "").replace(",", ".") if num.rfind(",") > num.rfind(".") else num.replace(",", "")
    elif "," in num:
        num = num.replace(",", ".")
    elif num.count(".") > 1 or re.fullmatch(r"\d{1,3}\.\d{3}", num):
        num = num.replace(".", "")
    try:
        v = float(num)
    except ValueError:
        return None
    return v if v > 0 else None


def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def clean_url(url: str, base: str | None = None) -> str:
    """URL absoluto sem query nem fragmento (para identificar o produto)."""
    if base:
        url = urljoin(base, url)
    p = urlsplit(url)
    return urlunsplit((p.scheme or "https", p.netloc, p.path, "", ""))


def text_of(el) -> str:
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""


def img_src(img) -> str | None:
    if not img:
        return None
    for attr in ("data-src", "src", "data-srcset", "srcset"):
        v = (img.get(attr) or "").strip()
        if v and not v.startswith("data:"):
            return v.split(" ")[0]
    return None


def find_jsonld_products(doc: BeautifulSoup) -> list[dict]:
    out: list[dict] = []

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            t = node.get("@type")
            types = t if isinstance(t, list) else [t]
            if "Product" in types:
                out.append(node)
            for k in ("@graph", "itemListElement", "item", "mainEntity"):
                if k in node:
                    walk(node[k])

    for s in doc.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(s.string or s.get_text() or ""))
        except (json.JSONDecodeError, TypeError):
            continue
    return out
