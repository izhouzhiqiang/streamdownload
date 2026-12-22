from dataclasses import dataclass, field


@dataclass(frozen=True)
class MediaStream:
    url: str
    container: str = "mp4"
    quality: int | None = None
    size_bytes: int | None = None
    segment_index: int = 1


@dataclass(frozen=True)
class MediaInfo:
    platform: str
    id: str
    title: str
    duration_seconds: int | None
    streams: list[MediaStream] = field(default_factory=list)
    webpage_url: str | None = None


@dataclass(frozen=True)
class DownloadResult:
    path: str
    media: MediaInfo
