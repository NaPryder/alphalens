"""
Export a debate session to a Markdown file with YAML frontmatter.
Saves to notes/{ticker}_{date}_{short_id}.md and attempts to open in Obsidian.
"""
import subprocess
from datetime import date
from pathlib import Path

NOTES_DIR = Path(__file__).parent.parent / "notes"


def export_session(session: dict) -> Path:
    NOTES_DIR.mkdir(exist_ok=True)

    ticker     = session.get("ticker", "UNKNOWN")
    session_id = session.get("session_id", "")
    short_id   = session_id[:8]
    today      = date.today().isoformat()
    filename   = f"{ticker}_{today}_{short_id}.md"
    path       = NOTES_DIR / filename

    path.write_text(_render(session), encoding="utf-8")
    print(f"  [md] Saved → {path}")

    _try_obsidian_open(path)
    return path


def _render(session: dict) -> str:
    ticker    = session.get("ticker", "")
    thesis    = session.get("thesis", "")
    rounds    = session.get("rounds", [])
    judge     = session.get("judge", {}) or {}
    verdict   = judge.get("thesis_verdict", {})
    market    = session.get("context", {}).get("market_info", {})
    today     = date.today().isoformat()

    bull_rounds = [r for r in rounds if r.get("role") == "bull"]
    bear_rounds = [r for r in rounds if r.get("role") == "bear"]
    bull_scores = [str(r.get("score", "?")) for r in bull_rounds]
    bear_scores = [str(r.get("score", "?")) for r in bear_rounds]

    frontmatter = f"""---
ticker: {ticker}
thesis: "{thesis}"
verdict: {verdict.get('strength', 'unknown')}
date: {today}
tokens: {session.get('tokens_used', 0)}
session_id: {session.get('session_id', '')}
market: {market.get('market', 'US')}
tier: {market.get('tier', 1)}
---"""

    # Score table
    score_rows = ""
    for i, r in enumerate(bull_rounds):
        score_rows += f"| R{r.get('round', i*2+1)} Bull | {r.get('score', '?')}/10 | {r.get('score_reason', '')[:80]} |\n"
    for i, r in enumerate(bear_rounds):
        score_rows += f"| R{r.get('round', i*2+2)} Bear | {r.get('score', '?')}/10 | {r.get('score_reason', '')[:80]} |\n"

    # Risk matrix
    risk_rows = ""
    for row in judge.get("risk_matrix", []):
        risk_rows += (
            f"| {row.get('scenario','').upper():4} "
            f"| {row.get('probability','?'):>3}% "
            f"| {row.get('price_impact','?'):>6} "
            f"| {row.get('key_condition','')[:60]} |\n"
        )

    # Open questions
    oq_lines = "\n".join(
        f"- **{q.get('question','')}** → watch: `{q.get('watch_metric','')}`"
        for q in judge.get("open_questions", [])
    )

    # Round summaries
    round_sections = ""
    role_labels = {"bull": "Bull", "bear": "Bear"}
    for r in rounds:
        role  = role_labels.get(r.get("role", ""), r.get("role", "").title())
        round_sections += f"""
### Round {r.get('round')} — {role} ({r.get('score', '?')}/10)

{r.get('round_summary', '')}

"""
        if r.get("key_claims"):
            round_sections += "**Key claims:**\n"
            for c in r.get("key_claims", []):
                rebutted = " ~~rebutted~~" if c.get("rebutted") else ""
                round_sections += f"- {c.get('claim', '')} `{c.get('source', '')}`{rebutted}\n"
            round_sections += "\n"

    bu  = judge.get("bull_strongest_unrebutted", {})
    bru = judge.get("bear_strongest_unrebutted", {})

    return f"""{frontmatter}

# {ticker} — Bull vs Bear Debate

**Date:** {today}
**Thesis:** {thesis}
**Verdict:** {verdict.get('strength', '?').upper()}
**Tokens used:** {session.get('tokens_used', 0)}

---

## Score Progression

| Round | Score | Reason |
|-------|-------|--------|
{score_rows}
**Bull:** {' → '.join(bull_scores)}/10
**Bear:** {' → '.join(bear_scores)}/10

---

## Verdict

> **{verdict.get('strength', '?').upper()}** — {verdict.get('summary', '')}

**Key watch:** {verdict.get('key_watch', '')}

---

## Risk Matrix

| Scenario | Prob | Impact | Key Condition |
|----------|------|--------|---------------|
{risk_rows}
---

## Strongest Unrebutted Claims

**Bull's strongest:**
> {bu.get('claim', '-')} `{bu.get('source', '')}`

**Bear's strongest:**
> {bru.get('claim', '-')} `{bru.get('source', '')}`

---

## Open Questions

{oq_lines or '_None_'}

---

## Round Summaries
{round_sections}"""


def _try_obsidian_open(path: Path) -> None:
    try:
        result = subprocess.run(
            ["obsidian", f"open", f"path={path}"],
            capture_output=True, timeout=3,
        )
        if result.returncode == 0:
            print("  [obsidian] Opened in Obsidian")
    except Exception:
        pass  # Obsidian not running — silently skip
