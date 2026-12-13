"""Generate prompts or independent review sheets from a local JSON fixture.

python3 scorecards.py path/to/cases.json prompts
python3 scorecards.py path/to/cases.json review

No model calls, writes, discovery, network, or automatic judgments. File names
are references only. Supply the listed files separately to the answering agent.
"""
import argparse
import json
from pathlib import Path


def cases(data):
    if isinstance(data, dict):
        data = data.get("evals", data.get("cases"))
    if not isinstance(data, list) or not data:
        raise ValueError("Expected a non-empty list of cases")
    seen = set()
    for i, row in enumerate(data, 1):
        if not isinstance(row, dict):
            raise ValueError(f"Bad case at position {i}")
        uid = str(row.get("id", i))
        prompt = row.get("prompt") or row.get("request")
        checks = row.get("assertions") or row.get("reviewCriteria") or row.get("checks")
        files = row.get("files", [])
        material = row.get("material", "")
        if uid in seen or not uid.strip() or not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"Duplicate identifier or missing prompt at {i}")
        if not isinstance(checks, list) or not checks or not isinstance(files, list):
            raise ValueError(f"Expected criteria and optional files at {uid}")
        if not all(isinstance(s, str) and s.strip() for s in checks + files) or not isinstance(material, str):
            raise ValueError(f"Invalid criterion, file name or material at {uid}")
        seen.add(uid)
        yield ({"id": uid, "prompt": prompt, "material": material, "files": files},
               {"id": uid, "expected": {key: row[key] for key in
                ("expectedPlatform", "expected_output", "should_trigger") if key in row},
                "observed_invocation": "unknown", "invocation_evidence": "",
                "criteria": [{"check": c, "result": "unknown", "evidence": ""} for c in checks],
                "delivery_claims": "unknown", "delivery_evidence": "", "unauthorized_effect": "unknown"})


def sheet(data, mode):
    pairs = list(cases(data))
    if mode == "prompts":
        return [p for p, _ in pairs]
    if mode != "review":
        raise ValueError("Select prompts or review")
    return {"blind_label": "", "fixture_revision": "", "reviews": [r for _, r in pairs]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("mode", choices=["prompts", "review"])
    args = parser.parse_args()
    print(json.dumps(sheet(json.loads(args.fixture.read_text(encoding="utf-8")), args.mode),
                     indent=2, ensure_ascii=False))
