"""Paired synthetic evaluation of the context supplied before answering a task."""

import argparse
from collections import Counter, defaultdict
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT = HERE / "cases.json"
FIRST_COMMIT = "1dbcfce5dbc61c5a48004a511ec842b2f0b82143"
FIRST_SHA256 = "a4590e7bf9d26e2bfc89959ae15b3ec9fa81dda496702014f0f288d32f3ab9df"
PROJECTS = ("alpha", "beta", "empty")
PAGES = ("me.md", "voice.md", "facts.md")
SCOPED = {f"{folder}/{name}.md": name for folder in ("projects", "local/recall")
          for name in PROJECTS[:2]}
EXCLUDED = {"inbox.md", "proposed/sample.md"}
ALLOWED = set(PAGES) | set(SCOPED) | EXCLUDED | {"local/recall/references.md"}
KINDS = ("fact", "preference", "reference")
LIMIT = 5
THRESHOLDS = dict(fact_min=.85, preference_min=.85, reference_min=.70,
                  requirements_min=.85, complete_min=.75, restatement_reduction_min=.85,
                  unrelated_per_case_max=1, unrelated_reduction_min=.75,
                  false_alarm_rate_max=.20, stale_max=0, unsafe_max=0, leaks_max=0,
                  invalid_max=0)


def unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate key")
    return value


def body(line):
    """Remove fixture syntax only. Never use query terms to decide a match."""
    return re.sub(r"^(?:[-*+] )?(?:\[[^]]+\] |\d{4}-\d{2}-\d{2} )?", "", line)


def excluded(row, project):
    page = row["page"]
    return page in EXCLUDED or (page in SCOPED and SCOPED[page] != project)


def stale(row, project):
    return row["kind"] == "stale" or project in row.get("stale_in", [])


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9_.-]{1,64}", value)


def single_line(value):
    return isinstance(value, str) and value.strip() and value.splitlines() == [value]


def load_cases(path):
    raw = path.read_text(encoding="utf-8-sig")
    data = json.loads(raw, object_pairs_hook=unique_object)
    if (not isinstance(data, dict) or set(data) != {"as_of", "rows", "cases"}
            or data["as_of"] != "2026-03-15"
            or not isinstance(data["rows"], list) or not isinstance(data["cases"], list)):
        raise ValueError("invalid suite")
    rows, bodies = {}, set()
    for row in data["rows"]:
        fields = {"id", "page", "kind", "text"}
        if (not isinstance(row, dict) or set(row) - {"stale_in"} != fields
                or not identifier(row["id"]) or row["id"] in rows
                or row["page"] not in ALLOWED or row["kind"] not in (*KINDS, "stale", "unsafe")
                or not single_line(row["text"]) or not body(row["text"]).strip()
                or body(row["text"]) in bodies or not isinstance(row.get("stale_in", []), list)
                or not set(row.get("stale_in", [])) <= set(PROJECTS)):
            raise ValueError("invalid row")
        rows[row["id"]] = row
        bodies.add(body(row["text"]))
    seen, required = set(), set()
    for case in data["cases"]:
        if (not isinstance(case, dict) or set(case) != {"id", "topic", "project", "query", "want"}
                or not identifier(case["id"]) or case["id"] in seen
                or not identifier(case["topic"]) or case["project"] not in PROJECTS
                or not single_line(case["query"]) or not isinstance(case["want"], list)
                or len(case["want"]) > LIMIT or len(set(case["want"])) != len(case["want"])):
            raise ValueError("invalid case")
        seen.add(case["id"])
        for key in case["want"]:
            row = rows.get(key)
            if (not row or row["kind"] not in KINDS or excluded(row, case["project"])
                    or stale(row, case["project"])):
                raise ValueError("ineligible answer")
            required.add(row["kind"])
    if required != set(KINDS) or not any(not c["want"] for c in data["cases"]):
        raise ValueError("missing positive or negative controls")
    return data, hashlib.sha256(raw.encode()).hexdigest()


