"""Convert a Claude Code session JSONL into a readable Markdown transcript.

Usage:
    python jsonl_to_md.py interview_prep_session.jsonl interview_prep_session.md
"""

import json
import re
import sys
from pathlib import Path


SYSTEM_TAG_RE = re.compile(r"<(system-reminder|ide_opened_file|ide_selection|task-notification|command-name|command-message|command-args)[^>]*>.*?</\1>", re.DOTALL)
SELF_CLOSING_TAG_RE = re.compile(r"<(system-reminder|ide_opened_file|ide_selection|task-notification)[^/]*/>", re.DOTALL)


def clean_text(txt: str) -> str:
    txt = SYSTEM_TAG_RE.sub("", txt)
    txt = SELF_CLOSING_TAG_RE.sub("", txt)
    return txt.strip()


def extract_text(content) -> str:
    """Pull plain text out of a message content field (str or list of blocks)."""
    if isinstance(content, str):
        return clean_text(content)
    if not isinstance(content, list):
        return ""
    parts = []
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = block.get("type")
        if btype == "text":
            parts.append(clean_text(block.get("text", "")))
        elif btype == "tool_use":
            name = block.get("name", "tool")
            parts.append(f"_[tool call: **{name}**]_")
        elif btype == "tool_result":
            # Skip tool results entirely — too noisy for a transcript
            continue
    return "\n\n".join(p for p in parts if p)


def convert(src: Path, dst: Path) -> None:
    turns = []
    with src.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if d.get("type") not in ("user", "assistant"):
                continue
            msg = d.get("message") or {}
            role = msg.get("role")
            if role not in ("user", "assistant"):
                continue
            text = extract_text(msg.get("content"))
            if not text:
                continue
            # Skip pure tool-call assistant turns (no prose left)
            if role == "assistant" and text.startswith("_[tool call") and "\n" not in text:
                continue
            turns.append((role, text, d.get("timestamp", "")))

    lines = [
        "# Interview Prep Session — GLP-1 Agent Demo",
        "",
        f"Source: `{src.name}`  ",
        f"Turns: {len(turns)}",
        "",
        "---",
        "",
    ]
    for role, text, ts in turns:
        label = "**You**" if role == "user" else "**Claude**"
        date = ts.split("T")[0] if ts else ""
        lines.append(f"### {label}  <sub>{date}</sub>")
        lines.append("")
        lines.append(text)
        lines.append("")
        lines.append("---")
        lines.append("")

    dst.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {dst} ({len(turns)} turns)")


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "interview_prep_session.jsonl"
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".md")
    convert(src, dst)
