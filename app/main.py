"""Site público + agendador do robô."""
import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from markupsafe import Markup, escape
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

import hmac

from . import compare, config, crawler, db, sponsors
from .repo import normalize
from .charts import price_chart_svg
from .stores import STORES, in_section, label, section

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("promobot")
BASE = Path(__file__).parent

GROUPS = {
    "frescos": ("Frescos", ["Frescos", "Talho", "Peixaria", "Fruta", "Legumes", "Vegetais", "Padaria", "Charcutaria",
                            "Queijaria", "Carne", "Peixe"]),
    "laticinios": ("Laticínios e ovos", ["Latic", "Lácteos", "Ovos", "Iogurte"]),
    "mercearia": ("Mercearia", ["Mercearia", "Bolachas", "Cereais", "Arroz", "Massas", "Azeite", "Conservas", "Café"]),
    "bebidas": ("Bebidas", ["Bebidas", "Garrafeira", "Vinho", "Cerveja", "Águas", "Sumos"]),
    "congelados": ("Congelados", ["Congelados"]),
    "limpeza": ("Limpeza", ["Limpeza", "Papel Higi"]),
    "higiene": ("Higiene e beleza", ["Higiene", "Beleza"]),
    "bebe": ("Bebé", ["Bebé", "Bebe"]),
    "animais": ("Animais", ["Animais"]),
    "casa": ("Casa e outros", ["Casa", "Eletrodom", "Tecnologia", "Brinquedos"]),
}
# categorias da secção «Tecnologia e Casa» (a ordem conta: «ar condicionado portátil» é clima, não informática)
TECH_GROUPS = {
    "clima": ("Climatização", ["Ar Condicionado", "Aquecedor", "Aquecimento", "Ventoinha", "Ventilac", "Desumidific",
                               "Climatiz", "Radiador", "Salamandra", "Bomba de Calor", "Esquentador", "Termoacumulador"]),
    "grandes": ("Grandes eletrodomésticos", ["Frigorific", "Combinado", "Arca", "Lavar", "Secar", "Fogao", "Forno",
                                              "Placa", "Exaustor", "Garrafeira", "Cave de Vinho", "Encastre"]),
    "cozinha": ("Cozinha", ["Micro-ondas", "Microondas", "Cafe", "Fritadeira", "Air Fryer", "Robot de Cozinha",
                            "Liquidificador", "Batedeira", "Torradeira", "Chaleira", "Varinha", "Picadora", "Grelhador",
                            "Espremedor", "Panela", "Cozinha"]),
    "tv": ("TV e som", ["TV", "Televis", "Soundbar", "Barra de Som", "Coluna", "Auscultador", "Auricular",
                        "Aparelhage", "Audio", "Projetor"]),
    "telemoveis": ("Telemóveis e relógios", ["Smartphone", "Telemove", "Smartwatch", "Relogio", "Pulseira"]),
    "informatica": ("Informática", ["Portateis", "Computador", "Desktop", "Monitor", "Tablet", "Impressora",
                                    "Router", "Teclado", "Rato", "Disco", "Armazenamento", "Mesh"]),
    "gaming": ("Gaming", ["Consola", "PS5", "Playstation", "Xbox", "Nintendo", "Gaming", "Jogo"]),
    "casa": ("Casa e cuidado pessoal", ["Aspira", "Ferro", "Engomar", "Secador", "Barbear", "Depila", "Alisador",
                                        "Escova", "Balanca", "Limpeza", "Robot"]),
}
# ícones do menu de categorias
ICONS = {"frescos": "🥩", "laticinios": "🥛", "mercearia": "🥫", "bebidas": "🍷", "congelados": "🧊", "limpeza": "🧽",
         "higiene": "🧴", "bebe": "🍼", "animais": "🐾", "casa": "🏠", "clima": "❄️", "grandes": "🧺", "cozinha": "☕",
         "tv": "📺", "telemoveis": "📱", "informatica": "💻", "gaming": "🎮"}
