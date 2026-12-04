"""Require a stable, human-readable representation of the example data."""
import json
from pathlib import Path

path = Path(__file__).resolve().parents[1] / "examples" / "greeting.json"
raw = path.read_bytes()
canonical = json.dumps(json.loads(raw), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
if raw != canonical.encode():
    raise SystemExit("examples/greeting.json must use sorted keys, two-space indentation and a final newline")
