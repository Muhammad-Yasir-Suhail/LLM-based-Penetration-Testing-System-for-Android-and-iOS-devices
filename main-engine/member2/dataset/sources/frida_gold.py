"""Mine REAL Frida fix commits into a held-out "gold" validation set (Option B).

Fully real before->after pairs: for each commit whose message looks like a fix and whose
diff touches a ``.js`` file, reconstruct the file's before and after contents. These are
genuine human fixes to real scripts - the honest validation set that complements the
fault-injected training core.

You run it on a LOCAL clone of a permissively-licensed Frida repo, e.g.:

    git -C ~/data/0xdea-frida log -p --unified=100000 --no-color -- '*.js' > hist.txt
    python -m member2.dataset.sources.frida_gold hist.txt --source "0xdea/frida-scripts (MIT)" -o gold.jsonl

It parses ``git log -p`` output (stdlib only); it does not run git or clone anything.
"""

from __future__ import annotations

import re
from typing import Any, Iterable

FIX_KEYWORDS = re.compile(r"\b(fix|bug|error|broken|crash|repair|correct|patch|issue|fail)\w*", re.I)
_COMMIT = re.compile(r"^commit [0-9a-f]{7,40}", re.M)


def _split_commits(log_text: str) -> list[str]:
    starts = [m.start() for m in _COMMIT.finditer(log_text)]
    if not starts:
        return []
    starts.append(len(log_text))
    return [log_text[starts[i]:starts[i + 1]] for i in range(len(starts) - 1)]


def _commit_message(block: str) -> str:
    # lines indented by 4 spaces after the header form the message
    msg = [ln[4:] for ln in block.splitlines() if ln.startswith("    ")]
    return "\n".join(msg).strip()


def _reconstruct(diff_lines: list[str]) -> tuple[str, str]:
    """From a single file's unified-diff hunk lines, rebuild before/after text."""
    before, after = [], []
    for ln in diff_lines:
        if ln.startswith("+"):
            after.append(ln[1:])
        elif ln.startswith("-"):
            before.append(ln[1:])
        elif ln.startswith(" "):
            before.append(ln[1:])
            after.append(ln[1:])
    return "\n".join(before).strip(), "\n".join(after).strip()


def parse_git_log(log_text: str, source: str) -> list[dict[str, Any]]:
    """Return real before->after repair examples from `git log -p` output."""
    out: list[dict[str, Any]] = []
    for block in _split_commits(log_text):
        msg = _commit_message(block)
        if not FIX_KEYWORDS.search(msg):
            continue
        sha_m = re.search(r"^commit ([0-9a-f]{7,40})", block)
        sha = sha_m.group(1)[:12] if sha_m else "?"
        # split the block into per-file diffs
        file_chunks = re.split(r"(?m)^diff --git ", block)[1:]
        for chunk in file_chunks:
            path_m = re.search(r"b/(\S+\.js)\b", chunk)
            if not path_m:
                continue
            hunk_lines = []
            in_hunk = False
            for ln in chunk.splitlines():
                if ln.startswith("@@"):
                    in_hunk = True
                    continue
                if in_hunk and (ln.startswith(("+", "-", " "))) and not ln.startswith(("+++", "---")):
                    hunk_lines.append(ln)
            before, after = _reconstruct(hunk_lines)
            if not before or not after or before == after:
                continue
            path = path_m.group(1)
            out.append({
                "task": "frida_repair",
                "fault_class": "real_commit_fix",
                "method": "mined_git_commit",
                "source": source,
                "source_script": f"{path}@{sha}",
                "input": {"error": f"(real fix from commit {sha}: {msg.splitlines()[0][:120]})",
                          "broken_script": before, "fault_class": "real_commit_fix"},
                "output": {"fixed_script": after, "fault_class": "real_commit_fix"},
                "messages": [
                    {"role": "system", "content": "You are the Main Engine's Frida repair assistant. Fix the broken Frida hook."},
                    {"role": "user", "content": f"Fix this Frida script (real reported issue: {msg.splitlines()[0][:120]}):\n\n```javascript\n{before}\n```"},
                    {"role": "assistant", "content": f"```javascript\n{after}\n```"},
                ],
            })
    return out


if __name__ == "__main__":
    import argparse
    import json

    ap = argparse.ArgumentParser(description="Mine real Frida fix commits from `git log -p` output into gold pairs")
    ap.add_argument("log_file", help="file containing `git log -p --unified=100000 -- '*.js'` output")
    ap.add_argument("--source", required=True, help='provenance label, e.g. "0xdea/frida-scripts (MIT)"')
    ap.add_argument("-o", "--out", default=None)
    args = ap.parse_args()

    with open(args.log_file, "r", encoding="utf-8", errors="replace") as f:
        pairs = parse_git_log(f.read(), args.source)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            for ex in pairs:
                f.write(json.dumps(ex, ensure_ascii=False) + "\n")
        print(f"Wrote {len(pairs)} real fix pairs -> {args.out}")
    else:
        print(f"Parsed {len(pairs)} real fix pairs")