SORTS = {
    "desconto": "discount_pct DESC",
    "recentes": "deal_since DESC, discount_pct DESC",
    "preco": "price ASC",
}
PAGE_SIZE = 48


# ---------------- agendador ----------------

def _last_run() -> datetime | None:
    row = db.get().execute("SELECT MAX(finished_at) FROM crawl_runs WHERE finished_at IS NOT NULL").fetchone()
    return datetime.fromisoformat(row[0]) if row and row[0] else None


def scheduler_loop(stop: threading.Event) -> None:
    first = True
    while not stop.is_set():
        last = _last_run()
        due = last is None or datetime.now(timezone.utc) - last >= timedelta(minutes=config.CRAWL_INTERVAL_MINUTES)
        if due and (config.CRAWL_ON_STARTUP or not first):
            try:
                crawler.run_cycle()
            except Exception:
                log.exception("ciclo do robô falhou")
        first = False
        stop.wait(60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.get()
    stop = threading.Event()
    t = threading.Thread(target=scheduler_loop, args=(stop,), daemon=True, name="scheduler")
    t.start()
    yield
    stop.set()


app = FastAPI(title=config.SITE_NAME, lifespan=lifespan)
app.add_middleware(GZipMiddleware, minimum_size=2000)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")


def euro(v) -> str:
    if v is None:
        return "—"
    return f"{v:,.2f} €".replace(",", "X").replace(".", ",").replace("X", ".")


def ago(ts: str | None) -> str:
    if not ts:
        return "nunca"
    delta = datetime.now(timezone.utc) - datetime.fromisoformat(ts)
    s = int(delta.total_seconds())
    if s < 90:
        return "agora mesmo"
    if s < 3600:
        return f"há {s // 60} min"
    if s < 86400:
        return f"há {s // 3600} h"
    return f"há {s // 86400} dias"


def ago_tag(ts: str | None):
    """Tempo relativo que o browser mantém atualizado (num site estático o HTML fica parado)."""
    if not ts:
        return "nunca"
    return Markup(f'<time datetime="{escape(ts)}" data-ago>{escape(ago(ts))}</time>')


def groups_for(sec: str) -> dict:
    return TECH_GROUPS if sec == "tech" else GROUPS


def group_of(text: str | None, sec: str = "super") -> str:
    """Categoria (chave de GROUPS ou TECH_GROUPS) de um produto, a partir do texto de pesquisa."""
    t = text or ""
    for key, (_, kws) in groups_for(sec).items():
        if any(normalize(k) in t for k in kws):
            return key
    return ""


templates.env.filters["euro"] = euro
templates.env.filters["ago"] = ago_tag
templates.env.filters["group"] = group_of
templates.env.globals.update(icons=ICONS, tech_groups=TECH_GROUPS, site_name=config.SITE_NAME, store_label=label, stores=STORES, groups=GROUPS, cfg=config,
                             current_year=datetime.now().year)


# ---------------- consultas ----------------

def query_products(*, deals_only: bool, loja: str = "", q: str = "", cat: str = "", sort: str = "desconto",
                   reais: bool = False, page: int = 1, limit: int = PAGE_SIZE, sec: str = ""):
    where, args = [], []
    if sec:
        keys = in_section(sec)
        where.append("store IN (" + ",".join("?" * len(keys)) + ")")
        args += keys
    if deals_only:
        where.append("is_deal=1")
    if loja:
        where.append("store=?")
        args.append(loja)
    if q:
        for word in normalize(q).split()[:6]:
            where.append("search_text LIKE ?")
            args.append(f"%{word}%")
    groups = groups_for(sec or (section(loja) if loja else "super"))
    if cat in groups:
        kws = groups[cat][1]
        where.append("(" + " OR ".join("search_text LIKE ?" for _ in kws) + ")")
        args += [f"%{normalize(k)}%" for k in kws]
    if reais:
        where.append("suspicious=0")
    sql_where = ("WHERE " + " AND ".join(where)) if where else ""
    order = SORTS.get(sort, SORTS["desconto"]) if deals_only else "is_deal DESC, discount_pct DESC, name"
    conn = db.get()
    total = conn.execute(f"SELECT COUNT(*) FROM products {sql_where}", args).fetchone()[0]
    rows = conn.execute(
        f"SELECT * FROM products {sql_where} ORDER BY {order} LIMIT ? OFFSET ?",
        (*args, limit, (max(page, 1) - 1) * limit),
    ).fetchall()
    return rows, total


def store_counts(sec: str | None = "super") -> list[dict]:
    """Lojas da secção (None = todas) com produtos, pela ordem de STORES, com o n.º de promoções de cada uma."""
    rows = {r["store"]: r for r in db.get().execute(
        "SELECT store, COUNT(*) AS products, COALESCE(SUM(is_deal), 0) AS deals FROM products GROUP BY store")}
    return [{"key": k, "label": m.LABEL, "products": rows[k]["products"], "deals": rows[k]["deals"]}
            for k, m in STORES.items() if k in rows and (sec is None or section(k) == sec)]


def site_stats():
    conn = db.get()
    r = conn.execute("SELECT COUNT(*), SUM(is_deal), SUM(is_deal AND suspicious) FROM products").fetchone()
    last = conn.execute("SELECT * FROM crawl_runs WHERE finished_at IS NOT NULL ORDER BY id DESC LIMIT 1").fetchone()
    return {"products": r[0] or 0, "deals": r[1] or 0, "suspicious": r[2] or 0,
            "last_run": last["finished_at"] if last else None, "running": crawler.status["running"]}


# ---------------- páginas ----------------

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    # página inicial só com destaques (supermercado e tecnologia); o resto está no menu
    sponsored = sponsors.pick("")
    return templates.TemplateResponse(request, "index.html", {
        "stats": site_stats(), "f": {"loja": ""},
        # patrocínio na inicial só quando há um a sério (sem o «Queres a tua loja aqui?»)
        "sponsored": sponsored, "sponsor_slot": bool(sponsored),
        "hl_super": top_deals(n=12, per_store=3, need_image=True),
        "hl_tech": top_deals("tech", n=12, per_store=12, need_image=True),
    })


def category_page(request: Request, sec: str, key: str):
    groups = groups_for(sec)
    if key not in groups:
        raise HTTPException(404, "Categoria não encontrada")
    rows, total = query_products(deals_only=True, sec=sec, cat=key, limit=200)
    return templates.TemplateResponse(request, "categoria.html", {
        "products": mix_stores(rows, 48, 12), "total": total, "stats": site_stats(), "sec": sec, "cat_key": key,
        "cat_label": groups[key][0], "cat_icon": ICONS.get(key, ""), "loja": "",
        "sponsored": sponsors.pick("") if sec == "super" else [], "sponsor_slot": sec == "super", "f": {"loja": ""},
    })


@app.get("/categoria/{key}", response_class=HTMLResponse)
def super_category(request: Request, key: str):
    return category_page(request, "super", key)


@app.get("/tecnologia/{key}", response_class=HTMLResponse)
def tech_category(request: Request, key: str):
    return category_page(request, "tech", key)


def mix_stores(rows, n: int, per_store: int) -> list:
    """Os primeiros `n`, com no máximo `per_store` da mesma loja (se não chegar, completa com o resto)."""
    per, out, rest = defaultdict(int), [], []
    for r in rows:
        if per[r["store"]] < per_store:
            per[r["store"]] += 1
            out.append(r)
        else:
            rest.append(r)
    return (out + rest)[:n]


@app.get("/loja/{key}", response_class=HTMLResponse)
def store_page(request: Request, key: str):
    if key not in STORES:
        raise HTTPException(404, "Supermercado não encontrado")
    rows, total = query_products(deals_only=True, loja=key, limit=2000)
    sec = section(key)
    return templates.TemplateResponse(request, "store.html", {
        "products": rows, "total": total, "stats": site_stats(), "store_tabs": store_counts(sec), "loja": key,
        "sec": sec, "groups": groups_for(sec),
        "sponsored": sponsors.pick(key), "sponsor_slot": True, "f": {"loja": key},
    })


@app.get("/tecnologia", response_class=HTMLResponse)
def tech_home(request: Request):
    """Secção «Tecnologia e Casa»: uma fila por categoria com as melhores promoções."""
    sections = []
    for key, (title, _) in TECH_GROUPS.items():
        rows, n = query_products(deals_only=True, sec="tech", cat=key, limit=12)
        if rows:
            sections.append({"key": key, "label": title, "icon": ICONS.get(key, ""), "rows": rows, "total": n,
                             "href": f"/tecnologia/{key}"})
    _, total = query_products(deals_only=True, sec="tech", limit=1)
    return templates.TemplateResponse(request, "tecnologia.html", {
        "sections": sections, "total": total, "stats": site_stats(), "store_tabs": store_counts("tech"), "loja": "",
        "sec": "tech", "groups": TECH_GROUPS, "f": {"loja": ""},
        "highlights": top_deals("tech", n=10, per_store=10, need_image=True),
    })


@app.get("/dados/produtos.json")
def all_products_json():
    """Todos os produtos, compactos: o browser usa isto para pesquisar, filtrar, favoritos e carrinho."""
    rows = db.get().execute(
        """SELECT id, store, name, brand, image, unit_price, price, old_price, median30, is_deal, discount_pct,
                  promo_note, suspicious, lowest_ever, deal_reason, deal_since, search_text FROM products
           WHERE price IS NOT NULL""").fetchall()
    out = []
    for r in rows:
        o = {"id": r["id"], "s": r["store"], "n": r["name"], "p": r["price"]}
        if r["brand"] and r["brand"].lower() not in r["name"].lower():
            o["b"] = r["brand"]
        for k, col in (("img", "image"), ("u", "unit_price"), ("op", "old_price")):
            if r[col]:
                o[k] = r[col]
        uv = compare.unit_value(r["unit_price"])
        if uv:
            o["uv"], o["uu"] = uv  # preço por kg / L / un, para comparar na lista de compras
        if r["is_deal"]:
            o["d"] = 1
            o["pct"] = round(r["discount_pct"] or 0)
            o["since"] = r["deal_since"]
            if r["promo_note"]:
                o["note"] = r["promo_note"]
            if not r["old_price"] and r["median30"] and r["median30"] > r["price"]:
                o["m"] = r["median30"]
            if r["suspicious"]:
                o["sus"] = 1
            elif r["lowest_ever"]:
                o["low"] = 1
            elif r["deal_reason"] and "média" in r["deal_reason"]:
                o["avg"] = 1
        o["t"] = r["search_text"] or normalize(r["name"])
        sec = section(r["store"])
        if sec == "tech":
            o["x"] = 1  # secção Tecnologia e Casa (fora das listas de supermercado)
        g = group_of(o["t"], sec)
        if g:
            o["g"] = g
        out.append(o)
    return JSONResponse({"atualizado": site_stats()["last_run"], "lojas": {k: m.LABEL for k, m in STORES.items()},
                         "tecnologia": in_section("tech"),
                         "produtos": out})


@app.get("/pesquisa", response_class=HTMLResponse)
def search(request: Request, q: str = ""):
    # a pesquisa é feita no browser (funciona igual no site estático)
    return templates.TemplateResponse(request, "search.html", {"q": q, "stats": site_stats()})


@app.get("/produto/{pid}", response_class=HTMLResponse)
def product(request: Request, pid: int):
    conn = db.get()
    p = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404, "Produto não encontrado")
    history = conn.execute("SELECT ts, price, old_price FROM prices WHERE product_id=? ORDER BY ts", (pid,)).fetchall()
    # o produto mais parecido em cada outra loja, para comparar preços (e preço por kg/L)
    sim = compare.matcher(conn).similar(pid)
    others = []
    if sim:
        rows = {r["id"]: r for r in conn.execute(
            f"SELECT * FROM products WHERE id IN ({','.join('?' * len(sim))})", [i for i, _ in sim])}
        others = [rows[i] for i, _ in sim if i in rows]
    me_uv = compare.unit_value(p["unit_price"])
    compare_rows = []
    for r in [p, *others]:
        uv = compare.unit_value(r["unit_price"])
        compare_rows.append({"p": r, "me": r["id"] == p["id"], "uv": uv})
    same_unit = [c for c in compare_rows if c["uv"] and me_uv and c["uv"][1] == me_uv[1]]
    by_unit = len(same_unit) == len(compare_rows)
    key = (lambda c: c["uv"][0]) if by_unit else (lambda c: c["p"]["price"])
    compare_rows.sort(key=key)
    if len(compare_rows) > 1:
        compare_rows[0]["best"] = True
    return templates.TemplateResponse(request, "product.html", {
        "p": p, "history": history, "chart": price_chart_svg([(h["ts"], h["price"]) for h in history]),
        "others": others, "compare": compare_rows if others else [], "by_unit": by_unit, "stats": site_stats(),
    })


