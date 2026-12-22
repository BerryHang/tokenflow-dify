"""Generate Dify model definitions from a reviewed TokenFlow public catalog snapshot."""

import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import yaml

TARGET = Path(__file__).resolve().parents[1] / "models" / "llm"


def definition(item: dict) -> dict:
    slug = item["slug"]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", slug) or slug.lower() == "auto":
        raise ValueError(f"Unexpected model ID {slug!r}")
    if item["billing_unit"] != "million_tokens" or item["currency"] != "CNY":
        raise ValueError(f"Check the billing unit for {slug}")
    features = ["tool-call", "multi-tool-call", "stream-tool-call"]
    if "image" in item["input_modalities"]:
        features.append("vision")
    return {
        "model": slug,
        "label": {"en_US": item["display_name"]},
        "model_type": "llm",
        "features": features,
        "model_properties": {"mode": "chat", "context_size": int(item["context_window"])},
        "parameter_rules": [
            {"name": "max_tokens", "use_template": "max_tokens", "min": 1, "max": 8192, "default": 4096},
            {"name": "temperature", "use_template": "temperature", "min": 0, "max": 1},
            {"name": "top_p", "use_template": "top_p", "min": 0.01, "max": 1},
        ],
        "pricing": {
            "input": str(item["input_price_per_million"]),
            "output": str(item["output_price_per_million"]),
            "unit": "0.000001",
            "currency": item["currency"],
        },
    }


def sync(snapshot: Path) -> None:
    catalog = json.loads(snapshot.read_text(encoding="utf-8"), parse_float=Decimal)["data"]
    models = [definition(x) for x in catalog if x["model_type"] == "chat"]
    if not models or len({m["model"].lower() for m in models}) != len(models):
        raise ValueError("Empty catalog or duplicate model IDs")
    position = ["auto"] + [m["model"] for m in models]
    stale = {p.stem for p in TARGET.glob("*.yaml")} - set(position) - {"_position"}
    if stale:
        raise ValueError(f"Review retired definitions before removing them: {sorted(stale)}")
    for model in models:
        (TARGET / (model["model"] + ".yaml")).write_text(
            yaml.safe_dump(model, sort_keys=False, allow_unicode=True), encoding="utf-8"
        )
    (TARGET / "_position.yaml").write_text(yaml.safe_dump(position), encoding="utf-8")
    print(f"{len(models)} chat models plus Auto")


if __name__ == "__main__":
    sync(Path(sys.argv[1]))
