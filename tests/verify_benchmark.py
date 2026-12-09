"""Recompute the archived ABBA results, without starting the application."""
import csv
import json
import math
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "evidence" / "benchmark"


def main():
    metadata = json.loads((DATA / "results.json").read_text())
    rounds = metadata["rounds"]
    assert [r["strategy"] for r in rounds] == ["baseline", "conditional", "conditional", "baseline"]
    n = metadata["requests"]
    for index, r in enumerate(rounds, 1):
        assert r["round"] == index
        with (DATA / f"{index}-{r['strategy']}.csv").open() as source:
            rows = list(csv.DictReader(source))
        assert len(rows) == n and {int(row["request"]) for row in rows} == set(range(n))
        statuses = Counter(row["http_status"] for row in rows)
        assert statuses == r["http_counts"]
        assert math.isclose(1 - statuses["200"] / n, r["error_rate"])
        samples = sorted(int(row["latency_us"]) for row in rows)
        assert samples[0] > 0
        quantiles = [samples[(n * q + 99) // 100 - 1] / 1000 for q in (50, 95, 99)]
        assert quantiles == [r[f"p{q}_ms"] for q in (50, 95, 99)]
        throughput = n / r["elapsed_s"]
        assert math.isclose(throughput, r["throughput_rps"])
        cores = []
        for service, start in r["before"].items():
            ticks = r["after"][service]["cpu_ticks"] - start["cpu_ticks"]
            cpu = ticks / (metadata["clock_ticks_per_sec"] * r["elapsed_s"])
            assert math.isclose(cpu, r["cpu_cores"][service])
            cores.append(cpu)
        rss = sum(end["VmRSS"] for end in r["after"].values()) / 1024
        print(index, r["strategy"], dict(statuses), f"{throughput:.2f}", *quantiles,
              f"{sum(cores):.2f}", f"{rss:.1f}")


if __name__ == "__main__":
    main()
