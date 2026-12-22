# streamdownload

一个可扩展的流媒体下载 Python package。当前支持 Bilibili 和小红书普通视频，默认下载平台返回的兼容 MP4 流。

## 安装

```bash
python3 -m pip install -e .
```

项目运行时只使用 Python 标准库，不需要额外安装 `requests` 或 `httpx`。

## 命令行

只查看视频信息

```bash
streamdownload 'https://www.bilibili.com/video/BV1GJ411x7h7' --info
streamdownload 'https://www.xiaohongshu.com/explore/<note-id>' --info
```

下载视频到指定目录

```bash
streamdownload 'https://www.bilibili.com/video/BV1GJ411x7h7' \
  --quality 360p \
  --output-dir ./downloads

streamdownload 'https://www.xiaohongshu.com/explore/<note-id>' \
  --output-dir ./downloads
```

指定输出文件

```bash
streamdownload 'https://www.bilibili.com/video/BV1GJ411x7h7' \
  --quality 480p \
  --output ./downloads/video.mp4
```

## Python API

```python
from streamdownload import StreamDownloader

downloader = StreamDownloader()

info = downloader.inspect(
    "https://www.bilibili.com/video/BV1GJ411x7h7",
    quality="360p",
)
print(info.title, info.duration_seconds)

path = downloader.download(
    "https://www.bilibili.com/video/BV1GJ411x7h7",
    output_dir="./downloads",
    quality="360p",
)
print(path)
```

小红书支持 `explore/<note-id>`、`discovery/item/<note-id>` 和 `xhslink.com` 短链接。

```python
from streamdownload import StreamDownloader

path = StreamDownloader().download(
    "https://www.xiaohongshu.com/explore/<note-id>",
    output_dir="./downloads",
)
print(path)
```

如果页面需要匿名会话或登录态，可以给标准库 HTTP 客户端传入 Cookie。Cookie 会同时用于页面解析和视频流下载。

```python
from streamdownload import StreamDownloader
from streamdownload.http import UrllibHttpClient

http = UrllibHttpClient(headers={"Cookie": "web_session=...; a1=..."})
downloader = StreamDownloader(http_client=http)
```

## 结构

- `StreamDownloader` 负责平台选择、流下载和本地文件命名
- `Provider` 负责识别 URL、读取平台信息和返回播放流
- `BilibiliProvider` 通过视频信息接口获得 `cid`，再通过播放接口获得 `durl`
- `XiaohongshuProvider` 读取页面中的 `window.__INITIAL_STATE__`，提取 `video.media.stream` 下的 MP4 地址
- `MediaInfo` 和 `MediaStream` 是平台无关的数据模型

自定义 provider 只需要提供 `name`、`can_handle(url)` 和 `extract(url, quality)`，然后传给 `StreamDownloader(providers=[...])`。

## 当前范围

当前版本优先保证公开普通视频的 MP4 下载。小红书页面必须能在当前网络环境中返回笔记页面和视频地址。图文笔记、已删除笔记、私密笔记、需要验证码的页面，以及平台要求登录态的页面会返回明确错误或需要用户提供 Cookie。

当前没有绕过登录、会员、验证码或地域限制。Bilibili 的 DASH 音视频分离、直播、字幕和弹幕还没有纳入第一版。小红书 HLS 或需要转码的流也不在当前范围内。下载内容请遵守平台条款、版权许可和适用法律。

## 参考实现

小红书解析的数据路径参考了开源项目 `yt-dlp` 的 XiaoHongShu extractor，并兼容社区实现中常见的 `window.__INITIAL_STATE__` 和 `video.media.stream.h264` 结构。Bilibili 实现参考了 `yt-dlp`、`you-get` 和公开的 Bilibili API 说明。

- [yt-dlp Xiaohongshu extractor](https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/xiaohongshu.py)
- [yt-dlp Bilibili extractor](https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/bilibili.py)
- [you-get](https://github.com/soimort/you-get)
- [bili-apis 视频流地址说明](https://github.com/realysy/bili-apis/blob/master/docs/video/videostream_url.md)

## 测试

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

真实环境验证示例

```bash
PYTHONPATH=src python3 - <<'PY'
from streamdownload import StreamDownloader

path = StreamDownloader().download(
    "https://www.bilibili.com/video/BV1GJ411x7h7",
    output="./downloads/sample.mp4",
    quality="360p",
)
print(path)
PY
```
