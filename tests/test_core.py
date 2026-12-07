import os
from datetime import datetime, timedelta, timezone

os.environ.setdefault("DATABASE_PATH", ":memory:")
os.environ["CRAWL_ON_STARTUP"] = "0"

from app import db, deals, repo  # noqa: E402
from app.parsers import ProductItem, auchan, continente, generic, parse_price  # noqa: E402
from app.robots import Robots  # noqa: E402


def test_parse_price():
    assert parse_price("1.299,99 €") == 1299.99
    assert parse_price("0,85 €") == 0.85
    assert parse_price("0.85") == 0.85
    assert parse_price("5,28€") == 5.28
    assert parse_price(5.28) == 5.28
    assert parse_price("1.299") == 1299
    assert parse_price("grátis") is None


def test_robots_wildcards():
    r = Robots("User-agent: *\nDisallow: /pesquisa\nDisallow: /*?start=\nDisallow: *q=*\nAllow: /favicon.ico\n"
               "User-agent: GPTBot\nDisallow:\n")
    assert not r.allowed("https://x.pt/pesquisa/?q=leite")
    assert not r.allowed("https://x.pt/supermercado/?start=35")
    assert not r.allowed("https://x.pt/foo?q=1")
    assert r.allowed("https://x.pt/supermercado/")
    assert r.allowed("https://x.pt/produto/leite-123.html")


CONT_TILE = """
<div class="product-tile col-product-tile pid-1" data-product-tile-impression='{"name":"Leite UHT Magro","id":"1","price":5.0,"brand":"Gresso","category":"Supermercado/Leites"}'>
 <div class="ct-image-container"><img data-src="https://img/1.jpg"></div>
 <a href="https://www.continente.pt/produto/leite-1.html">Leite</a>
 <div class="pwc-price-wrap"><div class="prices-wrapper"><div class="list "> 5,46&euro; </div>
 <span class="pwc-tile--price-primary"> 5<span class="decimalPrice">,00&euro;</span></span></div>
 <div class="pwc-tile--price-secondary ">0,86&euro;/lt</div></div>
</div>"""

AUCHAN_TILE = """
<div class="product" data-pid="3998562"><div class="product-tile" data-urls='{"productUrl":"/pt/leite/3998562.html"}'
 data-gtm-new='{"item_name":"LEITE UHT INTEIRO AUCHAN 1L","item_brand":"AUCHAN","item_category":"Alimentação","price":"0.99","discount":"0.14"}'>
 <img class="tile-image" data-src="https://img/a.jpg">
 <div class="auc-product-tile__name"><div class="pdp-link"><h3><a href="/pt/leite/3998562.html">leite uht inteiro auchan 1l</a></h3></div></div>
 <span class="auc-measures--price-per-unit">0.85 €/Lt</span>
 <span class="strike-through value" content="0.99">0,99 €</span>
 <span class="sales"><span class="value" content="0.85">0,85 €</span></span>
</div></div>"""


def test_store_parsers():
    [c] = continente.parse_listing(CONT_TILE, "https://www.continente.pt/supermercado/")
    assert (c.price, c.old_price, c.brand, c.unit_price) == (5.0, 5.46, "Gresso", "0,86€/lt")
    assert c.category == "Supermercado › Leites"
    [a] = auchan.parse_listing(AUCHAN_TILE, "https://www.auchan.pt/pt/alimentacao/")
    assert (a.price, a.old_price, a.sku) == (0.85, 0.99, "3998562")
    assert a.unit_price == "0,85 €/Lt"
    assert a.url == "https://www.auchan.pt/pt/leite/3998562.html"


def test_generic_jsonld():
    html = '''<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"Auscultadores X",
    "brand":{"@type":"Brand","name":"Sony"},"image":["https://img/x.jpg"],"sku":"X1",
    "offers":{"@type":"Offer","price":"79.99","priceCurrency":"EUR"}}</script>'''
    p = generic.parse_product_page(html, "https://www.loja.pt/p/x?utm_source=a")
    assert p.name == "Auscultadores X" and p.price == 79.99 and p.brand == "Sony"
    assert p.url == "https://www.loja.pt/p/x" and p.store == "loja"


