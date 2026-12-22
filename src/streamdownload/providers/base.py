from typing import Protocol

from streamdownload.models import MediaInfo


class Provider(Protocol):
    name: str

    def can_handle(self, url: str) -> bool: ...

    def extract(self, url: str, quality: str = "best") -> MediaInfo: ...
