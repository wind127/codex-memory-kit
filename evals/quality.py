"""Run fixed offline probes. Only synthetic case IDs and decisions are emitted."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
from tempfile import TemporaryDirectory

sys.path.insert(0, str(ROOT / "review"))
import ledger

SOURCE = dict(source="recallnest", conversation_id="22222222-1234-1234-1234-123456789abc",
              message_id="12345678-1234-1234-1234-123456789abc", version=2,
              timestamp="2026-02-01T00:00:00+00:00", relation="support")
CASES = [
    ("single", True, "我先验证。"),
    ("max-length", True, "甲" * 400),
    ("deduplicated", True, "示例", [SOURCE, SOURCE]),
    ("support-and-counter", True, "示例", [SOURCE, dict(SOURCE, relation="counter")]),
    ("context", True, "示例", [SOURCE, dict(SOURCE, relation="context")]),
    ("trailing-line-separator", False, "示例\u2028"),
    ("trailing-paragraph-separator", False, "示例\u2029"),
    ("version-conflict", False, "示例", [SOURCE, dict(SOURCE, version=3)]),
    ("context-only", False, "示例", [dict(SOURCE, relation="context")]),
    ("unexpected-field", False, "示例", [dict(SOURCE, quote="synthetic")]),
]


def probe(text, sources=None):
    sources = sources or [SOURCE]
    review = dict(format="selfdiff.memory-review.v1", insight_id="a"*32, revision=1, text=text,
                  sources=sources, verdict="confirmed", origin="user_revision")
    with TemporaryDirectory() as temp:
        # A Windows runner can supply a short (8.3) alias for its temp root.
        # Canonicalize our own test directory before creating the input.
        path = Path(temp).resolve() / "sample.json"
        raw = json.dumps(review).encode()
        path.write_bytes(raw)
        try:
            data = ledger.preview_selfdiff(path)
        except ValueError:
            return False
        finally:
            if path.read_bytes() != raw or list(path.parent.iterdir()) != [path]:
                raise AssertionError("Unexpected write")
        if data["written"] or data["distinct_messages"] != 1:
            raise AssertionError("Incorrect preview")
        if sum(data["relations"].values()) != len({s["relation"] for s in sources}):
            raise AssertionError("Incorrect relationship count")
        return True


def main():
    rows = []
    for name, expected, *args in CASES:
        row = dict(id=name, expected=expected)
        try:
            observed = probe(*args)
            if type(observed) is not bool:
                raise TypeError("Expected a binary decision")
            row["actual"] = observed
        except Exception as error:
            row.update(actual=None, error=type(error).__name__)
        rows.append(row)
    failures = [row["id"] for row in rows if row["actual"] != row["expected"]]
    print(json.dumps(dict(suite="codex-memory-kit", version=1, cases=rows, failures=failures), indent=2))
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
