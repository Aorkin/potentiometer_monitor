from __future__ import annotations

import threading
import time

import pytest

from potentiometer_monitor import ADC_MAX, DEFAULT_THRESH
from tests.conftest import feed_lines


# ── Константы ─────────────────────────────────────────────────────────────────

class TestConstants:
    def test_adc_range(self):
        assert 0 < ADC_MAX <= 1023

    def test_default_threshold_in_range(self):
        assert 0 <= DEFAULT_THRESH <= ADC_MAX


# ── SerialWorker — начальное состояние ────────────────────────────────────────

class TestSerialWorkerInit:
    def test_value_zero_before_start(self, make_worker):
        assert make_worker().get_value() == 0

    def test_not_alive_before_start(self, make_worker):
        assert not make_worker().is_alive()


# ── Парсинг значений ──────────────────────────────────────────────────────────

class TestValueParsing:
    def _run(self, make_worker, patch_serial, lines):
        stop = threading.Event()
        feed_lines(patch_serial, lines, stop)
        w = make_worker()
        w.start()
        time.sleep(0.15)
        stop.set()
        w.stop()
        return w.get_value()

    def test_parses_integer(self, make_worker, patch_serial):
        assert self._run(make_worker, patch_serial, ["512"]) == 512

    def test_parses_zero(self, make_worker, patch_serial):
        assert self._run(make_worker, patch_serial, ["0"]) == 0

    def test_parses_max(self, make_worker, patch_serial):
        assert self._run(make_worker, patch_serial, ["1023"]) == 1023

    def test_ignores_garbage(self, make_worker, patch_serial):
        assert self._run(make_worker, patch_serial, ["300", "bad", ""]) == 300

    def test_keeps_latest(self, make_worker, patch_serial):
        assert self._run(make_worker, patch_serial, ["100", "500", "999"]) == 999

    def test_ignores_float_string(self, make_worker, patch_serial):
        assert self._run(make_worker, patch_serial, ["200", "51.5"]) == 200


# ── LED-команды ───────────────────────────────────────────────────────────────

class TestLedCommands:
    def test_on_sends_on(self, make_worker, patch_serial):
        w = make_worker()
        w.send_led(True)
        patch_serial.write.assert_called_once_with(b"ON\n")

    def test_off_sends_off(self, make_worker, patch_serial):
        w = make_worker()
        w.send_led(False)
        patch_serial.write.assert_called_once_with(b"OFF\n")

    def test_same_state_sends_once(self, make_worker, patch_serial):
        w = make_worker()
        w.send_led(True)
        w.send_led(True)
        assert patch_serial.write.call_count == 1

    def test_toggle_sends_twice(self, make_worker, patch_serial):
        w = make_worker()
        w.send_led(True)
        w.send_led(False)
        assert patch_serial.write.call_count == 2

    def test_stop_closes_port(self, make_worker, patch_serial):
        w = make_worker()
        w.stop()
        patch_serial.close.assert_called_once()

    def test_exits_on_serial_exception(self, make_worker, patch_serial):
        import serial
        patch_serial.readline.side_effect = serial.SerialException("closed")
        w = make_worker()
        w.start()
        time.sleep(0.15)
        assert not w.is_alive()


# ── Логика порога ─────────────────────────────────────────────────────────────

def _led(value: int, threshold: int) -> bool:
    """Зеркало условия из App._tick()."""
    return value > threshold


class TestThreshold:
    @pytest.mark.parametrize("v,t", [
        (0, 512), (511, 512), (512, 512), (0, 0), (1023, 1023),
    ])
    def test_off_at_or_below(self, v, t):
        assert _led(v, t) is False

    @pytest.mark.parametrize("v,t", [
        (513, 512), (1, 0), (1023, 0), (1023, 1022),
    ])
    def test_on_above(self, v, t):
        assert _led(v, t) is True

    def test_strict_greater_than(self):
        assert _led(512, 512) is False
        assert _led(513, 512) is True

    def test_full_range(self):
        for v in range(1024):
            assert _led(v, 512) == (v > 512)

    def test_crossing(self):
        seq = [511, 512, 513, 512, 511]
        assert [_led(v, 512) for v in seq] == [False, False, True, False, False]
