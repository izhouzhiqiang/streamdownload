import tempfile
import unittest
from pathlib import Path

from streamdownload.core import StreamDownloader
from streamdownload.errors import UnsupportedPlatformError
from streamdownload.models import MediaInfo, MediaStream


class FakeProvider:
    name = "fake"

    def can_handle(self, url):
        return url.startswith("fake:")

    def extract(self, url, quality="best"):
        return MediaInfo(
            platform="fake",
            id="1",
            title="Demo video",
            duration_seconds=1,
            streams=[MediaStream(url="https://cdn.test/part.mp4", container="mp4", quality=16)],
        )


class FakeHttpClient:
    def get_stream(self, url, headers=None):
        class Response:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def __init__(self):
                self.body = b"video-bytes"
                self.offset = 0

            def read(self, size=-1):
                if self.offset >= len(self.body):
                    return b""
                chunk = self.body[self.offset:] if size == -1 else self.body[self.offset:self.offset + size]
                self.offset += len(chunk)
                return chunk

        return Response()


class StreamDownloaderTests(unittest.TestCase):
    def test_downloads_selected_stream_to_mp4(self):
        with tempfile.TemporaryDirectory() as directory:
            downloader = StreamDownloader(providers=[FakeProvider()], http_client=FakeHttpClient())

            output = downloader.download("fake:1", output_dir=directory)

            self.assertEqual(output.suffix, ".mp4")
            self.assertEqual(output.read_bytes(), b"video-bytes")
            self.assertTrue(output.name.startswith("Demo video"))

    def test_raises_for_unknown_platform(self):
        downloader = StreamDownloader(providers=[FakeProvider()], http_client=FakeHttpClient())

        with self.assertRaises(UnsupportedPlatformError):
            downloader.inspect("https://example.com/video")


if __name__ == "__main__":
    unittest.main()
