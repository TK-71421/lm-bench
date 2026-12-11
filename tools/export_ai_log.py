"""Export this project's Claude Code conversations to CSE_3300_AI_LOG.md.

Keeps the user's prompts and the assistant's written replies, in order, with timestamps.
Tool calls/results, system reminders, and subagent transcripts are left out (they are
mechanical, and huge). Re-run any time to bring the log up to date:

    python tools/export_ai_log.py
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
# Claude Code stores transcripts per project folder; the folder name is the repo path with
# separators replaced by "-".
PROJECT_KEY = re.sub(r"[^A-Za-z0-9]", "-", str(REPO))
TRANSCRIPTS = Path.home() / ".claude" / "projects" / PROJECT_KEY

STRIP = [
    re.compile(r"<system-reminder[^>]*>.*?</system-reminder[^>]*>", re.S),
    re.compile(r"<ide_[a-z_]+>.*?</ide_[a-z_]+>", re.S),
    re.compile(r"<command-[a-z-]+>.*?</command-[a-z-]+>", re.S),
    re.compile(r"<local-command-[a-z-]+>.*?</local-command-[a-z-]+>", re.S),
]
PASTE = re.compile(r"<pasted_content[^>]*>(.*?)</pasted_content[^>]*>", re.S)


def clean(text: str) -> str:
    for rx in STRIP:
        text = rx.sub("", text)
    text = PASTE.sub(
        lambda m: "\n> *(pasted)*\n" + "\n".join("> " + ln for ln in m.group(1).strip().splitlines()), text
    )
    return text.strip()


def user_text(msg: dict) -> str:
    content = msg.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list) and not any(b.get("type") == "tool_result" for b in content):
        return "\n".join(b.get("text", "") for b in content if b.get("type") == "text")
    return ""


def entries(path: Path):
    seen: set[tuple] = set()
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            d = json.loads(line)
            if d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
                continue
            kind, msg, ts = d.get("type"), d.get("message") or {}, d.get("timestamp", "")
            if kind == "user":
                text = clean(user_text(msg))
                if text and not text.startswith("[SYSTEM NOTIFICATION"):
                    yield ts, "user", text
            elif kind == "assistant":
                for block in msg.get("content") or []:
                    if block.get("type") != "text" or not block.get("text", "").strip():
                        continue
                    key = (msg.get("id"), block["text"])
                    if key in seen:
                        continue
                    seen.add(key)
                    yield ts, "assistant", block["text"].strip()


# Infrastructure details that don't belong in a public log: EC2 hostnames, instance ids and
# public IP addresses. Loopback and 0.0.0.0 stay, since they're part of the explanations.
REDACTIONS = [
    (re.compile(r"ec2-[0-9-]+\.[a-z0-9-]+\.compute\.amazonaws\.com"), "<ec2-host>"),
    (re.compile(r"\bi-0[0-9a-f]{8,17}\b"), "<instance-id>"),
    (re.compile(r"\b(?!127\.0\.0\.1\b)(?!0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip-address>"),
]


def redact(text: str) -> str:
    for pattern, replacement in REDACTIONS:
        text = pattern.sub(replacement, text)
    return text


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=REPO / "CSE_3300_AI_LOG.md")
    ap.add_argument("--transcripts", type=Path, default=TRANSCRIPTS)
    args = ap.parse_args()

    rows = sorted(e for f in args.transcripts.glob("*.jsonl") for e in entries(f))
    out = [
        "# AI Log: CSE 3300 Creative Project",
        "",
        "Conversation with Claude Code (Anthropic), exported from the local transcripts by",
        "`tools/export_ai_log.py`. Prompts and written replies only; tool calls, file edits and",
        "command output are omitted (the resulting code is in the git history).",
        "",
    ]
    day = None
    for ts, who, text in rows:
        when = datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone() if ts else None
        if when and when.date() != day:
            day = when.date()
            out += ["", f"## {day.isoformat()}", ""]
        stamp = when.strftime("%H:%M") if when else ""
        if who == "user":
            out += [f"### Prompt ({stamp})", "", text, ""]
        else:
            out += [f"**Claude ({stamp}):**", "", text, ""]
    args.out.write_text(redact("\n".join(out).rstrip() + "\n"), encoding="utf-8")
    print(f"wrote {args.out} ({sum(1 for r in rows if r[1] == 'user')} prompts, {len(rows)} entries)")


if __name__ == "__main__":
    main()
