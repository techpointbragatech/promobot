"""Cliente HTTP "educado": respeita robots.txt, faz pausas entre pedidos e tenta de novo com calma."""
import logging
import threading
import time
from urllib.parse import urlsplit

import httpx

from . import config
from .robots import Robots

log = logging.getLogger("promobot.fetch")


class BlockedByRobots(Exception):
    pass


class Fetcher:
    def __init__(self, delay: float | None = None):
        self.delay = config.REQUEST_DELAY_SECONDS if delay is None else delay
        self.client = httpx.Client(
            headers={
                "User-Agent": config.USER_AGENT,
                "Accept-Language": "pt-PT,pt;q=0.9",
                "Accept": "text/html,application/xhtml+xml",
            },
            follow_redirects=True,
            timeout=30,
        )
        self._robots: dict[str, Robots] = {}
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self.requests = 0
        self.last_status: int | None = None

    def robots_for(self, url: str) -> Robots:
        host = urlsplit(url).netloc
        if host not in self._robots:
            try:
                r = self.client.get(f"https://{host}/robots.txt")
                text = r.text if r.status_code == 200 else ""
            except httpx.HTTPError:
                text = ""
            self._robots[host] = Robots(text)
        return self._robots[host]

    def allowed(self, url: str) -> bool:
        return self.robots_for(url).allowed(url)

    def _wait(self, host: str) -> None:
        with self._lock:
            last = self._last.get(host, 0)
            now = time.monotonic()
            sleep_for = last + self.delay - now
            self._last[host] = max(now, last + self.delay)
        if sleep_for > 0:
            time.sleep(sleep_for)

    def get(self, url: str) -> str | None:
        if not self.allowed(url):
            raise BlockedByRobots(url)
        host = urlsplit(url).netloc
        for attempt in range(3):
            self._wait(host)
            try:
                r = self.client.get(url)
                self.requests += 1
                self.last_status = r.status_code
            except httpx.HTTPError as e:
                self.last_status = None
                log.warning("erro de rede em %s: %s", url, e)
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code == 200:
                return r.text
            if r.status_code in (429, 503):
                wait = 30 * (attempt + 1)
                log.warning("%s pediu para abrandar (%s); a aguardar %ss", host, r.status_code, wait)
                time.sleep(wait)
                continue
            log.info("HTTP %s em %s", r.status_code, url)
            return None
        return None

    def close(self) -> None:
        self.client.close()
