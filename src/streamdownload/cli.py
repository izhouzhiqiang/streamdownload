import argparse
import json

from streamdownload.core import StreamDownloader


def main() -> int:
    parser = argparse.ArgumentParser(description="下载流媒体视频，当前支持 Bilibili 和小红书")
    parser.add_argument("url")
    parser.add_argument("-o", "--output", help="输出文件路径")
    parser.add_argument("--output-dir", default=".")
    parser.add_argument("--platform", default=None)
    parser.add_argument("--quality", default="best", help="best、1080p、720p、480p、360p 或 Bilibili qn 数字")
    parser.add_argument("--info", action="store_true", help="只读取信息，不下载")
    args = parser.parse_args()

    downloader = StreamDownloader()
    media = downloader.inspect(args.url, platform=args.platform, quality=args.quality)
    if args.info:
        print(json.dumps({"platform": media.platform, "id": media.id, "title": media.title, "duration_seconds": media.duration_seconds}, ensure_ascii=False, indent=2))
        return 0
    path = downloader.download(args.url, output=args.output, output_dir=args.output_dir, platform=args.platform, quality=args.quality)
    print(path)
    return 0
