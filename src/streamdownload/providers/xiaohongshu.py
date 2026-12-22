import html
import json
import re
from urllib.parse import unquote, urlparse

from streamdownload.errors import StreamDownloadError
from streamdownload.http import DEFAULT_HEADERS, UrllibHttpClient
from streamdownload.models import MediaInfo, MediaStream


_LONG_URL_PATTERN = re.compile(
    r"^https?://(?:www\.)?xiaohongshu\.com/(?:explore|discovery/item)/(?P<id>[0-9a-f]+)(?:[/?#]|$)",
    re.IGNORECASE,
)
_SHORT_HOSTS = {"xhslink.com", "www.xhslink.com"}
_INITIAL_STATE_PATTERN = re.compile(r"window\.__INITIAL_STATE__\s*=")


class XiaohongshuProvider:
    name = "xiaohongshu"

    def __init__(self, http_client=None):
        self.http = http_client or UrllibHttpClient()

    def can_handle(self, url: str) -> bool:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        return bool(_LONG_URL_PATTERN.match(url)) or host in _SHORT_HOSTS

    def extract(self, url: str, quality: str = "best") -> MediaInfo:
        webpage_url = self._resolve_url(url)
        note_id = self._parse_note_id(webpage_url)
        webpage = self.http.get_text(webpage_url, headers=self._page_headers())
        state = _parse_initial_state(webpage)
        note = _find_note(state, note_id)
        if not note:
            raise StreamDownloadError(
                "小红书页面没有返回笔记数据，可能需要有效的 xsec_token、登录态，或笔记已不可访问"
            )

        streams = self._extract_streams(note)
        if not streams:
            origin_key = _nested_value(note, "video", "consumer", "originVideoKey")
            if isinstance(origin_key, str) and origin_key:
                streams = [
                    MediaStream(
                        url=f"https://sns-video-bd.xhscdn.com/{origin_key}",
                        container="mp4",
                        quality=1,
                    )
                ]
        if not streams:
            raise StreamDownloadError("小红书笔记没有可下载的视频流，可能是图文笔记或视频地址已失效")
        streams = _filter_quality(streams, quality)

        title = note.get("title") if isinstance(note.get("title"), str) else None
        title = title or _meta_content(webpage, "og:title") or note_id
        duration = _duration_seconds(note, streams)
        return MediaInfo(
            platform=self.name,
            id=note_id,
            title=title,
            duration_seconds=duration,
            streams=streams,
            webpage_url=webpage_url,
        )

    def _resolve_url(self, url: str) -> str:
        parsed = urlparse(url)
        if (parsed.hostname or "").lower() not in _SHORT_HOSTS:
            return url
        resolver = getattr(self.http, "resolve", None)
        if resolver is None:
            raise StreamDownloadError("当前 HTTP 客户端不支持解析小红书短链接")
        resolved = resolver(url, headers=DEFAULT_HEADERS)
        if not resolved:
            raise StreamDownloadError("小红书短链接没有解析到目标页面")
        return resolved

    @staticmethod
    def _parse_note_id(url: str) -> str:
        match = _LONG_URL_PATTERN.match(url)
        if not match:
            raise StreamDownloadError("无法从 URL 中识别小红书笔记 ID，请使用 explore 或 discovery/item 链接")
        return match.group("id")

    @staticmethod
    def _page_headers() -> dict[str, str]:
        return {
            **DEFAULT_HEADERS,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }

    @staticmethod
    def _extract_streams(note: dict) -> list[MediaStream]:
        stream_root = _nested_value(note, "video", "media", "stream")
        streams: list[MediaStream] = []
        seen: set[str] = set()
        for entry in _iter_stream_entries(stream_root):
            quality = _integer(entry.get("height")) or _quality_type(entry.get("qualityType"))
            size_bytes = _integer(entry.get("size"))
            for stream_url in _entry_urls(entry):
                if stream_url in seen:
                    continue
                seen.add(stream_url)
                streams.append(
                    MediaStream(
                        url=stream_url,
                        container=_container_from_url(stream_url),
                        quality=quality,
                        size_bytes=size_bytes,
                    )
                )
        return streams


