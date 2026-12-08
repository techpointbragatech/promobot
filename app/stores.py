from .parsers import aldi, auchan, continente, lidl, pingodoce, radiopopular

STORES = {m.STORE: m for m in (continente, pingodoce, auchan, lidl, aldi, radiopopular)}


def section(store: str) -> str:
    """«super» (supermercados) ou «tech» (eletrodomésticos e tecnologia, em /tecnologia)."""
    return getattr(STORES.get(store), "SECTION", "super")


def in_section(sec: str) -> list[str]:
    return [k for k in STORES if section(k) == sec]


def label(store: str) -> str:
    m = STORES.get(store)
    return m.LABEL if m else store.replace("-", " ").title()