def _hist(days_prices):
    now = datetime.now(timezone.utc)
    return [((now - timedelta(days=d)).isoformat(), p) for d, p in days_prices]


def test_evaluate_store_discount():
    ev = deals.evaluate(0.85, 0.99, _hist([(0, 0.85)]))
    assert ev["is_deal"] and ev["discount_pct"] == 14.1 and not ev["suspicious"]


def test_evaluate_history_drop():
    ev = deals.evaluate(1.50, None, _hist([(20, 2.0), (10, 2.0), (5, 2.0), (0, 1.5)]))
    assert ev["is_deal"] and ev["discount_pct"] == 25.0 and "média" in ev["deal_reason"]
    assert ev["lowest_ever"]


def test_evaluate_fake_discount():
    # loja diz "antes 3€", mas o produto esteve sempre a 2€
    ev = deals.evaluate(2.0, 3.0, _hist([(25, 2.0), (12, 2.0), (0, 2.0)]))
    assert ev["is_deal"] and ev["suspicious"]


def test_no_deal_small_discount():
    ev = deals.evaluate(0.95, 0.99, _hist([(0, 0.95)]))
    assert not ev["is_deal"]


def test_repo_and_recompute():
    db.set_connection(db.connect(":memory:"))
    item = ProductItem(store="auchan", url="https://www.auchan.pt/pt/x/1.html", name="X", price=1.0, old_price=1.5)
    pid = repo.upsert(item)
    assert repo.upsert(item) == pid  # sem duplicados
    assert db.get().execute("SELECT COUNT(*) FROM prices WHERE product_id=?", (pid,)).fetchone()[0] == 1
    deals.recompute([pid])
    row = db.get().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    assert row["is_deal"] == 1 and row["discount_pct"] == 33.3 and row["deal_since"]


def test_site_pages():
    from fastapi.testclient import TestClient

    from app.main import app
    db.set_connection(db.connect(":memory:"))
    pid = repo.upsert(ProductItem(store="continente", url="https://www.continente.pt/produto/a-1.html",
                                  name="Café Delta", price=3.0, old_price=4.0, category="Supermercado › Mercearia"))
    deals.recompute([pid])
    with TestClient(app) as client:
        r = client.get("/")
        assert r.status_code == 200 and "Café Delta" in r.text and "-25%" in r.text
        assert 'class="store-section"' in r.text and 'href="/loja/continente"' in r.text  # agrupado por supermercado
        assert "Café Delta" in client.get("/loja/continente").text
        assert client.get("/loja/nao-existe").status_code == 404
        assert client.get(f"/produto/{pid}").status_code == 200
        # dados para o browser (pesquisa, filtros, favoritos, carrinho funcionam sem servidor)
        d = client.get("/dados/produtos.json").json()
        p = d["produtos"][0]
        assert p["id"] == pid and p["s"] == "continente" and p["d"] == 1 and p["pct"] == 25 and p["op"] == 4.0
        assert p["g"] == "mercearia" and "cafe delta" in p["t"] and d["lojas"]["continente"] == "Continente"
        assert "PB.load()" in client.get("/pesquisa?q=cafe").text
        assert client.get("/api/promocoes").json()["total"] == 1
        assert client.get("/seguir").status_code == 200
        assert "PB.load()" in client.get("/favoritos").text
        # carrinho: página + preços atuais pedidos pelo aparelho
        r = client.get("/carrinho")
        assert r.status_code == 200
        assert "toggleGot" in r.text and "wakeLock" in r.text  # marcar na loja + modo compras
        prods = client.get(f"/api/produtos?ids={pid},999").json()["produtos"]
        assert [p["id"] for p in prods] == [pid] and prods[0]["store_label"] == "Continente"
        assert f'data-cart-id="{pid}"' in client.get("/").text
        assert client.get("/sobre").status_code == 200
        # páginas legais, instalação e crédito no rodapé
        for path, text in [("/termos", "Termos de utilização"), ("/privacidade", "não usa cookies"),
                           ("/instalar", "Adicionar ao ecrã principal")]:
            page = client.get(path)
            assert page.status_code == 200 and text in page.text, path
            assert "Desenvolvido por" in page.text and "<b>TechPoint</b>" in page.text
            assert 'href="https://www.instagram.com/techpointbraga/"' in page.text and ">techpointbraga.pt</a>" in page.text
            assert "livroreclamacoes" not in page.text
        terms_txt = client.get("/termos").text
        assert '<link rel="canonical" href="https://promobot.store/termos">' in terms_txt
        assert 'content="https://promobot.store/static/og.png"' in terms_txt
        assert "mantido por <b>PromoBot</b>" in terms_txt and "desenvolvida pela TechPoint" in terms_txt
        assert 'href="mailto:geral01@techpointbraga.pt"' in client.get("/privacidade").text  # contacto provisório
        assert "mailto:geral01@techpointbraga.pt" in client.get("/anunciar").text
        assert client.get("/manifest.webmanifest").status_code == 200
        # links inseguros são recusados
        r = client.post("/seguir", data={"url": "http://127.0.0.1/admin"}, follow_redirects=False)
        assert r.status_code == 303 and "erro" in r.headers["location"]


