import json
from urllib.request import Request, urlopen


DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/131 Safari/537.36",
    "Accept": "*/*",
}


class UrllibHttpClient:
    def __init__(self, timeout: int = 30, headers: dict[str, str] | None = None):
        self.timeout = timeout
        self.default_headers = headers or {}

    def _request(self, url: str, headers: dict[str, str] | None = None):
        merged = {**DEFAULT_HEADERS, **self.default_headers, **(headers or {})}
        return Request(url, headers=merged)

    def get_text(self, url: str, headers: dict[str, str] | None = None) -> str:
        with urlopen(self._request(url, headers), timeout=self.timeout) as response:
            return response.read().decode("utf-8", "replace")

    def get_json(self, url: str, headers: dict[str, str] | None = None):
        with urlopen(self._request(url, headers), timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def get_stream(self, url: str, headers: dict[str, str] | None = None):
        return urlopen(self._request(url, headers), timeout=self.timeout)

    def resolve(self, url: str, headers: dict[str, str] | None = None) -> str:
        with urlopen(self._request(url, headers), timeout=self.timeout) as response:
            return response.geturl()
