"""Exceptions raised by Diora.

Every error carries a message that the UI can show as-is to the user, in
French. Technical details stay in the log.

Rule of thumb: raise a DioraError at the boundary of an adapter, never let a
raw yt-dlp / mpv / OS exception reach the UI.
"""


class DioraError(Exception):
    """Base class for all expected Diora failures."""


class ConfigError(DioraError):
    """The settings file or the environment is unusable."""


class AudioEngineError(DioraError):
    """The audio backend (mpv) could not start or refused a command."""


class MediaSourceError(DioraError):
    """A media source (YouTube, Radio Browser, local files) failed."""


class StreamResolveError(MediaSourceError):
    """No playable audio stream could be obtained for a track."""


class DownloadError(DioraError):
    """Saving a track to disk failed."""


class AccountError(DioraError):
    """Importing or using the account cookies failed."""