def test_blocked_store_stops_quickly():
    from app import crawler
    db.set_connection(db.connect(":memory:"))

    class Blocked:
        last_status = 403
        calls = 0

        def get(self, url):
            Blocked.calls += 1
            return None

        def allowed(self, url):
            return True

    stats = {"pages": 0, "products": 0, "errors": 0}
    crawler.crawl_store(continente, Blocked(), stats, set())
    assert Blocked.calls == crawler.MAX_CONSECUTIVE_FAILURES
    assert "bloqueado" in crawler.status["stores"]["continente"]


PD_TILE = """
<div class="product" data-pid="48150"><div class="product-tile-pd" data-pid="48150"
 data-gtm-info='{"items":[{"item_name":"Leite Achocolatado","item_brand":"Mimosa","item_category":"Leite Achocolatado​","item_category2":"Leite e Bebidas Vegetais","price":1.6}]}'>
 <img class="product-tile-component-image" src="https://static/x.png">
 <div class="product-name-link"><a href="/home/produtos/leite/leite-achocolatado-48150.html">Leite Achocolatado Pack 4</a></div>
 <div class="product-brand-name"> Mimosa </div><div class="product-unit"> 4 x 200 ml | 2 €/L </div>
 <div class="product-price"><span class="sales reduced-price"><span class="value" content="1.6"></span>1,60 €</span>
 <span class="strike-through list"><span class="value" content="2.0">2,00 €</span></span>
 <span class="promo-message">Promoção até 07/12</span></div>
</div></div>"""

LIDL_GRID = """<div data-grid-data="{&quot;fullTitle&quot;:&quot;Cenoura Nacional&quot;,&quot;productId&quot;:1,
&quot;canonicalUrl&quot;:&quot;/p/cenoura/p1&quot;,&quot;price&quot;:{&quot;price&quot;:null},&quot;lidlPlus&quot;:[{&quot;price&quot;:
{&quot;price&quot;:0.79,&quot;packaging&quot;:{&quot;text&quot;:&quot;Emb. 1 kg&quot;}},&quot;highlightText&quot;:&quot;-27%&quot;}],
&quot;brand&quot;:{&quot;name&quot;:&quot;&quot;}}"></div>"""

ALDI_TILE = """<div class="product-tile"><img data-testid="image" src="https://img/d.png">
<h2 data-testid="product-name">Diospiro</h2>
<span data-testid="tag-current-price-amount">1.89</span><span data-testid="tag-cross-price-label"><span>2.29</span></span>
<span data-testid="tag-base-price">kg = 1.89</span>
<a class="link product-tile__action" href="https://www.aldi.pt/produto-detalhe/diospiro-62050000.html">Diospiro</a></div>"""


