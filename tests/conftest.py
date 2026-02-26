from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def mock_serial_instance():
    inst = MagicMock()
    inst.readline.return_value = b""
    return inst


@pytest.fixture
def patch_serial(mock_serial_instance):
    with patch("potentiometer_monitor.serial.serial_for_url",
               return_value=mock_serial_instance):
        yield mock_serial_instance


@pytest.fixture
def patch_sleep():
    with patch("potentiometer_monitor.time.sleep"):
        yield


@pytest.fixture
def make_worker(patch_serial, patch_sleep):
    from potentiometer_monitor import SerialWorker
    created = []

    def _factory(port="/dev/fake"):
        w = SerialWorker(port)
        created.append(w)
        return w

    yield _factory

    for w in created:
        w.stop()


def feed_lines(mock_serial_instance, lines: list[str], stop: threading.Event):
    encoded = [ln.encode() + b"\n" for ln in lines]
    idx = {"i": 0}

    def _readline():
        i = idx["i"]
        if i < len(encoded):
            idx["i"] += 1
            return encoded[i]
        stop.wait(timeout=5)
        return b""

    mock_serial_instance.readline.side_effect = _readline