@app.get("/favoritos", response_class=HTMLResponse)
def favorites(request: Request):
    # os favoritos vivem no aparelho de cada pessoa (localStorage); a página pede os cartões a seguir
    return templates.TemplateResponse(request, "favorites.html", {"stats": site_stats()})


@app.get("/favoritos/cartoes", response_class=HTMLResponse)
def favorite_cards(request: Request, ids: str = ""):
    wanted = [int(x) for x in ids.split(",") if x.strip().isdigit()][:300]
    if not wanted:
        return HTMLResponse("")
    rows = db.get().execute(
        f"SELECT * FROM products WHERE id IN ({','.join('?' * len(wanted))})", wanted).fetchall()
    by_id = {r["id"]: r for r in rows}
    ordered = [by_id[i] for i in wanted if i in by_id]  # mantém a ordem do aparelho (mais recentes primeiro)
    return templates.TemplateResponse(request, "_cards.html", {"products": ordered})


@app.get("/carrinho", response_class=HTMLResponse)
def cart_page(request: Request):
    # o carrinho vive no aparelho de cada pessoa (localStorage); a página pede os preços atuais a seguir
    return templates.TemplateResponse(request, "cart.html", {"stats": site_stats()})


@app.get("/api/produtos")
def api_products(ids: str = ""):
    """Preços atuais de vários produtos (usado pelo carrinho)."""
    wanted = [int(x) for x in ids.split(",") if x.strip().isdigit()][:300]
    if not wanted:
        return {"produtos": []}
    rows = db.get().execute(
        f"""SELECT id, store, name, brand, url, image, unit_price, price, old_price, is_deal, discount_pct, promo_note
            FROM products WHERE id IN ({','.join('?' * len(wanted))})""", wanted).fetchall()
    return {"produtos": [{**dict(r), "store_label": label(r["store"])} for r in rows]}