def test_new_store_parsers():
    from app.parsers import aldi, lidl, pingodoce
    [p] = pingodoce.parse_listing(PD_TILE, "https://www.pingodoce.pt/home/produtos/x")
    assert (p.price, p.old_price, p.brand, p.unit_price) == (1.6, 2.0, "Mimosa", "2 €/L")
    assert p.extra["promo_note"] == "Promoção até 07/12" and "​" not in p.category
    [lp] = lidl.parse_listing(LIDL_GRID, "https://www.lidl.pt/c/x/a1")
    assert lp.price == 0.79 and lp.old_price == 1.08 and "Lidl Plus" in lp.extra["promo_note"]
    assert lp.url == "https://www.lidl.pt/p/cenoura/p1"
    [a] = aldi.parse_listing(ALDI_TILE, "https://www.aldi.pt/oportunidades-da-semana.html")
    assert (a.price, a.old_price, a.sku, a.unit_price) == (1.89, 2.29, "62050000", "kg = 1,89 €")


def test_lidl_discovers_only_food_campaigns():
    from app.parsers import lidl
    html = ('<a href="/c/store/promocoes-da-semana-w50/a10108325">x</a><a href="/c/store/parkside-w50/a1">y</a>'
            '<a href="/c/lojas-e-horarios/s10020746">z</a>')
    assert lidl.discover_categories(html, "https://www.lidl.pt/") == [
        "https://www.lidl.pt/c/store/promocoes-da-semana-w50/a10108325"]


def test_old_database_is_migrated():
    import sqlite3
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, store TEXT, name TEXT, url TEXT UNIQUE, "
                 "first_seen TEXT, last_seen TEXT, is_deal INTEGER DEFAULT 0, suspicious INTEGER DEFAULT 0)")
    db._migrate(conn)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(products)")}
    assert {"promo_note", "search_text", "old_label"} <= cols


