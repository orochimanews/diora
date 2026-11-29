"""Audio backends: mpv controlled over its JSON IPC pipe."""

from diora.adapters.audio.mpv_engine import MpvAudioEngine
from diora.adapters.audio.mpv_ipc import MpvIpc

__all__ = ["MpvAudioEngine", "MpvIpc"]