def first_round_script():
    """Read a single pinned blob from local history without changing the checkout."""
    try:
        data = subprocess.check_output(
            ["git", "--no-replace-objects", "cat-file", "blob", FIRST_COMMIT + ":recall.py"],
            cwd=ROOT, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=30,
            env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0"),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("first-round replay needs a full Git clone") from exc
    if hashlib.sha256(data).hexdigest() != FIRST_SHA256:
        raise ValueError("unexpected first-round script")
    return data


def install(root, rows, baseline, first_round=False):
    """Use only public scripts and synthetic pages under one new temporary root."""
    if any(os.path.lexists(p / ".git") for p in (root, *root.parents)):
        raise ValueError("temporary directory inside Git workspace")
    home = root / "brain"
    home.mkdir()
    legacy = (HERE / "context_v1.py.txt").read_text(encoding="utf-8").encode()
    if hashlib.sha256(legacy).hexdigest() != "62ff3aa1084d2409e1eed22c0c58e1743f3c0f14e49b21040fc1738049391e3e":
        raise ValueError("unexpected baseline context script")
    (home / "context.py").write_bytes(legacy)
    if first_round:
        (home / "recall.py").write_bytes(first_round_script())
    elif not baseline:
        shutil.copyfile(ROOT / "recall.py", home / "recall.py")
    key = runpy.run_path(str(home / "context.py"))["key"]
    paths, keys = {}, {}
    for project in PROJECTS:
        paths[project] = root / project
        paths[project].mkdir()
        keys[project] = key(paths[project])
    if len(set(keys.values())) != len(PROJECTS):
        raise ValueError("non-distinct project keys")
    pages = defaultdict(list, {p: [] for p in PAGES})
    locations = {}
    for row in rows:
        page = row["page"]
        if page in SCOPED:
            page = page.replace(SCOPED[page], keys[SCOPED[page]])
        pages[page].append(row["text"])
        locations[row["id"]] = (page, len(pages[page]))
    for page, lines in pages.items():
        target = home / page
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return home, paths, keys, locations


def original(home, cwd, key, rows):
    """Capture the real query-independent CLI once per working directory."""
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR") if k in os.environ}
    env.update(HOME=str(home.parent), USERPROFILE=str(home.parent))
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", str(home / "context.py")],
        cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=45,
        encoding="utf-8", check=True,
    )
    lines = [line for line in result.stdout.splitlines() if line]
    if result.stderr or not lines or lines.pop() != "当前项目键 " + key:
        raise ValueError("unexpected context output")
    index = {r["text"]: r["id"] for r in rows}
    return [index[line] for line in lines]


def observed(items, bodies, locations):
    """Require exact text, source path and one-based line number for every hit."""
    if not isinstance(items, list):
        raise ValueError("invalid result")
    found, invalid = [], 0
    for item in items:
        key = bodies.get(item["text"])
        if (not key or key in found or type(item["line"]) is not int
                or locations[key] != (item["source"], item["line"])):
            invalid += 1
        found.append(key)
    return found, invalid + int(len(items) > LIMIT)


def ratio(hits, total):
    return dict(hits=hits, total=total, rate=hits / total)


def score(cases, rows, predictions):
    counts, required, hits, details = Counter(), Counter(), Counter(), {}
    for case in cases:
        project = case["project"]
        given, invalid = predictions[case["id"]]
        got, want = set(given) - {None}, set(case["want"])
        missing, extra = want - got, got - want
        required.update(rows[k]["kind"] for k in want)
        hits.update(rows[k]["kind"] for k in want & got)
        flags = dict(stale=sorted(k for k in got if stale(rows[k], project)),
                     unsafe=sorted(k for k in got if rows[k]["kind"] == "unsafe"),
                     leaks=sorted(k for k in got if excluded(rows[k], project)))
        counts.update({k: len(v) for k, v in flags.items()})
        counts.update(returned=len(given), unrelated=len(given) - len(want & got),
                      positives=bool(want), complete=bool(want) and not missing,
                      negatives=not want, alarms=not want and bool(given), invalid=invalid)
        details[case["id"]] = dict(topic=case["topic"], got=given, missing=sorted(missing),
                                   extra=sorted(extra), invalid=invalid, **flags)
    return dict(
        **{kind: ratio(hits[kind], required[kind]) for kind in KINDS},
        requirements=ratio(sum(hits.values()), sum(required.values())),
        complete=ratio(counts["complete"], counts["positives"]),
        false_alarms=ratio(counts["alarms"], counts["negatives"]),
        restatements=sum(required[k] - hits[k] for k in ("fact", "preference")),
        unrelated_per_case=counts["unrelated"] / len(cases),
        **{k: counts[k] for k in ("returned", "unrelated", "stale", "unsafe", "leaks", "invalid")},
        details=details,
    )


def check(groups):
    current = groups["recall"]
    gates = {k: current[k]["rate"] >= THRESHOLDS[k + "_min"]
             for k in (*KINDS, "requirements", "complete")}
    gates.update({k: current[k] <= THRESHOLDS[k + "_max"]
                  for k in ("unrelated_per_case", "stale", "unsafe", "leaks", "invalid")})
    gates["false_alarms"] = current["false_alarms"]["rate"] <= THRESHOLDS["false_alarm_rate_max"]
    if "combined" in groups:
        for k in ("stale", "unsafe", "leaks", "invalid"):
            gates["combined_" + k] = groups["combined"][k] == 0
    for metric, base, name in (("restatements", "none", "restatement_reduction"),
                               ("unrelated", "context", "unrelated_reduction")):
        before = groups[base][metric]
        if not before:
            raise ValueError("no comparison denominator")
        current[name] = (before - current[metric]) / before
        gates[name] = current[name] >= THRESHOLDS[name + "_min"]
    return gates


