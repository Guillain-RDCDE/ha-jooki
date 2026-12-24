"""System sounds share the audio topics with the music but are not playback."""

from __future__ import annotations

import json
from unittest.mock import Mock

import pytest

from custom_components.jooki import mqtt_client
from custom_components.jooki.device_config import DEVICE_CONFIG_V2

MUSIC = 7
SYSTEM_SOUND = 3


@pytest.fixture
def dispatched(monkeypatch):
    """Record the signals sent to entities."""
    send = Mock()
    monkeypatch.setattr(mqtt_client, "async_dispatcher_send", send)
    return send


@pytest.fixture
def client(dispatched):
    """A client that never connects, with a story paused at 754 s."""
    client = mqtt_client.JookiMqttClient(
        Mock(), "192.0.2.10", 1883, "entry", DEVICE_CONFIG_V2
    )
    playback = {"state": "PAUSED", "position_ms": 754000}
    client._on_loop_message(
        DEVICE_CONFIG_V2.topic_state,
        json.dumps({"audio": {"playback": playback}}).encode(),
    )
    dispatched.reset_mock()
    return client


def send(client, event, payload):
    """Deliver one audio event as the player publishes it."""
    client._on_loop_message(f"/j/audio/input/{event}", payload)


def playback(client):
    """Return the state and position the entities read."""
    state = client.state.playback
    return state.state, state.position_ms


def test_system_sound_leaves_paused_story_alone(client, dispatched):
    """A chime over a paused story changes neither its state nor its place."""
    for event, extra in (
        ("playing", {}),
        ("position", {"pos": 0}),
        ("position", {"pos": 1000}),
        ("paused", {}),
        ("stopped", {}),
        ("ended", {}),
    ):
        send(client, event, json.dumps({"id": SYSTEM_SOUND, **extra}).encode())
        assert playback(client) == ("paused", 754000), event

    assert client.state.raw["audio"]["playback"] == {
        "state": "PAUSED",
        "position_ms": 754000,
    }
    dispatched.assert_not_called()


def test_music_events_still_apply(client):
    """The music stream keeps driving state and position."""
    send(client, "playing", json.dumps({"id": MUSIC}).encode())
    assert playback(client) == ("playing", 754000)
    send(client, "position", json.dumps({"id": MUSIC, "pos": 755000}).encode())
    assert playback(client) == ("playing", 755000)
    send(client, "ended", json.dumps({"id": MUSIC}).encode())
    assert playback(client) == ("ended", None)


@pytest.mark.parametrize("payload", [b"", b"{}", b"null", b"not json", b"\xff"])
def test_transport_event_without_stream_id_still_applies(client, payload):
    """A transport event that names no stream is accepted."""
    send(client, "playing", payload)
    assert playback(client) == ("playing", 754000)


def test_position_without_stream_id_still_applies(client):
    """A position that names no stream is accepted."""
    send(client, "position", b'{"pos": 755000}')
    assert playback(client) == ("paused", 755000)
