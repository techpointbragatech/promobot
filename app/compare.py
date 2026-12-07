"""Comparar o mesmo produto entre lojas e calcular o preço por kg / litro / unidade.

Cada loja escreve o nome e o preço unitário à sua maneira («5,32 €/Kg», «kg = 11,98 €», «1 L = 0,40 €»...).
Aqui tudo passa a um número em €/kg, €/L ou €/un, e os nomes são comparados por palavras (com peso maior
para as palavras raras, como a marca), para encontrar o produto mais parecido em cada uma das outras lojas.
"""
import math
import re
from collections import defaultdict

from .repo import normalize

_NUM = r"(\d+(?:[.,]\d+)?)"
_UNITS = {"kg": ("kg", 1), "kilo": ("kg", 1), "g": ("kg", 1000), "gr": ("kg", 1000),
          "l": ("L", 1), "lt": ("L", 1), "litro": ("L", 1), "ml": ("L", 1000), "cl": ("L", 100),
          "un": ("un", 1), "unid": ("un", 1), "unidade": ("un", 1), "uni": ("un", 1)}


def _f(s: str) -> float:
    return float(s.replace(",", "."))


def unit_value(text: str | None) -> tuple[float, str] | None:
    """'5,32 €/Kg' -> (5.32, 'kg') ; '1 L = 0,40 €' -> (0.4, 'L') ; '100 g = 1,20 €' -> (12.0, 'kg')."""
    if not text:
        return None
    t = normalize(text).replace("\xa0", " ").strip()
    # «5,32 €/kg», «5,98€/un», «2,73 €/lt»
    m = re.search(_NUM + r"\s*(?:€|eur)\s*/\s*([a-z]+)", t)
    if m:
        qty, unit = 1.0, m.group(2)
        price = _f(m.group(1))
    else:
        # «kg = 11,98 €», «1 kg = 3,56 €», «100 g = 1,20 €»
        m = re.search(r"(?:" + _NUM + r"\s*)?([a-z]+)\s*=\s*" + _NUM + r"\s*(?:€|eur)", t)
        if not m:
            return None
        qty = _f(m.group(1)) if m.group(1) else 1.0
        unit, price = m.group(2), _f(m.group(3))
    base = _UNITS.get(unit)
    if not base or qty <= 0 or price <= 0:
        return None
    name, factor = base
    return round(price / qty * factor, 2), name


# ---------------- produtos parecidos ----------------

_STOP = set("""de do da dos das com sem para por e em a o as os ao à na no nas nos ou the and of
pack emb embalagem un unid unidade x cx caixa garrafa lata frasco saqueta""".split())
_SIZED = re.compile(r"^\d+(g|ml)$")
_SIZE = re.compile(r"^(\d+(?:[.,]\d+)?)(kg|g|gr|l|lt|ml|cl)$")


def _size_token(tok: str) -> str | None:
    """'0.33l' -> '330ml' ; '1kg' -> '1000g' (o mesmo tamanho escrito de formas diferentes)."""
    m = _SIZE.match(tok)
    if not m:
        return None
    v, u = _f(m.group(1)), m.group(2)
    if u in ("kg",):
        return f"{round(v * 1000)}g"
    if u in ("g", "gr"):
        return f"{round(v)}g"
    if u in ("l", "lt"):
        return f"{round(v * 1000)}ml"
    if u == "cl":
        return f"{round(v * 10)}ml"
    return f"{round(v)}ml"


def tokens(name: str, brand: str | None = None) -> set[str]:
    t = normalize(f"{name} {brand or ''}")
    t = re.sub(r"(\d)\s+(kg|g|gr|l|lt|ml|cl)\b", r"\1\2", t)  # «250 g» -> «250g»
    out = set()
    for w in re.findall(r"[a-z0-9.,]+", t):
        w = w.strip(".,")
        if not w or w in _STOP:
            continue
        s = _size_token(w)
        if s:
            out.add(s)
        elif len(w) > 1 and not w.isdigit():
            out.add(w[:-1] if len(w) > 4 and w.endswith("s") else w)  # «bolachas» ~ «bolacha»
    return out


class Matcher:
    """Índice de palavras de todos os produtos: encontra o mais parecido em cada outra loja."""

    MIN_SCORE = 0.62   # semelhança mínima (0 a 1) para dizer que é «o mesmo produto»
    MAX_DF = 0.03      # palavras em mais de 3 % dos produtos não servem para procurar candidatos

    def __init__(self, rows):
        self.rows = {r["id"]: r for r in rows}
        self.toks = {pid: tokens(r["name"], r["brand"]) for pid, r in self.rows.items()}
        df = defaultdict(int)
        for ts in self.toks.values():
            for w in ts:
                df[w] += 1
        n = max(len(self.toks), 1)
        self.idf = {w: math.log(1 + n / c) for w, c in df.items()}
        limit = max(50, int(n * self.MAX_DF))
        self.index = defaultdict(list)
        for pid, ts in self.toks.items():
            for w in ts:
                if df[w] <= limit:
                    self.index[w].append(pid)
        self.norm = {pid: math.sqrt(sum(self.idf[w] ** 2 for w in ts)) or 1 for pid, ts in self.toks.items()}

    def score(self, a: int, b: int) -> float:
        common = self.toks[a] & self.toks[b]
        if not common:
            return 0.0
        sa = {w for w in self.toks[a] if _SIZED.match(w)}
        sb = {w for w in self.toks[b] if _SIZED.match(w)}
        if sa and sb and not (sa & sb):
            return 0.0  # tamanhos diferentes (250 g vs 1 kg): não é o mesmo produto
        return sum(self.idf[w] ** 2 for w in common) / (self.norm[a] * self.norm[b])

    def similar(self, pid: int) -> list[tuple[int, float]]:
        """Melhor produto de cada outra loja: [(id, semelhança)], do mais barato para o mais caro."""
        me = self.rows.get(pid)
        if not me:
            return []
        seen = set()
        best: dict[str, tuple[float, int]] = {}
        for w in self.toks[pid]:
            for other in self.index.get(w, ()):
                if other in seen or other == pid:
                    continue
                seen.add(other)
                store = self.rows[other]["store"]
                if store == me["store"]:
                    continue
                s = self.score(pid, other)
                if s >= self.MIN_SCORE and (store not in best or s > best[store][0]):
                    best[store] = (s, other)
        out = [(oid, round(s, 2)) for s, oid in best.values()]
        return sorted(out, key=lambda x: self.rows[x[0]]["price"] or 0)


_cache: dict = {}


def matcher(conn) -> Matcher:
    """Um índice por estado da base de dados (refeito quando o robô dá outra volta)."""
    key = conn.execute("SELECT COUNT(*), MAX(last_seen) FROM products WHERE price IS NOT NULL").fetchone()
    key = tuple(key)
    if _cache.get("key") != key:
        rows = conn.execute("SELECT id, store, name, brand, price FROM products WHERE price IS NOT NULL").fetchall()
        _cache.update(key=key, m=Matcher(rows))
    return _cache["m"]