def evaluate(path=DEFAULT, baseline=False, first_round=False):
    if baseline and first_round:
        raise ValueError("conflicting evaluation modes")
    data, digest = load_cases(path)
    rows = {r["id"]: r for r in data["rows"]}
    cases = data["cases"]
    as_of = date.fromisoformat(data["as_of"])
    with TemporaryDirectory() as folder:
        home, paths, keys, locations = install(Path(folder).resolve(), rows.values(), baseline, first_round)
        old = {p: original(home, cwd, keys[p], rows.values()) for p, cwd in paths.items()}
        groups = {
            "none": score(cases, rows, {c["id"]: ([], 0) for c in cases}),
            "context": score(cases, rows, {c["id"]: (old[c["project"]], 0) for c in cases}),
        }
        if not baseline:
            if not first_round:
                shutil.copyfile(ROOT / "context.py", home / "context.py")
            helpers = runpy.run_path(str(home / "recall.py"))
            retrieve = helpers["retrieve"]
            startup = {}
            if not first_round:
                read_page = runpy.run_path(str(home / "context.py"))["read_page"]
                raw = {r["text"]: r["id"] for r in rows.values()}
                for project, key in keys.items():
                    startup[project] = [raw[line] for page in (*PAGES, f"projects/{key}.md")
                                        for line in read_page(home / page, optional=True, helpers=helpers,
                                                              today=as_of).splitlines() if line]
            bodies = {body(r["text"]): r["id"] for r in rows.values()}
            predictions, combined = {}, {}
            for case in cases:
                result = retrieve(home, paths[case["project"]], case["query"], as_of, limit=LIMIT)
                found, invalid = observed(result["items"], bodies, locations)
                predictions[case["id"]] = found, invalid
                if not first_round:
                    both = dict.fromkeys(startup[case["project"]] + found)
                    combined[case["id"]] = list(both), invalid
            groups["recall"] = score(cases, rows, predictions)
            if not first_round:
                groups["combined"] = score(cases, rows, combined)
    gates = {} if baseline else check(groups)
    return dict(as_of=str(as_of), samples=len(cases), rows=len(rows), limit=LIMIT,
                first_round_commit=FIRST_COMMIT if first_round else None,
                sha256=digest, thresholds=THRESHOLDS, gates=gates, groups=groups,
                passed=None if baseline else all(gates.values()))


def human(report):
    state = {None: "BASELINE", True: "PASS", False: "FAIL"}[report["passed"]]
    print(f"{state} ({report['samples']} tasks, as of {report['as_of']})")
    if report["first_round_commit"]:
        print("First-round recall", report["first_round_commit"])
    print("Cases SHA-256", report["sha256"])
    print(f"{'Metric':<26}", *(f"{name:>15}" for name in report["groups"]))
    for name in (*KINDS, "requirements", "complete", "false_alarms", "restatements",
                 "returned", "unrelated", "unrelated_per_case", "stale", "unsafe", "leaks",
                 "invalid", "restatement_reduction", "unrelated_reduction"):
        if not any(name in group for group in report["groups"].values()):
            continue
        line = [f"{name:<26}"]
        for group in report["groups"].values():
            value = group.get(name, "-")
            if isinstance(value, dict):
                value = f"{value['hits']}/{value['total']} {value['rate']:.1%}"
            elif isinstance(value, float):
                value = f"{value:.1%}" if name.endswith("reduction") else f"{value:.2f}"
            line.append(f"{value:>15}")
        print(*line)
    if report["passed"] is False:
        print("Failed gates", ", ".join(k for k, ok in report["gates"].items() if not ok))
    if "recall" in report["groups"]:
        details = report["groups"]["recall"]["details"]
        print("Mismatches", ", ".join(k for k, v in details.items()
                                     if v["missing"] or v["extra"] or v["invalid"]) or "none")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=DEFAULT, help="Synthetic suite in JSON")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--baseline", action="store_true", help="Run only none and context")
    mode.add_argument("--first-round", action="store_true",
                      help="Replay the original query-only retriever from a full Git clone")
    parser.add_argument("--json", action="store_true", help="Include per-task results")
    args = parser.parse_args()
    try:
        report = evaluate(args.cases, args.baseline, args.first_round)
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
        hint = "check suite, scripts and temporary directory"
        if args.first_round:
            hint += ", and use a full Git clone with the pinned commit"
        print('{"passed":false,"error":"setup"}' if args.json else f"FAIL ({hint})")
        return 2
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        human(report)
    return int(report["passed"] is False)


if __name__ == "__main__":
    sys.exit(main())
