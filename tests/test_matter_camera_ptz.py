"""Unit tests for Matter Camera PTZ & Privacy client and attribute parsing."""
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sys
import types

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG_DIR = os.path.join(REPO_ROOT, "custom_components", "matter_camera_ptz")

# Load const & matter_client without requiring Home Assistant runtime packages
if "matter_camera_ptz" not in sys.modules:
    pkg = types.ModuleType("matter_camera_ptz")
    pkg.__path__ = [PKG_DIR]
    sys.modules["matter_camera_ptz"] = pkg
    for sub in ("const", "matter_client"):
        spec = importlib.util.spec_from_file_location(f"matter_camera_ptz.{sub}", os.path.join(PKG_DIR, f"{sub}.py"))
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f"matter_camera_ptz.{sub}"] = mod
        spec.loader.exec_module(mod)

from matter_camera_ptz.matter_client import (  # noqa: E402
    MatterCameraError,
    discover_cameras_from_nodes,
    parse_camera_state,
    send_ptz_command,
    set_privacy_mode,
)

# Realistic Matter attribute subset matching Aqara Camera Hub G350
G350_ATTRS = {
    "0/40/1": "Aqara",
    "0/40/3": "Camera Hub G350",
    "0/40/5": "Living Room Camera",
    "2/1361/19": False,
    "2/1361/20": True,
    "2/1361/21": False,
    "2/1361/65532": 1055,
    "2/1362/0": {"0": 81, "1": -6, "2": 1},
    "2/1362/1": 5,
    "2/1362/2": [
        {"0": 1, "1": "Entrance", "2": {"0": 81, "1": -6, "2": 1}},
        {"0": 2, "1": "Carpet", "2": {"0": 110, "1": -12, "2": 1}},
    ],
    "2/1362/4": 81,
    "2/1362/5": -15,
    "2/1362/6": 24,
    "2/1362/7": -170,
    "2/1362/8": 170,
    "2/1362/9": 0,
    "2/1362/65532": 30,
}


class _FakeWS:
    def __init__(self, responses):
        self._responses = list(responses)
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def receive_json(self):
        if not self.sent:
            return {"sdk_version": "2026.1", "schema_version": 14}
        last_id = self.sent[-1]["message_id"]
        resp = dict(self._responses.pop(0))
        resp["message_id"] = last_id
        return resp

    async def send_str(self, data: str):
        self.sent.append(json.loads(data))


class _FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.sent = []

    def ws_connect(self, _url: str):
        ws = _FakeWS([self.responses.pop(0)])
        self._last = ws
        orig_send = ws.send_str

        async def _track(data: str):
            self.sent.append(json.loads(data))
            await orig_send(data)

        ws.send_str = _track
        return ws


def test_discover_cameras_from_nodes():
    nodes = [
        {"node_id": 10, "attributes": {"0/40/3": "Smart Plug", "1/6/0": True}},
        {"node_id": 74, "attributes": G350_ATTRS},
    ]
    cams = discover_cameras_from_nodes(nodes)
    assert len(cams) == 1
    assert cams[0].node_id == 74
    assert cams[0].endpoint_id == 2
    assert cams[0].name == "Living Room Camera"
    assert cams[0].has_ptz and cams[0].has_privacy


def test_parse_camera_state_bounds_and_presets():
    state = parse_camera_state(G350_ATTRS, endpoint_id=2)
    assert (state.pan, state.tilt, state.zoom) == (81, -6, 1)
    assert (state.pan_min, state.pan_max) == (-170, 170)
    assert (state.tilt_min, state.tilt_max) == (-15, 24)
    assert state.supports_pan and state.supports_tilt and state.supports_presets
    assert state.supports_privacy and state.privacy_on is True
    assert state.soft_livestream_privacy is True
    assert state.soft_recording_privacy is False
    assert [p.name for p in state.presets] == ["Entrance", "Carpet"]


def test_send_ptz_retries_on_busy():
    session = _FakeSession(
        [
            {"error_code": 1, "details": "InteractionModelError: Busy (0x9c)"},
            {"result": None},
        ]
    )
    asyncio.run(
        send_ptz_command(
            session,
            "ws://mock",
            74,
            2,
            "MPTZRelativeMove",
            {"panDelta": 15},
            retries=3,
            retry_delay=0.01,
        )
    )
    assert len(session.sent) == 2
    assert session.sent[0]["args"]["command_name"] == "MPTZRelativeMove"


def test_set_privacy_mode_writes_both_attributes():
    session = _FakeSession([{"result": [{"Status": 0}]}, {"result": [{"Status": 0}]}])
    asyncio.run(set_privacy_mode(session, "ws://mock", 74, 2, True))
    paths = [msg["args"]["attribute_path"] for msg in session.sent]
    assert paths == ["2/1361/19", "2/1361/20"]


def test_set_privacy_mode_raises_on_refusal():
    session = _FakeSession([{"result": [{"Status": 135}]}])
    try:
        asyncio.run(set_privacy_mode(session, "ws://mock", 74, 2, True))
    except MatterCameraError:
        return
    raise AssertionError("Expected MatterCameraError on non-zero Status")
