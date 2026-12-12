import argparse
import asyncio
import json
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.ai.extraction import extract_invoice

EVALUATED_FIELDS = (
    "invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal",
    "tax", "total_amount", "currency", "line_items",
)
NUMERIC_FIELDS = {
    "subtotal", "tax", "total_amount", "quantity", "unit_price", "discount",
    "shipping_cost", "line_total",
}


def _normalize(value, field=None):
    if value is None:
        return None
    if isinstance(value, list):
        return sorted((_normalize(item, field) for item in value), key=lambda item: json.dumps(item, sort_keys=True))
    if isinstance(value, dict):
        return {key: _normalize(item, key) for key, item in sorted(value.items())}
    if field in NUMERIC_FIELDS or isinstance(value, (int, float)):
        try:
            return str(Decimal(str(value)).normalize())
        except (InvalidOperation, ValueError):
            return str(value)
    return " ".join(str(value).casefold().split())


def _load_dataset(path: Path):
    samples = []
    with path.open(encoding="utf-8") as dataset:
        for line_number, line in enumerate(dataset, start=1):
            if not line.strip():
                continue
            sample = json.loads(line)
            if not isinstance(sample, dict) or not isinstance(sample.get("source_text"), str) or not isinstance(sample.get("expected"), dict):
                raise ValueError(f"Dataset line {line_number} must contain string source_text and object expected.")
            samples.append(sample)
    if not samples:
        raise ValueError("The evaluation dataset contains no labeled samples.")
    return samples


async def evaluate(samples):
    per_field = {field: {"correct": 0, "labeled": 0} for field in EVALUATED_FIELDS}
    successes = 0
    durations = []
    failures = []
    for index, sample in enumerate(samples, start=1):
        started = time.perf_counter()
        try:
            result = await extract_invoice(sample["source_text"])
            durations.append(time.perf_counter() - started)
            successes += 1
            for field in EVALUATED_FIELDS:
                if field not in sample["expected"]:
                    continue
                per_field[field]["labeled"] += 1
                if _normalize(result.get(field), field) == _normalize(sample["expected"][field], field):
                    per_field[field]["correct"] += 1
        except Exception as exc:
            durations.append(time.perf_counter() - started)
            failures.append({"sample": index, "error": f"{type(exc).__name__}: {exc}"})
    total = len(samples)
    return {
        "evaluation_scope": "LLM extraction from supplied source_text; excludes file ingestion, OCR, and database queue latency.",
        "samples": total,
        "successful_documents": successes,
        "failed_documents": len(failures),
        "document_success_rate": successes / total,
        "document_failure_rate": len(failures) / total,
        "average_processing_seconds": sum(durations) / len(durations),
        "field_accuracy": {
            field: {
                "correct": values["correct"],
                "labeled": values["labeled"],
                "accuracy": values["correct"] / values["labeled"] if values["labeled"] else None,
            }
            for field, values in per_field.items()
        },
        "failures": failures,
    }


def main():
    parser = argparse.ArgumentParser(description="Evaluate extraction against a labeled JSON Lines dataset.")
    parser.add_argument("--dataset", required=True, type=Path, help="JSONL records with source_text and expected fields.")
    parser.add_argument("--output", type=Path, default=Path("evaluation-results.json"))
    args = parser.parse_args()
    report = asyncio.run(evaluate(_load_dataset(args.dataset)))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