def _parse_initial_state(webpage: str) -> dict:
    match = _INITIAL_STATE_PATTERN.search(webpage)
    if not match:
        raise StreamDownloadError("小红书页面没有找到 __INITIAL_STATE__，可能需要登录或页面结构已变化")
    start = match.end()
    while start < len(webpage) and webpage[start].isspace():
        start += 1
    if start >= len(webpage) or webpage[start] != "{":
        raise StreamDownloadError("小红书 __INITIAL_STATE__ 格式无法解析")
    raw = _balanced_object(webpage, start)
    for candidate in (raw, html.unescape(raw)):
        try:
            state = json.loads(candidate)
        except json.JSONDecodeError:
            normalized = re.sub(r"\b(?:undefined|NaN)\b", "null", candidate)
            try:
                state = json.loads(normalized)
            except json.JSONDecodeError:
                continue
        if isinstance(state, dict):
            return state
    raise StreamDownloadError("小红书 __INITIAL_STATE__ 不是有效 JSON")


def _balanced_object(text: str, start: int) -> str:
    depth = 0
    quote = None
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in ('"', "'"):
            quote = char
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    raise StreamDownloadError("小红书 __INITIAL_STATE__ 缺少结束括号")


def _find_note(state: dict, note_id: str) -> dict | None:
    note_detail_map = _nested_value(state, "note", "noteDetailMap")
    if not isinstance(note_detail_map, dict):
        return None
    item = note_detail_map.get(note_id)
    if not isinstance(item, dict):
        return None
    note = item.get("note")
    return note if isinstance(note, dict) else None


def _nested_value(value, *keys):
    current = value
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _iter_stream_entries(value):
    if isinstance(value, dict):
        if any(key in value for key in ("masterUrl", "backupUrls", "url")):
            yield value
            return
        for child in value.values():
            yield from _iter_stream_entries(child)
    elif isinstance(value, list):
        for child in value:
            yield from _iter_stream_entries(child)


def _entry_urls(entry: dict) -> list[str]:
    values = [entry.get("masterUrl"), entry.get("url")]
    backups = entry.get("backupUrls")
    if isinstance(backups, str):
        values.append(backups)
    elif isinstance(backups, list):
        values.extend(backups)
    return [
        unquote(value)
        for value in values
        if isinstance(value, str) and value.startswith(("http://", "https://"))
    ]


def _integer(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _quality_type(value) -> int | None:
    if not isinstance(value, str):
        return None
    normalized = value.lower()
    for marker, quality in (("原画", 2160), ("超清", 1080), ("高清", 1080), ("高", 720), ("标清", 480), ("流畅", 360)):
        if marker in normalized:
            return quality
    return None


def _filter_quality(streams: list[MediaStream], quality: str) -> list[MediaStream]:
    if quality.lower() == "best":
        return streams
    if quality.lower().endswith("p"):
        quality = quality[:-1]
    target = _integer(quality)
    if target is None:
        raise StreamDownloadError(f"不支持的小红书清晰度: {quality}")
    known = [stream.quality for stream in streams if stream.quality is not None]
    if not known:
        return streams
    eligible = [value for value in known if value <= target]
    selected = max(eligible) if eligible else min(known)
    return [stream for stream in streams if stream.quality == selected]


def _container_from_url(url: str) -> str:
    path = urlparse(url).path.lower()
    if path.endswith(".webm"):
        return "webm"
    if path.endswith(".mov"):
        return "mov"
    return "mp4"


def _duration_seconds(note: dict, streams: list[MediaStream]) -> int | None:
    raw_duration = _nested_value(note, "video", "capa", "duration")
    if raw_duration is None:
        raw_duration = _nested_value(note, "video", "duration")
    if raw_duration is None:
        raw_duration = _nested_value(note, "duration")
    if raw_duration is None:
        stream_root = _nested_value(note, "video", "media", "stream")
        for entry in _iter_stream_entries(stream_root):
            if entry.get("duration") is not None:
                raw_duration = entry.get("duration")
                break
    duration = _integer(raw_duration)
    if duration is None:
        return None
    if duration > 1000:
        duration = (duration + 999) // 1000
    return duration


def _meta_content(webpage: str, property_name: str) -> str | None:
    tag_pattern = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
    attribute_pattern = re.compile(r"([\w:-]+)\s*=\s*([\"'])(.*?)\2", re.IGNORECASE | re.DOTALL)
    for tag in tag_pattern.findall(webpage):
        attributes = {name.lower(): html.unescape(value) for name, _, value in attribute_pattern.findall(tag)}
        if attributes.get("property", "").lower() == property_name.lower() or attributes.get("name", "").lower() == property_name.lower():
            return attributes.get("content")
    return None