_rate: dict[str, deque] = defaultdict(deque)


def _rate_limited(ip: str, limit: int = 10, window: int = 3600) -> bool:
    now = time.time()
    dq = _rate[ip]
    while dq and dq[0] < now - window:
        dq.popleft()
    if len(dq) >= limit:
        return True
    dq.append(now)
    return False


@app.get("/seguir", response_class=HTMLResponse)
def follow_form(request: Request, erro: str = ""):
    return templates.TemplateResponse(request, "follow.html", {"erro": erro, "stats": site_stats()})


@app.post("/seguir")
def follow(request: Request, url: str = Form(...)):
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    if _rate_limited(ip):
        return RedirectResponse("/seguir?erro=Demasiados+pedidos.+Tenta+daqui+a+uma+hora.", status_code=303)
    try:
        pid = crawler.track_url(url)
    except crawler.UnsafeURL as e:
        return RedirectResponse(f"/seguir?erro={str(e).capitalize()}", status_code=303)
    except Exception:
        log.exception("erro a seguir %s", url)
        return RedirectResponse("/seguir?erro=Não+consegui+ler+esse+link.", status_code=303)
    return RedirectResponse(f"/produto/{pid}", status_code=303)


@app.get("/lista", response_class=HTMLResponse)
def shopping_list(request: Request):
    # a comparação é feita no browser, com /dados/produtos.json
    return templates.TemplateResponse(request, "lista.html", {"stats": site_stats()})