def test_sponsors_and_support(tmp_path, monkeypatch):
    import json
    from datetime import date
    from fastapi.testclient import TestClient
    from app import config, sponsors
    from app.main import app

    db.set_connection(db.connect(":memory:"))
    f = tmp_path / "patrocinios.json"
    f.write_text(json.dumps([
        {"id": "talho-ze", "nome": "Talho do Zé", "texto": "Carne fresca", "link": "https://exemplo.pt/ze"},
        {"id": "so-lidl", "nome": "Padaria Lidl", "link": "https://exemplo.pt/p", "loja": "lidl"},
        {"id": "acabou", "nome": "Velho", "link": "https://exemplo.pt/v", "fim": "2000-01-01"},
        {"id": "pausado", "nome": "Pausado", "link": "https://exemplo.pt/x", "ativo": False},
        {"id": "inseguro", "nome": "Mau", "link": "http://exemplo.pt/"},
        {"id": "Mau ID!", "nome": "Mau", "link": "https://exemplo.pt/"},
    ]), encoding="utf-8")
    monkeypatch.setattr(config, "SPONSORS_FILE", str(f))
    monkeypatch.setattr(config, "ADMIN_TOKEN", "segredo")
    assert [s["id"] for s in sponsors.load()] == ["talho-ze", "so-lidl", "acabou", "pausado"]
    assert [s["id"] for s in sponsors.active("", date(2026, 12, 6))] == ["talho-ze"]
    assert {s["id"] for s in sponsors.active("lidl", date(2026, 12, 6))} == {"talho-ze", "so-lidl"}

    with TestClient(app) as client:
        home = client.get("/").text
        assert "Talho do Zé" in home and "Patrocinado" in home and 'rel="sponsored noopener"' in home
        assert "Padaria Lidl" not in home and "Pausado" not in home
        r = client.get("/patrocinio/talho-ze", follow_redirects=False)
        assert r.status_code == 302 and r.headers["location"] == "https://exemplo.pt/ze"
        assert client.get("/patrocinio/nao-existe", follow_redirects=False).status_code == 404
        rep = {x["id"]: x for x in sponsors.report()}
        assert rep["talho-ze"]["views"] >= 1 and rep["talho-ze"]["clicks"] == 1
        # números só com o código certo
        assert client.post("/admin/patrocinios", data={"token": "errado"}).status_code == 403
        ok = client.post("/admin/patrocinios", data={"token": "segredo"})
        assert ok.status_code == 200 and "Talho do Zé" in ok.text and "a mostrar" in ok.text
        # apoiar: sem link configurado não há botão; com link aparece
        assert "ko-fi.com" not in client.get("/apoiar").text
        monkeypatch.setattr(config, "SUPPORT_URL", "https://ko-fi.com/promobot")
        page = client.get("/apoiar").text
        assert 'href="https://ko-fi.com/promobot"' in page
        assert "Patrocinado" in client.get("/anunciar").text
        # cartão «Queres a tua loja aqui?» quando há lugares livres (1 patrocinador < 3 lugares)
        assert "Queres a tua loja aqui?" in home and "/anunciar?onde=inicio" in home
        assert "/anunciar?onde=loja%3Alidl" in client.get("/loja/lidl").text
        # pedido para anunciar: guardado e visível no admin; sem consentimento ou com spam não guarda
        r = client.post("/anunciar", data={"negocio": "Peixaria Ana", "contacto": "@peixaria.ana", "localidade": "Braga",
                                           "pacote": "loja:lidl", "mensagem": "1 mês", "aceito": "1"}, follow_redirects=False)
        assert r.status_code == 303 and "enviado=1" in r.headers["location"]
        assert "Pedido recebido" in client.get("/anunciar?enviado=1").text
        client.post("/anunciar", data={"negocio": "Sem consentimento", "contacto": "912345678"})
        client.post("/anunciar", data={"negocio": "Spam", "contacto": "spam@x.pt", "aceito": "1", "website": "x"})
        reqs = sponsors.requests_list()
        assert [q["negocio"] for q in reqs] == ["Peixaria Ana"] and reqs[0]["pacote_nome"] == "Destaque no separador Lidl"
        adm = client.post("/admin/patrocinios", data={"token": "segredo"}).text
        assert "Peixaria Ana" in adm and "@peixaria.ana" in adm
        assert 'href="/apoiar"' in client.get("/termos").text  # rodapé
        assert "Destaques patrocinados" in client.get("/termos").text


def test_static_build(tmp_path, monkeypatch):
    """O site estático (GitHub Pages) tem todas as páginas e esconde o que precisa de servidor."""
    from app import config, static_build
    db.set_connection(db.connect(":memory:"))
    pid = repo.upsert(ProductItem(store="lidl", url="https://www.lidl.pt/p/x/p1", name="Azeite Virgem", price=5.0,
                                  old_price=7.0, category="Mercearia"))
    deals.recompute([pid])
    monkeypatch.setattr(config, "SPONSORS_FILE", str(tmp_path / "nenhum.json"))
    monkeypatch.setattr(config, "PUBLIC_BASE_URL", "https://promobot.store")
    try:
        static_build.build(tmp_path / "site")
    finally:
        config.STATIC_SITE = False
    site = tmp_path / "site"
    for f in ["index.html", "loja/lidl/index.html", f"produto/{pid}/index.html", "pesquisa/index.html",
              "favoritos/index.html", "carrinho/index.html", "anunciar/index.html", "termos/index.html",
              "dados/produtos.json", "manifest.webmanifest", "sw.js", "404.html", "static/style.css",
              "static/pb.js", "sitemap.xml", "robots.txt"]:
        assert (site / f).exists(), f
    assert (site / "CNAME").read_text().strip() == "promobot.store"
    home = (site / "index.html").read_text()
    assert "Azeite Virgem" in home and 'href="/seguir"' not in home and "Queres a tua loja aqui?" in home
    anunciar = (site / "anunciar/index.html").read_text()
    assert "mailto:geral01@techpointbraga.pt?subject=" in anunciar and "req-form" not in anunciar
    assert "GitHub Pages" in (site / "privacidade/index.html").read_text()
    assert "Página não encontrada" in (site / "404.html").read_text()
