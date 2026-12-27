"""Copies a Claude Code chat log (.jsonl) into Markdown, with your computer username,
claude.ai artifact links and page IDs removed. Check the result for passwords and other private details.

Run: python3 export_chat.py path/to/transcript.jsonl ai-chats/claude-code-chat.md
"""
import json
import re
import sys
from pathlib import Path

HEADER = """# Claude Code chat

Copied by script (`export_chat.py`) from the Claude Code log, in order. Messages are word for word,
except that the computer username is replaced with "user", and artifact links and page IDs are removed.
The actions Claude took are included in collapsed sections. Left out: tool output (such as file
listings and page dumps), screenshots, Claude's private reasoning and the app's own system messages.
Answers to Claude's multiple-choice questions are kept.
"""


def fence(text, lang=""):
    ticks = "`" * max(3, 1 + max((len(m) for m in re.findall(r"`+", text)), default=0))
    return f"{ticks}{lang}\n{text}\n{ticks}"


LINK = re.compile(r"(?:https?://)?(?:www\.)?claude\.ai/(?:[\w-]+/)*artifacts?/([\w-]+)(?:[?#][\w=&%./-]*)?", re.I)
PAGE_ID = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", re.I)


def hide_private(text):
    short_ids = {i for i in LINK.findall(text) if len(i) >= 16}  # the same IDs may also appear outside a link
    text = re.sub(r"\[([^\]\n]+)\]\(" + LINK.pattern + r"\)", r"\1 [private link removed]", text, flags=re.I)
    text = LINK.sub("[private link removed]", text)
    for i in short_ids:
        text = text.replace(i, "[private ID removed]")
    text = PAGE_ID.sub("[private ID removed]", text)
    return re.sub(re.escape(Path.home().name), "user", text, flags=re.I)


def main(src, dst):
    out, last, questions = [HEADER], None, set()

    def say(who, text):
        nonlocal last
        if who != last:
            out.append(f"\n---\n\n## {who}\n")
            last = who
        out.append(text + "\n")

    for raw in open(src, encoding="utf-8"):
        d = json.loads(raw)
        if d.get("type") not in ("user", "assistant") or d.get("isMeta") or d.get("isSidechain"):
            continue
        content = d["message"]["content"]
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content
        human = d["type"] == "user" and (d.get("origin") or {}).get("kind") == "human"
        for b in blocks:
            kind = b.get("type")
            if kind == "text" and (human or d["type"] == "assistant"):
                say("Me" if human else "Claude", b["text"])
            elif kind == "image" and human:
                say("Me", "*[I attached an image here]*")
            elif kind == "tool_use":
                if b["name"] == "AskUserQuestion":
                    questions.add(b["id"])
                body = json.dumps(b["input"], indent=2, ensure_ascii=False)
                if b["name"] == "Bash":
                    body = b["input"]["command"]
                say("Claude", f"<details><summary>Action: {b['name']}</summary>\n\n{fence(body)}\n\n</details>")
            elif kind == "tool_result" and b["tool_use_id"] in questions:
                c = b["content"]
                say("Me", c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c))
    open(dst, "w", encoding="utf-8").write(hide_private("\n".join(out)))


main(*sys.argv[1:3])
