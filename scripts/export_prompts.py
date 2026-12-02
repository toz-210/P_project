#!/usr/bin/env python3
"""
Save only the prompts a person typed in one Claude Code session as Markdown
(no responses, no tool output).

Usage:
    python3 scripts/export_prompts.py [<session.jsonl>] [-o <out.md>] [--author NAME]

Without a session file it takes the most recently modified transcript of this
project under ~/.claude/projects/. Default output:
project_docs/sessions/<date>_prompts.md
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess


def project_transcripts() -> list:
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                          capture_output=True, text=True).stdout.strip() or os.getcwd()
    key = re.sub(r"[^A-Za-z0-9]", "-", root)
    return sorted(glob.glob(os.path.expanduser(f"~/.claude/projects/{key}/*.jsonl")),
                  key=os.path.getmtime)


def local_time(ts: str) -> str:
    try:
        return datetime.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone() \
            .strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return ts


def prompts(path: str) -> list:
    out, seen = [], set()
    for line in open(path, encoding="utf-8"):
        try:
            d = json.loads(line)
        except json.JSONDecodeError:
            continue
        texts, mid_turn = [], False
        if d.get("type") == "queue-operation" and d.get("operation") == "enqueue" \
                and isinstance(d.get("content"), str):
            texts, mid_turn = [d["content"]], True
        elif d.get("type") == "user" and not d.get("isMeta") and not d.get("isCompactSummary"):
            c = d.get("message", {}).get("content")
            if isinstance(c, str):
                texts = [c]
            elif isinstance(c, list):
                texts = [b.get("text", "") for b in c
                         if isinstance(b, dict) and b.get("type") == "text"]
        for t in texts:
            t = re.sub(r"<system-reminder>.*?</system-reminder>", "", t, flags=re.S).strip()
            if not t or (t.startswith("<") and not t.startswith("<pasted")) \
                    or "This session is being continued" in t \
                    or t.startswith("[Request interrupted") \
                    or "sent a new message while you were working" in t:
                continue
            t = re.sub(r"</?pasted_content[^>]*>", "---", t)
            if t in seen:
                continue
            seen.add(t)
            out.append((local_time(d.get("timestamp", "")), t, mid_turn))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("session", nargs="?")
    ap.add_argument("-o", "--output")
    ap.add_argument("--author", default=subprocess.run(
        ["git", "config", "user.name"], capture_output=True, text=True).stdout.strip())
    args = ap.parse_args()

    session = args.session or (project_transcripts() or [None])[-1]
    if not session:
        raise SystemExit("no Claude Code transcript found for this project")
    items = prompts(session)
    date = items[0][0][:10] if items else datetime.date.today().isoformat()
    output = args.output or f"project_docs/sessions/{date}_prompts.md"
    os.makedirs(os.path.dirname(output) or ".", exist_ok=True)
    with open(output, "w", encoding="utf-8") as f:
        f.write(f"# {date} 세션 프롬프트 기록 ({args.author})\n\n"
                "Claude Code 세션에서 입력한 프롬프트만 순서대로 모은 것입니다. "
                "응답과 도구 실행 결과는 빠져 있습니다. \"(작업 중 추가)\"는 Claude가 "
                "작업하는 도중에 보낸 메시지입니다. 결정된 내용은 "
                "`project_docs/decisions.md`에 있습니다.\n\n")
        for i, (ts, text, mid) in enumerate(items, 1):
            f.write(f"## {i}. {ts}" + (" (작업 중 추가)" if mid else "") + "\n\n")
            f.write("\n".join(("> " + l) if l else ">" for l in text.split("\n")) + "\n\n")
    print(f"{len(items)} prompts -> {output}")


if __name__ == "__main__":
    main()
