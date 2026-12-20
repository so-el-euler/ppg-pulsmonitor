import csv
import json

import pytest

from ppg import acquire
from ppg.acquire import load, parse_line, record, save, show_saved, summarize


class FakeSerial:
    """Ersetzt das LaunchPad: liefert vorgegebene Zeilen, danach nichts mehr."""

    def __init__(self, lines):
        self.lines = list(lines)

    def reset_input_buffer(self):
        pass

    def readline(self):
        return self.lines.pop(0) if self.lines else b""


def fake_clock(step):
    t = 0.0

    def clock():
        nonlocal t
        t += step
        return t

    return clock


def test_parse_line():
    assert parse_line(b"1230,2048\n") == (1230, 2048)
    for broken in (b"", b"12", b"30,", b"1,2,3", b"abc,5", b"10,9999", b"\xff1,2"):
        assert parse_line(broken) is None


def test_record_skips_partial_first_line_and_broken_lines():
    ser = FakeSerial([b"0,20\n", b"10,100\n", b"kaputt\n", b"20,101\n"])
    samples, duration = record(ser, seconds=60, clock=fake_clock(0.1))
    assert samples == [(10, 100), (20, 101)]
    assert duration > 0


def test_record_stops_after_requested_time():
    ser = FakeSerial(f"{i * 10},1\n".encode() for i in range(1000))
    samples, duration = record(ser, seconds=1, clock=fake_clock(0.01))
    assert 10 < len(samples) < 1000
    assert duration == pytest.approx(1, abs=0.05)


def test_record_detects_board_restart():
    ser = FakeSerial([b"\n", b"500,1\n", b"10,1\n"])
    with pytest.raises(RuntimeError):
        record(ser, seconds=60, clock=fake_clock(0.01))


def test_summarize_rate_and_lost_samples():
    samples = [(i * 10, 0) for i in range(1001) if i != 500]
    info = summarize(samples, duration_s=9.9, nominal_hz=100)
    assert info["lost_samples"] == 1
    assert info["measured_rate_hz"] == pytest.approx(101.01, abs=0.01)


def test_save(tmp_path):
    path = save([(0, 5), (10, 6)], {"samples": 2}, tmp_path, "test")
    with open(path, newline="") as f:
        assert list(csv.reader(f)) == [["t_ms", "raw"], ["0", "5"], ["10", "6"]]
    assert json.loads(path.with_suffix(".json").read_text()) == {"samples": 2}


def test_show_saved_opens_newest(tmp_path, monkeypatch):
    shown = []
    monkeypatch.setattr(acquire, "show_plot", lambda samples, title: shown.append((samples, title)))
    assert show_saved("", tmp_path) == 1  # noch keine Messung vorhanden

    save([(0, 1), (10, 2)], {}, tmp_path, "2026-12-20_100000_alt")
    newest = save([(0, 3), (10, 4)], {}, tmp_path, "2026-12-20_110000_neu")
    assert load(newest) == [(0, 3), (10, 4)]
    assert show_saved("", tmp_path) == 0
    assert show_saved("2026-12-20_100000_alt.csv", tmp_path) == 0
    assert [title for _, title in shown] == ["2026-12-20_110000_neu", "2026-12-20_100000_alt"]
