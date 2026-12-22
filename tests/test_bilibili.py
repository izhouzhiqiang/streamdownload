import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlparse

from streamdownload.providers.bilibili import BilibiliProvider


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200):
        self.body = body
        self.status = status
        self.offset = 0

    def read(self, size=-1):
        if size == -1:
            chunk = self.body[self.offset:]
            self.offset = len(self.body)
            return chunk
        chunk = self.body[self.offset:self.offset + size]
        self.offset += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeHttpClient:
    def __init__(self, responses):
        self.responses = responses
        self.requests = []

    def get_json(self, url, headers=None):
        self.requests.append(("json", url, headers))
        return self.responses[url]

    def get_stream(self, url, headers=None):
        self.requests.append(("stream", url, headers))
        return FakeResponse(b"fake-video")


class BilibiliProviderTests(unittest.TestCase):
    def test_extracts_video_metadata_and_progressive_stream(self):
        view_url = "https://api.bilibili.com/x/web-interface/view?bvid=BV1Test000001"
        play_url = "https://api.bilibili.com/x/player/playurl?bvid=BV1Test000001&cid=99&qn=32&fnval=0&fourk=1"
        client = FakeHttpClient(
            {
                view_url: {
                    "code": 0,
                    "data": {
                        "bvid": "BV1Test000001",
                        "title": "测试视频",
                        "duration": 12,
                        "cid": 99,
                        "pages": [{"page": 1, "part": "", "cid": 99}],
                    },
                },
                play_url: {
                    "code": 0,
                    "data": {
                        "quality": 32,
                        "format": "mp4",
                        "timelength": 12000,
                        "durl": [{"order": 1, "length": 12000, "size": 10, "url": "https://cdn.test/video.mp4"}],
                    },
                },
            }
        )

        info = BilibiliProvider(client).extract("https://www.bilibili.com/video/BV1Test000001", quality="480p")

        self.assertEqual(info.title, "测试视频")
        self.assertEqual(info.platform, "bilibili")
        self.assertEqual(info.duration_seconds, 12)
        self.assertEqual(len(info.streams), 1)
        self.assertEqual(info.streams[0].url, "https://cdn.test/video.mp4")
        self.assertEqual(info.streams[0].container, "mp4")

    def test_accepts_bilibili_video_and_short_link_urls(self):
        provider = BilibiliProvider(FakeHttpClient({}))

        self.assertTrue(provider.can_handle("https://www.bilibili.com/video/BV1abc123456"))
        self.assertTrue(provider.can_handle("https://www.bilibili.com/video/av123456"))
        self.assertTrue(provider.can_handle("https://b23.tv/abc123"))
        self.assertFalse(provider.can_handle("https://www.youtube.com/watch?v=abc"))

    def test_uses_bvid_returned_by_view_api_for_legacy_av_url(self):
        view_url = "https://api.bilibili.com/x/web-interface/view?aid=123"
        play_url = "https://api.bilibili.com/x/player/playurl?bvid=BV1Returned0001&cid=99&qn=16&fnval=0&fourk=1"
        client = FakeHttpClient(
            {
                view_url: {
                    "code": 0,
                    "data": {"aid": 123, "bvid": "BV1Returned0001", "title": "旧链接", "duration": 1, "cid": 99},
                },
                play_url: {
                    "code": 0,
                    "data": {"quality": 16, "format": "mp4", "durl": [{"url": "https://cdn.test/video.mp4"}]},
                },
            }
        )

        info = BilibiliProvider(client).extract("https://www.bilibili.com/video/av123", quality="360p")

        self.assertEqual(info.id, "BV1Returned0001")
        self.assertEqual(info.streams[0].url, "https://cdn.test/video.mp4")

    def test_falls_back_to_wbi_playurl_when_legacy_playurl_fails(self):
        class WbiFallbackClient(FakeHttpClient):
            def get_json(self, url, headers=None):
                self.requests.append(("json", url, headers))
                if "/x/web-interface/view?" in url:
                    return {"code": 0, "data": {"bvid": "BV1Wbi000001", "title": "WBI 视频", "duration": 2, "cid": 99}}
                if "/x/player/playurl?" in url:
                    return {"code": -400, "message": "请求错误"}
                if "/x/web-interface/nav" in url:
                    return {
                        "code": 0,
                        "data": {
                            "wbi_img": {
                                "img_url": "https://img.test/abcdefghijklmnopqrstuvwxyz0123456789.png",
                                "sub_url": "https://img.test/ZYXWVUTSRQPONMLKJIHGFEDCBA987654.png",
                            }
                        },
                    }
                if "/x/player/wbi/playurl?" in url:
                    return {"code": 0, "data": {"quality": 16, "format": "mp4", "durl": [{"url": "https://cdn.test/wbi.mp4"}]}}
                raise AssertionError(url)

        client = WbiFallbackClient({})

        info = BilibiliProvider(client).extract("https://www.bilibili.com/video/BV1Wbi000001", quality="360p")

        self.assertEqual(info.streams[0].url, "https://cdn.test/wbi.mp4")
        self.assertTrue(any("/x/player/wbi/playurl?" in request[1] and "w_rid=" in request[1] for request in client.requests))


if __name__ == "__main__":
    unittest.main()
