from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def write_report(output_dir: str | Path, report: dict[str, Any]) -> tuple[Path, Path]:
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / "retrieval-results.json"
    csv_path = directory / "retrieval-results.csv"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    rows = report.get("strategies", {})
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["strategy", "precision_at_5", "recall_at_5", "mrr", "avg_latency_ms"])
        for strategy_name, metrics in rows.items():
            writer.writerow(
                [
                    strategy_name,
                    metrics["precision_at_5"],
                    metrics["recall_at_5"],
                    metrics["mrr"],
                    metrics.get("avg_latency_ms", ""),
                ]
            )
    return json_path, csv_path
