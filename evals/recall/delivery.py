"""Score shuffled three-way answers from anonymous binary judgements only.

Pass a JSON array on stdin. Keep briefs, outputs and the answer key private.
"""
import json
import sys

GROUPS = ("none", "context", "recall")


def score(rows):
    if not isinstance(rows, list) or not 1 <= len(rows) <= 1000:
        raise ValueError()
    totals = {g: {"met": 0, "complete": 0} for g in GROUPS}
    count = disagreements = 0
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"order", "ratings"}:
            raise ValueError()
        order, ratings = row["order"], row["ratings"]
        if not isinstance(order, list) or sorted(order) != sorted(GROUPS):
            raise ValueError()
        if not isinstance(ratings, list) or len(ratings) != 2:
            raise ValueError()
        if not all(isinstance(r, list) and len(r) == 3 for r in ratings):
            raise ValueError()
        width = len(ratings[0][0])
        if not 1 <= width <= 32 or not all(isinstance(bits, str) and len(bits) == width
                                             and set(bits) <= {"0", "1"}
                                             for r in ratings for bits in r):
            raise ValueError()
        count += width
        for position, group in enumerate(order):
            a, b = (r[position] for r in ratings)
            hits = sum(x == y == "1" for x, y in zip(a, b))
            disagreements += sum(x != y for x, y in zip(a, b))
            totals[group]["met"] += hits
            totals[group]["complete"] += int(hits == width)
    return {"tasks": len(rows), "criteria_per_group": count, "disagreements": disagreements,
            "judgements_compared": count * 3, "groups": totals}


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError()
    return result


def main():
    try:
        raw = sys.stdin.buffer.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError()
        rows = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
        print(json.dumps(score(rows), sort_keys=True))
    except (ValueError, KeyError, TypeError, RecursionError, OSError):
        sys.exit("格式不符。请仅提交每题的分组顺序和两份独立的二元评分。")


if __name__ == "__main__":
    main()
