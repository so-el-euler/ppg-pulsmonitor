"""Nimmt Messwerte vom LaunchPad auf und speichert sie als CSV.

Start im Projektordner:
    .venv\\Scripts\\python.exe -m ppg.acquire --seconds 60 --name ruhe

Letzte Messung noch einmal als Kurve zeigen:
    .venv\\Scripts\\python.exe -m ppg.acquire --show

Es entstehen zwei Dateien in data/raw/:
    <Datum>_<Uhrzeit>_<Name>.csv   Messwerte mit den Spalten t_ms, raw
    <Datum>_<Uhrzeit>_<Name>.json  Angaben zur Messung, z. B. echte Messrate
"""

import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import serial
from serial.tools import list_ports

from ppg import PROJECT_ROOT, load_config

ADC_MAX = 4095
NO_DATA_TIMEOUT_S = 3.0


def find_port() -> str | None:
    """Sucht den COM-Port, über den das LaunchPad die Messwerte sendet."""
    for port in list_ports.comports():
        if "XDS110" in port.description and "UART" in port.description:
            return port.device
    return None


def parse_line(line: bytes) -> tuple[int, int] | None:
    """Wandelt b"1230,2048" in (1230, 2048) um; None bei kaputten Zeilen."""
    match = re.fullmatch(rb"(\d+),(\d+)", line.strip())
    if match is None:
        return None
    t_ms, raw = int(match[1]), int(match[2])
    return (t_ms, raw) if raw <= ADC_MAX else None


def record(ser, seconds: float, clock=time.monotonic) -> tuple[list[tuple[int, int]], float]:
    """Liest `seconds` lang Messwerte.

    Gibt die Messwerte und die am PC gemessene Dauer zwischen dem ersten und
    dem letzten Wert zurück. Strg+C beendet die Messung vorzeitig.
    """
    samples: list[tuple[int, int]] = []
    ser.reset_input_buffer()
    ser.readline()  # die erste Zeile ist meist nur halb angekommen

    start = last = clock()
    shown = 0
    try:
        while clock() - start < seconds:
            sample = parse_line(ser.readline())
            now = clock()
            if sample is None:
                if now - last > NO_DATA_TIMEOUT_S:
                    break
                continue
            if not samples:
                start = now
            elif sample[0] <= samples[-1][0]:
                raise RuntimeError("Das Board wurde während der Messung neu gestartet.")
            samples.append(sample)
            last = now
            if int(now - start) > shown:
                shown = int(now - start)
                print(f"\r  {shown:3d} von {seconds:.0f} s, Wert: {sample[1]:4d}", end="", flush=True)
    except KeyboardInterrupt:
        print("\n  Messung vorzeitig beendet.", end="")
    print()
    return samples, last - start


def summarize(samples: list[tuple[int, int]], duration_s: float, nominal_hz: float) -> dict:
    """Berechnet die echte Messrate und die Zahl der verlorenen Messwerte."""
    board_s = (samples[-1][0] - samples[0][0]) / 1000
    expected = round(board_s * nominal_hz) + 1
    # Die Uhr des Boards geht etwas falsch, deshalb zählt hier die Uhr des PCs.
    rate = nominal_hz * board_s / duration_s if duration_s > 0 else None
    return {
        "samples": len(samples),
        "lost_samples": expected - len(samples),
        "duration_s": round(duration_s, 3),
        "nominal_rate_hz": nominal_hz,
        "measured_rate_hz": round(rate, 3) if rate else None,
    }


