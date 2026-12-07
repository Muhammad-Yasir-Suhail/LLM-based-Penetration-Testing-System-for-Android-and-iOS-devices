import argparse
import json
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Check production Copilot retrieval against a genuine static report")
    parser.add_argument("report", type=Path)
    parser.add_argument("--base", default="http://127.0.0.1:3000")
    parser.add_argument("--source", choices=["static", "model"], required=True)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    assert report["schema_version"] == "1.1.0"
    job = args.report.parent.name
    request = urllib.request.Request(f"{args.base}/api/copilot?id={job}", method="POST")
    with urllib.request.urlopen(request, timeout=140) as response:
        review = json.load(response)
    known = {item["id"]: item for item in report["security_indicators"]}
    assert review["source"] == args.source, review["source"]
    assert review["packageName"] == report["application"]["package_name"]
    assert review["knowledgeAvailable"] is True
    assert 0 < len(review["items"]) <= 4
    references = 0
    for item in review["items"]:
        original = known[item["id"]]
        assert item["remediation"] == original["remediation"]
        assert {entry["id"] for entry in item["locations"]} == set(original["evidence_refs"])
        knowledge = item["knowledge"]
        if knowledge:
            assert set(knowledge) == {"control", "title", "summary", "remediation"}
            assert all(knowledge.values())
            references += 1
    assert references > 0
    print(f"{args.source}: {len(review['items'])} evidence rows, {references} curated references")


if __name__ == "__main__":
    main()
