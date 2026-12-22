import json
import unittest

from streamdownload.core import StreamDownloader
from streamdownload.errors import StreamDownloadError
from streamdownload.providers.xiaohongshu import XiaohongshuProvider


NOTE_ID = "6411cf99000000001300b6d9"
PAGE_URL = f"https://www.xiaohongshu.com/explore/{NOTE_ID}"


def page_html(note):
    state = {"note": {"noteDetailMap": {NOTE_ID: {"note": note}}}}
    return f"<html><script>window.__INITIAL_STATE__ = {json.dumps(state, ensure_ascii=False)};</script></html>"


class FakeHttpClient:
    def __init__(self, html_by_url=None, resolved_url=None):
        self.html_by_url = html_by_url or {}
        self.resolved_url = resolved_url
        self.requests = []

    def get_text(self, url, headers=None):
        self.requests.append(("text", url, headers))
        return self.html_by_url[url]

    def resolve(self, url, headers=None):
        self.requests.append(("resolve", url, headers))
        return self.resolved_url


class XiaohongshuProviderTests(unittest.TestCase):
    def test_default_downloader_registers_xiaohongshu_provider(self):
        downloader = StreamDownloader()

        self.assertIn("xiaohongshu", [provider.name for provider in downloader.providers])

    def test_recognizes_long_and_short_links(self):
        provider = XiaohongshuProvider(FakeHttpClient())

        self.assertTrue(provider.can_handle(PAGE_URL))
        self.assertTrue(provider.can_handle(f"https://www.xiaohongshu.com/discovery/item/{NOTE_ID}?xsec_token=test"))
        self.assertTrue(provider.can_handle("https://xhslink.com/a/abc123"))
        self.assertFalse(provider.can_handle("https://example.com/video/1"))

    def test_extracts_mp4_stream_from_initial_state(self):
        note = {
            "title": "咖啡日常",
            "desc": "今天喝咖啡",
            "video": {
                "media": {
                    "stream": [
                        {
                            "masterUrl": "https://sns-video.xhscdn.com/high.mp4",
                            "backupUrls": ["https://sns-video.xhscdn.com/high-backup.mp4"],
                            "height": 1080,
                            "width": 1920,
                            "duration": 12500,
                            "size": 123456,
                        },
                        {
                            "masterUrl": "https://sns-video.xhscdn.com/low.mp4",
                            "height": 480,
                        },
                    ]
                }
            },
        }
        client = FakeHttpClient({PAGE_URL: page_html(note)})

        info = XiaohongshuProvider(client).extract(PAGE_URL)

        self.assertEqual(info.platform, "xiaohongshu")
        self.assertEqual(info.id, NOTE_ID)
        self.assertEqual(info.title, "咖啡日常")
        self.assertEqual(info.duration_seconds, 13)
        self.assertEqual(info.streams[0].url, "https://sns-video.xhscdn.com/high.mp4")
        self.assertEqual(info.streams[0].quality, 1080)
        self.assertEqual(info.streams[0].container, "mp4")
        self.assertEqual(info.streams[0].size_bytes, 123456)
        self.assertEqual(info.webpage_url, PAGE_URL)
        self.assertEqual(len(info.streams), 3)

        selected = XiaohongshuProvider(client).extract(PAGE_URL, quality="480p")
        self.assertEqual([stream.quality for stream in selected.streams], [480])

    def test_resolves_short_link_before_extracting(self):
        note = {"title": "短链视频", "video": {"media": {"stream": [{"masterUrl": "https://cdn.test/video.mp4"}]}}}
        resolved = PAGE_URL + "?xsec_token=test"
        client = FakeHttpClient({resolved: page_html(note)}, resolved_url=resolved)

        info = XiaohongshuProvider(client).extract("https://xhslink.com/a/abc123")

        self.assertEqual(info.id, NOTE_ID)
        self.assertEqual(info.webpage_url, resolved)
        self.assertEqual(client.requests[0][0], "resolve")

    def test_raises_clear_error_when_note_has_no_video(self):
        client = FakeHttpClient({PAGE_URL: page_html({"title": "图文笔记"})})

        with self.assertRaisesRegex(StreamDownloadError, "没有可下载的视频流"):
            XiaohongshuProvider(client).extract(PAGE_URL)


if __name__ == "__main__":
    unittest.main()