@app.get("/ajustes", response_class=HTMLResponse)
def settings(request: Request):
    return templates.TemplateResponse(request, "ajustes.html", {"stats": site_stats()})


def top_deals(sec: str = "super", n: int = 20, per_store: int = 5, need_image: bool = False) -> list:
    """Maiores descontos verdadeiros, no máximo `per_store` por loja (para variar)."""
    keys = in_section(sec)
    rows = db.get().execute(
        f"""SELECT * FROM products WHERE is_deal=1 AND suspicious=0 AND discount_pct >= 15
           AND store IN ({",".join("?" * len(keys))}) {"AND image IS NOT NULL" if need_image else ""}
           ORDER BY lowest_ever DESC, discount_pct DESC LIMIT 400""", keys).fetchall()
    per, out = defaultdict(int), []
    for r in sorted(rows, key=lambda r: -(r["discount_pct"] or 0)):
        if per[r["store"]] < per_store:
            per[r["store"]] += 1
            out.append(r)
        if len(out) == n:
            break
    return out


@app.get("/melhores", response_class=HTMLResponse)
def best_deals(request: Request):
    """Top 20: maiores descontos verdadeiros, no máximo 5 por loja, para ninguém ter de procurar."""
    return templates.TemplateResponse(request, "melhores.html", {"products": top_deals(), "stats": site_stats()})


