#!/usr/bin/env python3
"""Enforce the four iron rules on Qwen4 Max review output before adjudication.

Drops any item that: has no verbatim quote, has no locatable position, or
mentions references/citations/novelty (all B-class or hallucination-prone).

Usage:
    python3 filter.py review/raw_out/*.md --out review/filtered.md
    python3 filter.py review/raw_out/            # a directory is fine

Input: the model's saved reply per chunk (plain text or markdown).
Output: filtered.md with a KEEP table and a DISCARDED list explaining each drop.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

QUOTE = re.compile(r"[\"“]([^\"”]{8,})[\"”]")
# strong: an explicit pointer into the document
LOCATION = re.compile(
    r"(§\s*\d*|Sec(tion)?\.?\s*\d+(\.\d+)*|Fig(ure)?\.?\s*\d+|Table\s*\d+"
    r"|¶\s*\d*|para(graph)?\s*\d+|第\s*\d+\s*[节章段]|line\s+\d+)",
    re.IGNORECASE,
)
# weak: a bare section-like number, only trusted near the start of the item
WEAK_LOCATION = re.compile(r"^\(?\s*\d+(\.\d+)+\s*[),]")
B_CLASS = re.compile(
    r"(et\s+al\.?|should\s+cite|cite\s+|citation|reference[s]?|bibliograph|"
    r"novel(ty)?|prior\s+work|related\s+work|漏引|建议引用|参考文献|"
    r"should\s+be\s+published|not\s+publishable)",
    re.IGNORECASE,
)
ITEM_START = re.compile(r"^\s*(?:[-*•]|\d+[.)]|\[?C\d+[-–]\d+\]?|\(?\d+\))\s+")


def split_items(text: str) -> list[str]:
    items, cur = [], []
    for line in text.splitlines():
        if ITEM_START.match(line):
            if cur:
                items.append(" ".join(cur).strip())
            cur = [line.strip()]
        elif line.strip():
            if cur:
                cur.append(line.strip())
        else:
            if cur:
                items.append(" ".join(cur).strip())
                cur = []
    if cur:
        items.append(" ".join(cur).strip())
    return [i for i in items if i]


def strip_leading(item: str) -> str:
    return ITEM_START.sub("", item, count=1).strip()


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inputs", nargs="+", help="model output files or a directory")
    ap.add_argument("--out", default="review/filtered.md")
    args = ap.parse_args(argv)

    paths: list[Path] = []
    for arg in args.inputs:
        p = Path(arg)
        if p.is_dir():
            paths.extend(sorted(x for x in p.iterdir() if x.suffix in {".md", ".txt"}))
        elif p.is_file():
            paths.append(p)
        else:
            print(f"warning: {p} not found", file=sys.stderr)
    if not paths:
        print("error: no input files", file=sys.stderr)
        return 2

    kept: list[dict] = []
    dropped: list[tuple[str, str]] = []

    for path in paths:
        chunk = re.sub(r"\D", "", path.stem) or "00"
        cid = f"C{int(chunk):02d}"
        text = path.read_text(encoding="utf-8", errors="replace")
        if "NO_ISSUES" in text and not QUOTE.search(text):
            continue
        for n, raw in enumerate(split_items(text), 1):
            body = strip_leading(raw)
            quotes = QUOTE.findall(body)
            loc = LOCATION.search(body)
            if not loc:
                weak = WEAK_LOCATION.search(body[:40])
                loc = weak
            if B_CLASS.search(body):
                dropped.append((f"{cid}-{n}", "越界（引用/新颖性等 B 类）"))
                continue
            if not quotes:
                dropped.append((f"{cid}-{n}", "无逐字引用"))
                continue
            if not loc:
                dropped.append((f"{cid}-{n}", "无位置标记"))
                continue
            comment = body.replace(f'"{quotes[0]}"', "…", 1).replace(f"“{quotes[0]}”", "…", 1)
            comment = re.sub(r"^…\s*(\([^)]{0,60}\))?\s*", "", comment)
            comment = re.sub(r"^\(?\s*(§|Sec|Fig|Table|¶|para)[^)]{0,40}\)?\s*", "", comment)
            kept.append(
                {
                    "id": f"{cid}-{n}",
                    "location": loc.group(0).strip(),
                    "quote": quotes[0],
                    "comment": comment.strip(),
                    "item": body,
                    "source": path.name,
                }
            )

    lines = [
        "# Filtered review candidates",
        "",
        f"kept: {len(kept)}   dropped: {len(dropped)}   files: {len(paths)}",
        "",
        "## KEEP — 待强模型裁定",
        "",
        "| ID | 位置 | 原文 | 意见 | 判定 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for k in kept:
        comment = k["comment"].replace("|", "\\|")
        quote = k["quote"].replace("|", "\\|")
        if len(quote) > 70:
            quote = quote[:67] + "..."
        if len(comment) > 160:
            comment = comment[:157] + "..."
        lines.append(f"| {k['id']} | {k['location']} | \"{quote}\" | {comment} | |")

    lines += ["", "## DISCARDED", ""]
    if dropped:
        for did, why in dropped:
            lines.append(f"- {did} — {why}")
    else:
        lines.append("- (none)")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"kept {len(kept)}, dropped {len(dropped)} -> {out}")
    reasons: dict[str, int] = {}
    for _, why in dropped:
        reasons[why] = reasons.get(why, 0) + 1
    for why, n in sorted(reasons.items(), key=lambda kv: -kv[1]):
        print(f"  dropped {n}: {why}")
    if kept and len(dropped) > len(kept):
        print("\nwarning: 丢弃数多于保留数，检查模型是否在违反输出契约（常见：只给意见不给原文引用）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
