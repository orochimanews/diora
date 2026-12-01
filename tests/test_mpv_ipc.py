from __future__ import annotations

import json

from diora.adapters.audio.mpv_ipc import MpvIpc, _PendingCommand


def test_dispatch_resolves_a_pending_command():
    ipc = MpvIpc(r"\\.\pipe\test")
    pending = _PendingCommand()
    ipc._pending[7] = pending

    ipc._dispatch(json.dumps({"request_id": 7, "error": "success", "data": False}).encode())

    assert pending.event.is_set()
    assert pending.error == "success"
    assert pending.data is False


def test_dispatch_reports_command_errors():
    ipc = MpvIpc(r"\\.\pipe\test")
    pending = _PendingCommand()
    ipc._pending[3] = pending

    ipc._dispatch(b'{"request_id": 3, "error": "invalid parameter"}')

    assert pending.event.is_set()
    assert pending.error == "invalid parameter"


def test_dispatch_ignores_unknown_request_ids():
    ipc = MpvIpc(r"\\.\pipe\test")
    ipc._dispatch(b'{"request_id": 99, "error": "success"}')
    assert ipc._pending == {}
