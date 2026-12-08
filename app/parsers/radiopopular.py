"""Radio Popular (radiopopular.pt): eletrodomésticos e tecnologia, na secção «Tecnologia e Casa».

As páginas de categoria trazem os produtos no HTML (schema.org/Product), 12 por página. As páginas
seguintes vêm por pedidos internos do site, por isso lemos a 1.ª página de cada categoria. Há
centenas de categorias, que o robô vai percorrendo por turnos.

O «preço antigo» da Radio Popular é quase sempre o PVPR (preço recomendado pela marca), e não um
preço a que a loja vendeu antes. Fica marcado como PVPR para o site dizer «vs PVP recomendado».
"""
import re
from urllib.parse import urlsplit

from .base import ProductItem, clean_url, parse_price, soup, text_of

STORE = "radiopopular"
LABEL = "Radio Popular"
SECTION = "tech"
HOST = "www.radiopopular.pt"
MAX_PAGES = 200  # páginas grandes (~1 MB): chega para dar a volta às categorias em poucos dias
SEEDS = [
    "https://www.radiopopular.pt/",
    "https://www.radiopopular.pt/categoria/maquinas-de-lavar-roupa",
    "https://www.radiopopular.pt/categoria/tvs",
    "https://www.radiopopular.pt/categoria/frigorificos-e-combinados",
    "https://www.radiopopular.pt/categoria/smartphones",
    "https://www.radiopopular.pt/categoria/computadores-portateis",
]
PRIORITY_PREFIXES = ["/categoria/"]
CAT_PATH = re.compile(r"^/categoria/[a-z0-9-]+/?$")
# acessórios, consumíveis e peças: muitos produtos baratos que não interessam para promoções
SKIP = re.compile(r"acessorio|cabos?-|capas?-|pelicula|consumive|tinteiro|toner|filtro|adaptador|carregador|"
                  r"bolsas?-|suporte|comando|pilha|bateria|cartao|substituic|peca|recarga|saco")


def _nice(name: str) -> str:
    """«AR CONDICIONADO HAIER AM35EA1GAA» -> «Ar Condicionado Haier AM35EA1GAA» (modelos ficam em maiúsculas)."""
    if not name.isupper():
        return name
    small = {"DE", "DA", "DO", "E", "COM", "PARA", "EM"}
    out = []
    for i, w in enumerate(name.split()):
        if any(ch.isdigit() for ch in w) or len(w) <= 2 and w not in small and w not in ("AR", "OU"):
            out.append(w)
        else:
            out.append(w.lower() if i and w in small else w.capitalize())
    return " ".join(out)


def listing_urls(category_url: str):
    yield category_url


def discover_categories(html: str, page_url: str) -> list[str]:
    found = []
    for href in re.findall(r'href="(https://www\.radiopopular\.pt/categoria/[^"?#]+|/categoria/[^"?#]+)"', html):
        path = urlsplit(href).path.rstrip("/")
        if CAT_PATH.match(path) and not SKIP.search(path):
            found.append("https://" + HOST + path)
    return list(dict.fromkeys(found))


def parse_listing(html: str, page_url: str) -> list[ProductItem]:
    doc = soup(html)
    if urlsplit(page_url).path in ("", "/"):
        return []  # página inicial: só serve para descobrir categorias
    category = text_of(doc.select_one("main h1") or doc.select_one("h1")) or None
    items = []
    for art in doc.select("article.product-grid-module"):
        name_el = art.select_one('meta[itemprop="name"]')
        link = art.select_one('a[href*="/produto/"]')
        price_el = art.select_one('[itemprop="price"]')
        if not (name_el and link and price_el):
            continue
        price = parse_price(price_el.get("content")) or parse_price(text_of(price_el))
        if not price:
            continue
        old_txt = text_of(art.select_one(".old-price"))
        old = parse_price(re.sub(r"[^\d.,\s]", " ", old_txt)) if old_txt else None
        extra = {}
        if old:
            extra["old_label"] = "PVPR" if "PVPR" in old_txt.upper() else None
        brand_el = art.select_one('[itemprop="brand"] meta[itemprop="name"]')
        sku_el = art.select_one('meta[itemprop="sku"]')
        img_el = art.select_one('[itemprop="image"]')
        image = img_el.get("content") if img_el else None
        if not image and img_el:
            m = re.search(r"url\('([^']+)'\)", img_el.get("style", ""))
            image = m.group(1) if m else None
        name = name_el.get("content", "").strip()
        items.append(ProductItem(
            store=STORE,
            url=clean_url(link["href"], page_url),
            name=_nice(name),
            price=price,
            old_price=old,
            sku=sku_el.get("content") if sku_el else None,
            brand=(brand_el.get("content") or "").title() or None if brand_el else None,
            category=category,
            image=image,
            extra={k: v for k, v in extra.items() if v},
        ).normalized())
    return items
