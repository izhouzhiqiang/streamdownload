import hashlib
import re
import time
from urllib.parse import parse_qs, urlencode, urlparse

from streamdownload.errors import RemoteApiError, StreamDownloadError
from streamdownload.http import DEFAULT_HEADERS, UrllibHttpClient
from streamdownload.models import MediaInfo, MediaStream


_BVID_PATTERN = re.compile(r"\b(BV[0-9A-Za-z]+)\b", re.IGNORECASE)
_AV_PATTERN = re.compile(r"\bav(\d+)\b", re.IGNORECASE)
_QUALITY = {"best": 80, "1080p": 80, "720p": 64, "480p": 32, "360p": 16}


class BilibiliProvider:
    name = "bilibili"

    def __init__(self, http_client=None):
        self.http = http_client or UrllibHttpClient()

    def can_handle(self, url: str) -> bool:
        lowered = url.lower()
        return "bilibili.com/video/" in lowered or "b23.tv/" in lowered or bool(_BVID_PATTERN.search(url)) or bool(_AV_PATTERN.search(url))

    def extract(self, url: str, quality: str = "best") -> MediaInfo:
        webpage_url = self._resolve_url(url)
        identifier_name, identifier = self._parse_identifier(webpage_url)
        view_query = urlencode({identifier_name: identifier})
        view_url = f"https://api.bilibili.com/x/web-interface/view?{view_query}"
        view = self.http.get_json(view_url, headers=self._api_headers(webpage_url))
        self._check_api_response(view, "读取视频信息")
        data = view["data"]

        page_number = self._page_number(webpage_url)
        page = next((item for item in data.get("pages", []) if item.get("page") == page_number), None)
        cid = (page or data).get("cid")
        if not cid:
            raise StreamDownloadError("Bilibili 返回的视频没有可用 cid")

        qn = self._quality_code(quality)
        play_identifier_name = "bvid" if data.get("bvid") else identifier_name
        play_identifier = data.get("bvid") or identifier
        play_params = {play_identifier_name: play_identifier, "cid": cid, "qn": qn, "fnval": 0, "fourk": 1}
        play = self._request_legacy_playurl(play_params, webpage_url)
        play_data = play.get("data") or {}
        durls = play_data.get("durl") or []
        if not durls:
            play = self._request_wbi_playurl(play_params, webpage_url)
            self._check_api_response(play, "读取播放地址")
            play_data = play.get("data") or {}
            durls = play_data.get("durl") or []
        if not durls:
            raise StreamDownloadError("Bilibili 没有返回兼容 MP4 的播放地址，可能需要 DASH/FFmpeg 支持")

        streams = [
            MediaStream(
                url=item["url"],
                container="mp4" if "mp4" in str(play_data.get("format", "")) else "flv",
                quality=play_data.get("quality"),
                size_bytes=item.get("size"),
                segment_index=item.get("order", index),
            )
            for index, item in enumerate(durls, 1)
            if item.get("url")
        ]
        if not streams:
            raise StreamDownloadError("Bilibili 返回的播放地址为空")

        return MediaInfo(
            platform=self.name,
            id=data.get("bvid") or f"av{data.get('aid')}",
            title=data.get("title") or identifier,
            duration_seconds=data.get("duration"),
            streams=streams,
            webpage_url=webpage_url,
        )

    def _resolve_url(self, url: str) -> str:
        if "b23.tv/" not in url.lower():
            return url
        resolver = getattr(self.http, "resolve", None)
        if resolver is None:
            raise StreamDownloadError("当前 HTTP 客户端不支持解析 b23.tv 短链接")
        return resolver(url, headers=DEFAULT_HEADERS)

    @staticmethod
    def _parse_identifier(url: str) -> tuple[str, str]:
        bvid = _BVID_PATTERN.search(url)
        if bvid:
            return "bvid", bvid.group(1)
        avid = _AV_PATTERN.search(url)
        if avid:
            return "aid", avid.group(1)
        raise StreamDownloadError("无法从 URL 中识别 Bilibili BV 或 AV 标识")

    def _request_legacy_playurl(self, params: dict, webpage_url: str) -> dict:
        play_url = "https://api.bilibili.com/x/player/playurl?" + urlencode(params)
        try:
            payload = self.http.get_json(play_url, headers=self._api_headers(webpage_url))
            self._check_api_response(payload, "读取播放地址")
            return payload
        except RemoteApiError:
            return {"code": 0, "data": {}}

    def _request_wbi_playurl(self, params: dict, webpage_url: str) -> dict:
        nav_url = "https://api.bilibili.com/x/web-interface/nav"
        nav = self.http.get_json(nav_url, headers=self._api_headers(webpage_url))
        nav_data = nav.get("data") or {}
        wbi_img = nav_data.get("wbi_img") or {}
        if not wbi_img.get("img_url") or not wbi_img.get("sub_url"):
            self._check_api_response(nav, "读取 WBI 密钥")
            raise StreamDownloadError("Bilibili 没有返回 WBI 密钥")

        signed_params = {**params, "wts": int(time.time())}
        unsigned_query = urlencode({key: _sanitize_wbi_value(value) for key, value in sorted(signed_params.items())})
        mixin_key = _mixin_key(wbi_img["img_url"], wbi_img["sub_url"])
        signed_params["w_rid"] = hashlib.md5((unsigned_query + mixin_key).encode("utf-8")).hexdigest()
        play_url = "https://api.bilibili.com/x/player/wbi/playurl?" + urlencode(signed_params)
        return self.http.get_json(play_url, headers=self._api_headers(webpage_url))

    @staticmethod
    def _page_number(url: str) -> int:
        value = parse_qs(urlparse(url).query).get("p", ["1"])[0]
        try:
            return max(1, int(value))
        except ValueError:
            return 1

    @staticmethod
    def _quality_code(quality: str) -> int:
        if quality.isdigit():
            return int(quality)
        normalized = quality.lower()
        if normalized not in _QUALITY:
            raise StreamDownloadError(f"不支持的 Bilibili 清晰度: {quality}")
        return _QUALITY[normalized]

    @staticmethod
    def _api_headers(webpage_url: str) -> dict[str, str]:
        return {**DEFAULT_HEADERS, "Referer": webpage_url}

    @staticmethod
    def _check_api_response(payload: dict, action: str) -> None:
        if payload.get("code") != 0:
            raise RemoteApiError(f"{action}失败: {payload.get('message', '未知错误')} ({payload.get('code')})")


_WBI_MIXIN_KEY_TABLE = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52]


def _mixin_key(img_url: str, sub_url: str) -> str:
    source = "".join(url.rsplit("/", 1)[-1].split(".")[0] for url in (img_url, sub_url))
    return "".join(source[index] for index in _WBI_MIXIN_KEY_TABLE)[:32]


def _sanitize_wbi_value(value) -> str:
    return re.sub(r"[!'()*]", "", str(value))