def save(samples: list[tuple[int, int]], info: dict, folder: Path, stem: str) -> Path:
    """Speichert Messwerte (CSV) und Angaben zur Messung (JSON)."""
    folder.mkdir(parents=True, exist_ok=True)
    csv_path = folder / f"{stem}.csv"
    with open(csv_path, "x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["t_ms", "raw"])
        writer.writerows(samples)
    csv_path.with_suffix(".json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return csv_path


def load(csv_path: Path) -> list[tuple[int, int]]:
    """Liest eine gespeicherte Messung wieder ein."""
    with open(csv_path, newline="", encoding="utf-8") as f:
        return [(int(row["t_ms"]), int(row["raw"])) for row in csv.DictReader(f)]


def show_saved(choice: str, folder: Path) -> int:
    """Zeigt eine gespeicherte Messung; ohne Dateiname die neueste."""
    if choice:
        path = Path(choice) if Path(choice).exists() else folder / choice
    else:
        path = max(folder.glob("*.csv"), default=None)  # Name beginnt mit dem Datum
    if path is None or not path.exists():
        print(f"Keine Messung gefunden in {folder}")
        return 1
    print(f"Zeige {path}\nZum Beenden das Fenster mit der Kurve schließen.")
    show_plot(load(path), path.stem)
    return 0


def show_plot(samples: list[tuple[int, int]], title: str) -> None:
    """Zeigt die Messung als Kurve."""
    import matplotlib.pyplot as plt

    t0 = samples[0][0]
    plt.figure(figsize=(10, 4))
    plt.plot([(t - t0) / 1000 for t, _ in samples], [raw for _, raw in samples], linewidth=1)
    plt.xlabel("Zeit in s")
    plt.ylabel("ADC-Wert (0 bis 4095)")
    plt.title(title)
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.show()


def main() -> int:
    config = load_config()
    parser = argparse.ArgumentParser(description="Messwerte vom LaunchPad als CSV speichern")
    parser.add_argument("--seconds", type=float, default=60, help="Dauer der Messung (Standard: 60)")
    parser.add_argument("--name", default="messung", help="Name der Messung, z. B. ruhe")
    parser.add_argument("--port", help="COM-Port, falls er nicht gefunden wird, z. B. COM6")
    parser.add_argument("--out", type=Path, default=PROJECT_ROOT / "data" / "raw", help="Zielordner")
    parser.add_argument("--no-plot", action="store_true", help="keine Kurve anzeigen")
    parser.add_argument("--show", nargs="?", const="", metavar="DATEI",
                        help="gespeicherte Messung zeigen statt messen (ohne DATEI: die neueste)")
    args = parser.parse_args()
    if args.show is not None:
        return show_saved(args.show, args.out)
    if args.seconds <= 0:
        parser.error("--seconds muss größer als 0 sein")
    name = re.sub(r"[^\w-]+", "_", args.name)

    port = args.port or find_port()
    if port is None:
        print("Kein LaunchPad gefunden. Ist das USB-Kabel eingesteckt?")
        return 1

    started = datetime.now()
    print(f"Messung an {port} läuft, vorzeitig beenden mit Strg+C ...")
    try:
        with serial.Serial(port, config["serial"]["baudrate"], timeout=0.5) as ser:
            samples, duration_s = record(ser, args.seconds)
    except serial.SerialException as err:
        print(f"{port} lässt sich nicht benutzen. Läuft noch eine andere Anzeige?\n  ({err})")
        return 1
    except RuntimeError as err:
        print(f"\nAbgebrochen: {err}")
        return 1

    if len(samples) < 2:
        print("Keine Messwerte empfangen. Ist das Programm in CCS angehalten? Dann auf Continue klicken.")
        return 1

    info = {"started": started.isoformat(timespec="seconds"), "name": name}
    info |= summarize(samples, duration_s, config["sampling_rate_hz"])
    path = save(samples, info, args.out, f"{started:%Y-%m-%d_%H%M%S}_{name}")

    if duration_s < args.seconds - 1:
        print("Achtung: Die Messung ist kürzer als geplant.")
    print(f"{info['samples']} Messwerte in {duration_s:.1f} s, verloren: {info['lost_samples']}")
    print(f"Echte Messrate: {info['measured_rate_hz']:.2f} Hz")
    print(f"Gespeichert: {path}")
    if not args.no_plot:
        print("Zum Beenden das Fenster mit der Kurve schließen.")
        show_plot(samples, path.stem)
    return 0


if __name__ == "__main__":
    sys.exit(main())
