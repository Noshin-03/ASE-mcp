# Decisions: Assignment 5

Name:
Roll:
Repository URL:

## My card

```
Roll 1503
  Client:          bangla_voice
                   A voice assistant. Questions arrive as spoken Bangla or Banglish turned into text. Runs over stdio.
  Constraint:      tiny_answers
                   Every tool result must fit in your token budget (count 4 characters as 1 token).
  Token budget:    300 tokens per tool result
  Rate limit:      20 calls per minute (HTTP only)
  Personal notice: IIT-2026-203  (your server must be able to find it)
```

## Decisions (one page at most)

Write three to five. Each one: the options you considered, your choice, what it costs, and what would make you change it. Tie each to your card.

### 1. Tool list

**Options considered:**
- One combined `notices(action, ...)` tool like the starter, with writes gated by role — rejected: mixes read/write in one tool, exactly the anti-pattern task 1 calls out, and harder for a model to pick correctly.
- `search_notices` only, no second tool — simplest surface, but no cheap way to re-fetch a specific known `doc_id` (e.g. my personal notice) without re-running retrieval.
- `search_notices` + `get_notice` + a third `list_my_notices` tool — more natural for a voice assistant, but more surface to secure and defend than a 300-token, student-only, stdio client needs.

**Choice:** Two tools, both read-only:
- `search_notices(query, max_results)` — unchanged signature (keeps `clients/nightly.py` passing); returns role-filtered, budget-packed hits.
- `get_notice(doc_id)` — fetch one specific notice by id (e.g. `IIT-2026-203`), same role filtering and budget cap.
No publish/delete tool exists at all: `bangla_voice` is a student-facing voice bot with no legitimate reason to write.

**Cost:** A model that wants "everything about X" must call `search_notices` then `get_notice` for follow-up, instead of one do-everything tool. Slightly more tool-selection surface for the model to reason about.

**I would change it if:** my card's client needed to publish or edit notices (e.g. `faculty_agent`) — then I'd add a separate, role-gated write tool rather than overload either of these two.



## Security policy

| Caller | May call | May not call | How it is enforced |
|--------|----------|--------------|--------------------|
| | | | |

What my server does with the club notice IIT-2026-155:

## Change request (from 13 December)

What changed, how old callers keep working, and the test that proves it:

## Audit of `community/`

| Problem | File and line | Version | Why it is dangerous |
|---------|---------------|---------|---------------------|
| | | | |

**Connect it? Yes / No, because:**

## Agent log

| What I asked the agent for | What I checked first | What I checked after |
|----------------------------|----------------------|----------------------|
| | | |