@app.get("/sobre", response_class=HTMLResponse)
def about(request: Request):
    runs = db.get().execute("SELECT * FROM crawl_runs ORDER BY id DESC LIMIT 10").fetchall()
    return templates.TemplateResponse(request, "about.html", {"runs": runs, "stats": site_stats()})


@app.get("/termos", response_class=HTMLResponse)
def terms(request: Request):
    return templates.TemplateResponse(request, "terms.html", {"stats": site_stats()})


@app.get("/privacidade", response_class=HTMLResponse)
def privacy(request: Request):
    return templates.TemplateResponse(request, "privacy.html", {"stats": site_stats()})


@app.get("/instalar", response_class=HTMLResponse)
def install(request: Request):
    return templates.TemplateResponse(request, "install.html", {"stats": site_stats()})


@app.get("/404.html", response_class=HTMLResponse, include_in_schema=False)
def not_found_page(request: Request):
    return templates.TemplateResponse(request, "404.html", {"stats": site_stats()}, status_code=404)


@app.get("/apoiar", response_class=HTMLResponse)
def support(request: Request):
    return templates.TemplateResponse(request, "support.html", {"stats": site_stats()})


@app.get("/anunciar", response_class=HTMLResponse)
def advertise(request: Request, onde: str = "", enviado: int = 0, erro: str = ""):
    return templates.TemplateResponse(request, "advertise.html", {
        "stats": site_stats(), "packages": sponsors.packages(), "onde": onde, "enviado": enviado, "erro": erro})


@app.post("/anunciar")
def advertise_request(request: Request, negocio: str = Form(""), contacto: str = Form(""), localidade: str = Form(""),
                      pacote: str = Form(""), mensagem: str = Form(""), website: str = Form(""),
                      aceito: str = Form("")):
    if website:  # campo escondido: só robôs de spam o preenchem
        return RedirectResponse("/anunciar?enviado=1#pedido", status_code=303)
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    if _rate_limited("anunciar:" + ip, limit=5):
        return RedirectResponse("/anunciar?erro=Demasiados+pedidos.+Tenta+daqui+a+uma+hora.#pedido", status_code=303)
    if len(negocio.strip()) < 2 or len(contacto.strip()) < 5 or not aceito:
        return RedirectResponse("/anunciar?erro=Preenche+o+nome+do+neg%C3%B3cio,+um+contacto+e+aceita+o+tratamento+dos+dados.#pedido",
                                status_code=303)
    sponsors.add_request(negocio, contacto, localidade, pacote, mensagem)
    return RedirectResponse("/anunciar?enviado=1#pedido", status_code=303)


