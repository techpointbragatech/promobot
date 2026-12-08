"""Cabaz da semana: o mesmo cesto de produtos básicos, quanto custa em cada supermercado.

Para cada produto do cesto, o robô escolhe em cada loja a opção mais barata pelo preço por kg / L / unidade
(assim um pack de 6 litros compara-se com um litro avulso) e soma o custo da quantidade de referência.
Só entram no total os produtos que existem em todas as lojas comparadas, para a comparação ser justa.
O Lidl e o Aldi ficam de fora: no site só mostram as promoções, não o sortido todo.
"""
import re
from datetime import datetime, timedelta, timezone

from .compare import unit_value
from .repo import normalize

STORES = ("continente", "pingodoce", "auchan")

# (nome, padrão no nome do produto, exclusões, unidade, quantidade de referência, rótulo da quantidade)
ITEMS = [
    ("Leite meio-gordo", r"^leite (uht )?(\w+ )?meio gordo", r"chocolate|lactose|soja|aveia|po\b|bebida|proteina|calcio|vitamina", "L", 1, "1 L"),
    ("Arroz carolino", r"^arroz (\w+ )?carolino", r"bolo|doce|vapor|pronto|micro|saquinho|saqueta", "kg", 1, "1 kg"),
    ("Esparguete", r"^(massa )?esparguete", r"integral|molho|pronto|sem gluten|bio|fresc", "kg", .5, "500 g"),
    ("Azeite virgem extra", r"^azeite (\w+ ){0,3}virgem extra", r"spray|bio|aromat|com |gourmet|reserva|premium|edicao|selecao|dop", "L", .75, "75 cl"),
    ("Ovos classe M", r"^ovos .*classe m", r"bio|campo|codorniz|liquido|xl|ar livre", "un", 12, "12 ovos"),
    ("Açúcar branco", r"^acucar (\w+ )?branco", r"saqueta|stick|po\b|cubos|pacotes|doses|cana", "kg", 1, "1 kg"),
    ("Pão de forma", r"^pao de forma", r"sem gluten|proteina|bio|cereais|sementes|integral|centeio|aveia|brioche|leite", "kg", .6, "600 g"),
    ("Manteiga com sal", r"^manteiga com sal|^manteiga( \w+)?$", r"sem sal|magra|alho|ervas|amendoim", "kg", .25, "250 g"),
    ("Batata", r"^batata (branca|vermelha|para cozer)", r"frita|doce|chips|congel|palha|pre|assar|roxa|baby|nova|bio", "kg", 1, "1 kg"),
    ("Cebola", r"^cebola", r"roxa|doce|frita|crocante|po\b|aros|bio|congel|picada|desidrat", "kg", 1, "1 kg"),
    ("Atum em óleo", r"^atum (posta )?(\w+ )?em oleo", r"azeite|picante|salada|limao|pimenta", "kg", .12, "lata 120 g"),
    ("Feijão encarnado cozido", r"^feijao encarnado( cozido)?", r"seco|chili|com |molho", "kg", .54, "frasco 540 g"),
    ("Café moído", r"^cafe (\w+ )?moido", r"descafein|capsul|bio|soluvel", "kg", .25, "250 g"),
]
_COMPILED = [(n, re.compile(inc), re.compile(exc), u, q, lab) for n, inc, exc, u, q, lab in ITEMS]


def compute(conn) -> dict:
    """Devolve {'rows': [...], 'totals': {loja: €}, 'cheapest': loja, 'complete': n}."""
    rows = conn.execute("""SELECT id, store, name, price, unit_price, is_deal, discount_pct FROM products
                           WHERE price IS NOT NULL AND unit_price IS NOT NULL
                             AND last_seen > datetime('now', '-3 days')
                             AND store IN (%s)""" % ",".join("?" * len(STORES)), STORES).fetchall()
    cand = [(r, normalize(r["name"]), unit_value(r["unit_price"])) for r in rows]
    items = []
    for name, inc, exc, unit, qty, qlabel in _COMPILED:
        best = {}
        for r, n, uv in cand:
            if not uv or uv[1] != unit or not inc.search(n) or exc.search(n):
                continue
            cur = best.get(r["store"])
            if cur is None or uv[0] < cur["unit"] or (uv[0] == cur["unit"] and r["price"] < cur["p"]["price"]):
                best[r["store"]] = {"p": r, "unit": uv[0], "cost": round(uv[0] * qty, 2)}
        if not best:
            continue
        low = min(b["cost"] for b in best.values())
        for b in best.values():
            b["best"] = b["cost"] == low and len(best) > 1
        items.append({"name": name, "qty": qlabel, "unit": unit, "by_store": best,
                      "complete": all(s in best for s in STORES)})
    complete = [i for i in items if i["complete"]]
    totals = {s: round(sum(i["by_store"][s]["cost"] for i in complete), 2) for s in STORES} if complete else {}
    cheapest = min(totals, key=totals.get) if totals else None
    return {"rows": items, "totals": totals, "cheapest": cheapest, "complete": len(complete), "stores": STORES}


def week_key(d: datetime | None = None) -> str:
    """Segunda-feira da semana, ex.: '2026-12-07'."""
    d = (d or datetime.now(timezone.utc)).date()
    return (d - timedelta(days=d.weekday())).isoformat()


def record(conn) -> None:
    """Guarda o total da semana (o último valor da semana fica)."""
    conn.execute("""CREATE TABLE IF NOT EXISTS basket_history (
                        week TEXT NOT NULL, store TEXT NOT NULL, total REAL NOT NULL, items INTEGER NOT NULL,
                        PRIMARY KEY (week, store))""")
    data = compute(conn)
    for s, t in data["totals"].items():
        conn.execute("INSERT OR REPLACE INTO basket_history VALUES (?,?,?,?)", (week_key(), s, t, data["complete"]))
    conn.commit()


def history(conn, weeks: int = 8) -> list[dict]:
    """[{'week': '2026-12-07', 'totals': {loja: €}, 'items': n}, ...] da mais recente para a mais antiga."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='basket_history'").fetchone():
        return []
    out: dict[str, dict] = {}
    for r in conn.execute("SELECT * FROM basket_history ORDER BY week DESC"):
        w = out.setdefault(r["week"], {"week": r["week"], "totals": {}, "items": r["items"]})
        w["totals"][r["store"]] = r["total"]
    return list(out.values())[:weeks]
