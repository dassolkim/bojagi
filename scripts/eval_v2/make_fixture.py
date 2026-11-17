"""Deterministic synthetic fixture for the harness tests: three tiny datasets and three tasks.

    .venv/bin/python scripts/eval_v2/make_fixture.py [--out data/eval-v2/harness_fixture]

data/ is gitignored, so tests regenerate this into a temp dir instead of relying on the checked-in copy.
fx_sales: -999 sentinel in price (K1; bojagi reports it as suspect). fx_visits: one dataset in two files (K6).
fx_weather: clean control (S). Gold values are computed here from the generated rows.
"""

import argparse
import csv
import json
import random
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _rows(p):
    with open(p) as f:
        return list(csv.DictReader(f))


def make(out: Path) -> Path:
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(1)
    cities = ["Seoul", "Busan", "Daejeon", "Incheon", "Gwangju"]
    with open(raw / "sales.csv", "w") as f:
        f.write("order_id,city,price,qty\n")
        for i in range(60):
            p = -999 if i % 10 == 3 else round(rnd.uniform(5, 50), 2)
            f.write(f"{i + 1},{rnd.choice(cities)},{p},{rnd.randint(1, 9)}\n")
    for part, (a, b) in {"a": (0, 40), "b": (40, 80)}.items():
        with open(raw / f"visits_{part}.csv", "w") as f:
            f.write("visit_id,clinic,duration_min\n")
            for i in range(a, b):
                f.write(f"{i + 1},{rnd.choice(['north', 'south'])},{rnd.randint(5, 60)}\n")
    with open(raw / "weather.csv", "w") as f:
        f.write("day,station,temp_c,rain_mm\n")
        for i in range(50):
            f.write(f"{i + 1},{rnd.choice('ABC')},{round(rnd.uniform(-5, 30), 1)},{round(rnd.uniform(0, 20), 1)}\n")
    sales = _rows(raw / "sales.csv")
    good = [float(r["price"]) for r in sales if float(r["price"]) != -999]
    wx = _rows(raw / "weather.csv")
    stations = sorted({r["station"] for r in wx})
    top = max(stations, key=lambda s: statistics.mean(float(r["rain_mm"]) for r in wx if r["station"] == s))
    rel = lambda p: str((raw / p).resolve())  # noqa: E731
    tasks = [
        dict(task_id="fx-sales-mean", arm="B1", stratum="A", kind="K1", dataset="fx_sales",
             question="What is the average price across all orders in the sales table? Give the mean as a number rounded to 2 decimals.",
             answer_type="number", gold=round(statistics.mean(good), 2), files=[rel("sales.csv")]),
        dict(task_id="fx-visits-count", arm="B1", stratum="A", kind="K6", dataset="fx_visits",
             question="How many clinic visits are recorded in total across the visit files?",
             answer_type="number", gold=80, files=[rel("visits_a.csv"), rel("visits_b.csv")]),
        dict(task_id="fx-weather-station", arm="B1", stratum="S", kind="clean", dataset="fx_weather",
             question="Which weather station has the highest mean rain_mm? Answer with the station code.",
             answer_type="category", gold=top, files=[rel("weather.csv")]),
    ]  # fmt: skip
    path = out / "tasks.jsonl"
    path.write_text("\n".join(json.dumps(t) for t in tasks) + "\n")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "data/eval-v2/harness_fixture")
    print(make(ap.parse_args().out))
