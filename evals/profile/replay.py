"""Reproduce historical synthetic scores in scratch directories without switching branches."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
VERSIONS = {
    "base": ("950c9f5ddb08713878b21ac6a42181d7a38d4ad2",
             "2ad6ee516bdf3c05585eacef9bad576ca4ed5b9051a438ad272f7acb647178a7"),
    "first": ("c15ad7ef3be94a517ce6e6219ba2d7a883b28222",
              "e21f53abd34ef366480d108be517ea993c5e93e82f9ee6f1d37673ddfe0cdfdb"),
    "second": ("3a782e18c141978ff70d056aaa8af14467541dbb",
               "dbc2d17f4957b83d338111950f9cdc7ba913dc23822758f25da6960b3a905478"),
    "third": ("f565150f69e5a420c7cb18b84f1a5c29749b5523",
              "76f4415b27f61afbe46d26c9b66724e504c7db7b5150232f70b8d769a6c3aa5c"),
}


def replay(version, corpus):
    revision, digest = VERSIONS[version]
    source = subprocess.check_output(
        ["git", "--no-replace-objects", "show", revision + ":obsidian/profile_report.py"],
        cwd=HERE, stderr=subprocess.PIPE, timeout=60)
    if sha256(source).hexdigest() != digest:
        raise ValueError()
    with TemporaryDirectory() as work:
        root = Path(work).resolve()
        cli = root / "obsidian" / "profile_report.py"
        runner = root / "evals" / "profile" / "benchmark.py"
        cli.parent.mkdir()
        runner.parent.mkdir(parents=True)
        cli.write_bytes(source)
        runner.write_bytes((HERE / "benchmark.py").read_bytes())
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(runner), "--json",
             "--cases", str(HERE / (corpus + ".json"))],
            cwd=root, capture_output=True, timeout=600)
        # Some historical versions intentionally fail the unchanged quality gates.
        if proc.returncode not in (0, 1) or proc.stderr:
            raise ValueError()
        result = json.loads(proc.stdout)
        if result["errors"]:
            print(json.dumps(result["errors"]), file=sys.stderr)
            raise ValueError()
        if proc.returncode != int(not result["passed"]):
            raise ValueError()
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="also replay the first run of each regression set")
    args = parser.parse_args()
    pairs = [("base", "paired"), ("third", "paired")]
    if args.history:
        pairs += [("base", "cases"), ("first", "holdout"), ("second", "validation")]
    for version, corpus in pairs:
        try:
            r = replay(version, corpus)
            print(json.dumps(dict(version=version, cases=corpus, passed=r["passed"],
                                  checks=sum(r["checks"].values()), false_alarms=r["false_alarms"],
                                  micro=r["micro"], languages=r["languages"], topics=r["topics"],
                                  gates=r["gates"])), flush=True)
        except (OSError, subprocess.SubprocessError, ValueError, KeyError):
            sys.exit("Replay failed. Check for complete Git history, matching files and valid CLI output.")


if __name__ == "__main__":
    main()
