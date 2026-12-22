class StreamDownloadError(Exception):
    """Base error for streamdownload."""


class UnsupportedPlatformError(StreamDownloadError):
    """Raised when no registered provider can handle a URL."""


class RemoteApiError(StreamDownloadError):
    """Raised when a platform API returns an error."""


class DownloadError(StreamDownloadError):
    """Raised when a media stream cannot be downloaded."""
