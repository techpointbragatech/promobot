"""Leitor de robots.txt com suporte a wildcards (* e $), que o urllib.robotparser não suporta."""
import re
from urllib.parse import urlsplit


class Robots:
    def __init__(self, text: str, agent: str = "*"):
        self.rules: list[tuple[bool, re.Pattern, int]] = []
        groups: dict[str, list[tuple[bool, str]]] = {}
        current: list[str] = []
        last_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            key, value = key.strip().lower(), value.strip()
            if key == "user-agent":
                if not last_was_agent:
                    current = []
                current.append(value.lower())
                groups.setdefault(value.lower(), [])
                last_was_agent = True
            elif key in ("allow", "disallow"):
                last_was_agent = False
                for a in current:
                    if value:  # "Disallow:" vazio = tudo permitido
                        groups[a].append((key == "allow", value))
            else:
                last_was_agent = False
        chosen = groups.get(agent.lower()) or groups.get("*", [])
        for allow, path in chosen:
            self.rules.append((allow, self._compile(path), len(path)))

    @staticmethod
    def _compile(path: str) -> re.Pattern:
        anchored = path.endswith("$")
        if anchored:
            path = path[:-1]
        pattern = "".join(".*" if ch == "*" else re.escape(ch) for ch in path)
        if not pattern.startswith("/") and not pattern.startswith(".*"):
            pattern = ".*" + pattern  # regras tipo "*q=*" já começam com wildcard
        return re.compile("^" + pattern + ("$" if anchored else ""))

    def allowed(self, url: str) -> bool:
        parts = urlsplit(url)
        target = (parts.path or "/") + (("?" + parts.query) if parts.query else "")
        best: tuple[int, bool] | None = None
        for allow, rx, length in self.rules:
            if rx.match(target):
                # regra mais específica (mais longa) ganha; em empate, Allow ganha
                if best is None or length > best[0] or (length == best[0] and allow):
                    best = (length, allow)
        return True if best is None else best[1]
