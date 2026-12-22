import re
from pathlib import Path

from streamdownload.errors import DownloadError, UnsupportedPlatformError
from streamdownload.http import DEFAULT_HEADERS, UrllibHttpClient
from streamdownload.models import DownloadResult, MediaInfo, MediaStream
from streamdownload.providers.bilibili import BilibiliProvider
from streamdownload.providers.xiaohongshu import XiaohongshuProvider


class StreamDownloader:
    def __init__(self, providers=None, http_client=None):
        self.http = http_client or UrllibHttpClient()
        self.providers = providers or [BilibiliProvider(self.http), XiaohongshuProvider(self.http)]

    def inspect(self, url: str, platform: str | None = None, quality: str = "best") -> MediaInfo:
        provider = self._provider_for(url, platform)
        return provider.extract(url, quality=quality)

    def download(
        self,
        url: str,
        output: str | Path | None = None,
        output_dir: str | Path = ".",
        platform: str | None = None,
        quality: str = "best",
    ) -> Path:
        media = self.inspect(url, platform=platform, quality=quality)
        streams = self._select_streams(media.streams)
        if not streams:
            raise DownloadError("没有可下载的媒体流")

        target = self._target_path(media, output, output_dir, streams[0].container)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            with target.open("wb") as destination:
                for stream in streams:
                    self._copy_stream(stream, destination, media.webpage_url)
        except Exception:
            target.unlink(missing_ok=True)
            raise
        return target

    @staticmethod
    def _select_streams(streams: list[MediaStream]) -> list[MediaStream]:
        if not streams:
            return []
        quality = max((stream.quality or 0) for stream in streams)
        return sorted((stream for stream in streams if (stream.quality or 0) == quality), key=lambda item: item.segment_index)

    def _copy_stream(self, stream: MediaStream, destination, webpage_url: str | None):
        headers = {**DEFAULT_HEADERS}
        if webpage_url:
            headers["Referer"] = webpage_url
        with self.http.get_stream(stream.url, headers=headers) as response:
            if getattr(response, "status", 200) >= 400:
                raise DownloadError(f"下载媒体流失败，HTTP {response.status}")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                destination.write(chunk)

    @staticmethod
    def _target_path(media: MediaInfo, output, output_dir, container: str) -> Path:
        if output is not None:
            path = Path(output)
            if path.suffix:
                return path
            return path.with_suffix(f".{container}")
        return Path(output_dir) / f"{_safe_filename(media.title)}.{container}"

    def _provider_for(self, url: str, platform: str | None):
        if platform:
            for provider in self.providers:
                if provider.name.lower() == platform.lower():
                    return provider
            raise UnsupportedPlatformError(f"未注册平台: {platform}")
        for provider in self.providers:
            if provider.can_handle(url):
                return provider
        raise UnsupportedPlatformError(f"无法识别 URL 对应的平台: {url}")


def _safe_filename(title: str) -> str:
    cleaned = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", title).strip().strip(".")
    return (cleaned or "video")[:180]