@app.get("/patrocinio/{sid}")
def sponsor_click(sid: str):
    """Conta o clique (sem guardar quem clicou) e segue para o site do patrocinador."""
    s = sponsors.find(sid)
    if not s:
        raise HTTPException(404)
    sponsors.click(s["id"])
    return RedirectResponse(s["link"], status_code=302)


def _token_ok(token: str) -> bool:
    return bool(config.ADMIN_TOKEN) and hmac.compare_digest(token.encode(), config.ADMIN_TOKEN.encode())


@app.get("/admin/patrocinios", response_class=HTMLResponse)
def sponsor_admin_form(request: Request):
    return templates.TemplateResponse(request, "admin_sponsors.html", {"stats": site_stats(), "report": None})


@app.post("/admin/patrocinios", response_class=HTMLResponse)
def sponsor_admin(request: Request, token: str = Form("")):
    ip = request.headers.get("x-forwarded-for", request.client.host if request.client else "?").split(",")[0].strip()
    if _rate_limited("admin:" + ip, limit=20) or not _token_ok(token):
        return templates.TemplateResponse(request, "admin_sponsors.html",
                                          {"stats": site_stats(), "report": None, "erro": True}, status_code=403)
    return templates.TemplateResponse(request, "admin_sponsors.html", {
        "stats": site_stats(), "report": sponsors.report(), "items": sponsors.load(),
        "requests": sponsors.requests_list(),
        "active_ids": {s["id"] for s in sponsors.load() if s in sponsors.active(s["loja"])},
        "file": config.SPONSORS_FILE,
    })


# ---------------- API ----------------

@app.get("/api/promocoes")
def api_deals(loja: str = "", q: str = "", cat: str = "", ordenar: str = "desconto", pagina: int = 1):
    rows, total = query_products(deals_only=True, loja=loja, q=q, cat=cat, sort=ordenar, page=pagina)
    return {"total": total, "pagina": pagina, "promocoes": [dict(r) for r in rows]}


@app.get("/api/produto/{pid}")
def api_product(pid: int):
    conn = db.get()
    p = conn.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not p:
        raise HTTPException(404)
    hist = conn.execute("SELECT ts, price, old_price FROM prices WHERE product_id=? ORDER BY ts", (pid,)).fetchall()
    return {**dict(p), "historico": [dict(h) for h in hist]}


@app.get("/api/estado")
def api_status():
    return {**site_stats(), "current": crawler.status["current"]}


@app.post("/admin/crawl")
def admin_crawl(token: str = Form("")):
    if not _token_ok(token):
        raise HTTPException(403)
    if crawler.status["running"]:
        return JSONResponse({"ok": False, "msg": "já está a correr"})
    threading.Thread(target=crawler.run_cycle, daemon=True).start()
    return {"ok": True}


@app.get("/healthz")
def health():
    return {"ok": True}


# ---------------- PWA (instalar no telemóvel) ----------------

@app.get("/manifest.webmanifest")
def manifest():
    return JSONResponse({
        "name": config.SITE_NAME, "short_name": config.SITE_NAME, "start_url": "/", "display": "standalone",
        "background_color": "#f6f7f4", "theme_color": "#0f5132", "lang": "pt-PT",
        "icons": [
            {"src": "/static/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any"},
            {"src": "/static/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/static/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/static/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }, media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    js = (BASE / "static" / "sw.js").read_text()
    return Response(js, media_type="application/javascript", headers={"Service-Worker-Allowed": "/"})
