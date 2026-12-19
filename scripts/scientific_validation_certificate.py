"""Bind a separate audit certificate to the freshly executed acceptance suite."""
import argparse
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from electrochem.verification import provenance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("junit", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--tested-revision", required=True)
    args = parser.parse_args()
    rows = {}
    for case in ET.parse(args.junit).iter("testcase"):
        if case.get("classname") != "tests.test_mvp03_acceptance" and not case.get("classname", "").endswith(".test_mvp03_acceptance"):
            continue
        match = re.match(r"test_(A\d{2})_", case.get("name", ""))
        if match is None:
            continue
        code = match[1]
        if code in rows:
            raise ValueError(f"Duplicate acceptance ID: {code}")
        skip = case.find("skipped")
        failure = case.find("failure")
        error = case.find("error")
        state = "PASSED"
        if skip is not None:
            reason = skip.get("message", "")
            state = "NOT_APPLICABLE" if code == "A15" and "graded mesh" in reason else "FAILED"
        elif failure is not None or error is not None:
            state = "FAILED"
        rows[code] = {"status": state, "test": case.get("name"), "runtime_s": float(case.get("time", "0")),
                      "skip_reason": skip.get("message") if skip is not None else None}
    expected = {f"A{i:02}" for i in range(1, 21)}
    complete = set(rows) == expected and all(
        x["status"] == "PASSED" or (k == "A15" and x["status"] == "NOT_APPLICABLE")
        for k, x in rows.items()
    )
    result = {**provenance(), "source_commit": args.tested_revision, "acceptance": rows,
              "all_mandatory_passed": complete, "junit": str(args.junit),
              "junit_sha256": hashlib.sha256(args.junit.read_bytes()).hexdigest()}
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print("Mandatory acceptance IDs satisfied", sum(x["status"] == "PASSED" for x in rows.values()),
          "conditional skips", sum(x["status"] == "NOT_APPLICABLE" for x in rows.values()))
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
