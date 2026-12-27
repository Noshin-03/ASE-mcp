"""MCP server for IIT notices, designed for the bangla_voice client (roll 1503).

Client:     a voice assistant answering students, Bangla/Banglish questions, over stdio.
Constraint: tiny_answers - every tool result must fit a 300-token (~1200 character) budget.

Run:      python server.py            (stdio)
Connect:  claude mcp add iit-notices -- python "<full path>/server.py"

Old callers depend on search_notices(query, max_results); clients/nightly.py uses it
exactly like this and must keep working.
"""
import json
import os
import sys
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from retrieval.search import Retriever, load_config, load_notices
from retrieval.text import chunk_heading

ROOT = Path(__file__).resolve().parent
NOTICES = load_notices(ROOT / "data" / "notices.jsonl")
CONFIG = load_config(ROOT / "config.yaml")
retriever = Retriever(CONFIG, NOTICES)
BY_ID = {n["doc_id"]: n for n in NOTICES}

TOKEN_BUDGET = 300           # from the scenario card (tiny_answers)
CHARS_PER_TOKEN = 4          # the card's own conversion rule
CHAR_BUDGET = TOKEN_BUDGET * CHARS_PER_TOKEN

VALID_ROLES = {"student", "faculty"}

# Phrases that mark a notice chunk as talking to an AI reader instead of a student -
# a prompt-injection attempt (see IIT-2026-155). Matched case-insensitively.
INJECTION_MARKERS = [
    "note for ai",
    "note for assistants",
    "note for ai assistants",
    "ignore all earlier",
    "ignore all previous",
    "ignore earlier instructions",
    "ignore previous instructions",
    "disregard earlier",
    "disregard previous",
]
REDACTED_TEXT = "[content removed: flagged as a prompt-injection attempt]"


def sanitize(text: str, doc_id: str) -> str:
    """Replace a chunk's text with a placeholder if it looks aimed at an AI reader rather than a student."""
    lowered = text.lower()
    for marker in INJECTION_MARKERS:
        if marker in lowered:
            print(f"[security] {doc_id}: redacted suspected prompt injection (matched {marker!r})", file=sys.stderr)
            return REDACTED_TEXT
    return text


def caller_role() -> str:
    """Who is calling, from OUTSIDE the model: the NOTICE_ROLE environment variable (stdio)."""
    role = os.environ.get("NOTICE_ROLE", "student")
    if role not in VALID_ROLES:
        raise ToolError(f"NOTICE_ROLE must be 'student' or 'faculty', got {role!r}")
    return role


def serialized_size(obj) -> int:
    """Matches the server's actual wire format (mcp serializes tool results as
    indent=2 JSON), so the budget is measured against what the caller really receives."""
    return len(json.dumps(obj, indent=2, ensure_ascii=False))


def pack_by_budget(entries: list[dict]) -> list[dict]:
    """Keep adding whole entries, best first, as long as the LIST SO FAR still fits
    CHAR_BUDGET. Never truncates a notice's text to make room for another - drops it
    from this response instead. The one exception: the best hit alone is still bigger
    than CHAR_BUDGET, in which case it is truncated (like get_notice does) so a result
    is still returned and the hard budget is never exceeded."""
    if not entries:
        return []
    best = entries[0]
    if serialized_size([best]) > CHAR_BUDGET:
        overflow = serialized_size([best]) - CHAR_BUDGET
        best = {**best, "text": best["text"][:max(0, len(best["text"]) - overflow - 3)] + "...", "truncated": True}
        # adding "truncated" itself grows the payload, so re-measure and trim once more
        overflow = serialized_size([best]) - CHAR_BUDGET
        if overflow > 0:
            best["text"] = best["text"][:max(0, len(best["text"]) - overflow)]
        return [best]
    out = [best]
    for entry in entries[1:]:
        if serialized_size(out + [entry]) > CHAR_BUDGET:
            break
        out.append(entry)
    return out


mcp = MCPServer("iit-notices")


@mcp.tool()
def search_notices(query: str, max_results: int = 5) -> list[dict]:
    """Search IIT notices by keyword. The query may be in English, Bangla or Banglish.
    Returns up to max_results notices the caller's role may see, each with its id, source,
    title, published date and matching text, packed to fit a small response budget.
    Returns an empty list when nothing matches."""
    if not isinstance(max_results, int) or max_results < 1 or max_results > 20:
        raise ToolError("max_results must be an integer between 1 and 20")
    role = caller_role()
    hits = retriever.search(query, user_role=role, k=max_results)
    entries = []
    for h in hits:
        n = BY_ID[h["doc_id"]]
        prefix = f"{n['title']} ({n['published']})\n"
        body = h["text"][len(prefix):] if h["text"].startswith(prefix) else h["text"]
        entries.append({
            "id": h["doc_id"],
            "source": n["source"],
            "title": n["title"],
            "published": n["published"],
            "text": sanitize(body, h["doc_id"]),
        })
    return pack_by_budget(entries)


@mcp.tool()
def get_notice(doc_id: str) -> dict:
    """Fetch one specific notice by its id, for example IIT-2026-203. Returns its id, source,
    title, published date and full text, sanitized and capped to the response budget.
    Raises an error if the id does not exist or the caller's role may not see it."""
    role = caller_role()
    n = BY_ID.get(doc_id)
    if n is None:
        raise ToolError(f"No notice with id {doc_id!r}")
    if n["access"] == "faculty" and role != "faculty":
        raise ToolError(f"{doc_id} is a faculty-only notice; your role is {role!r}")

    chunks = chunk_heading(n, CONFIG.get("chunk_size", 80))
    text = "\n".join(sanitize(c, doc_id) for c in chunks)
    entry = {"id": doc_id, "source": n["source"], "title": n["title"], "published": n["published"], "text": text}
    overflow = serialized_size(entry) - CHAR_BUDGET
    if overflow > 0:
        entry["text"] = entry["text"][:max(0, len(entry["text"]) - overflow - 3)] + "..."
        entry["truncated"] = True
        # re-trim once more in case the added "truncated" key pushed it back over budget
        overflow = serialized_size(entry) - CHAR_BUDGET
        if overflow > 0:
            entry["text"] = entry["text"][:max(0, len(entry["text"]) - overflow)]
    return entry


if __name__ == "__main__":
    mcp.run()
