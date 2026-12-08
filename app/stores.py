from .parsers import aldi, auchan, continente, lidl, pingodoce

STORES = {m.STORE: m for m in (continente, pingodoce, auchan, lidl, aldi)}


def label(store: str) -> str:
    m = STORES.get(store)
    return m.LABEL if m else store.replace("-", " ").title()
