# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project does

AlphaLens runs a structured Bull vs Bear debate about a stock thesis using Claude. Given a ticker and thesis string, it fetches real financial data (SEC EDGAR, yfinance), then calls Claude 5 times in sequence — Bull opens (R1), Bear responds (R2), Bull rebuts (R3), Bear closes (R4), Judge synthesizes (R5). Every round returns strict JSON. Results are persisted to SQLite.

## Running a debate

```bash
# Activate venv first
source .venv/bin/activate

# Full debate with live network data
python agent/debate.py NVDA "NVDA will grow for 5 more years driven by AI demand"

# Mock debate (no network, uses hardcoded NVDA context — fast for testing)
python test_debate_mock.py NVDA "NVDA will grow for 5 more years driven by AI demand"
```

Requires `ANTHROPIC_API_KEY` in `.env` (already present).

## Architecture

```
agent/debate.py          — orchestrates the 5-round loop, calls _call_claude() per round
prompts/debate_prompts.py — prompt templates for each role/round; all return strict JSON
tools/fetchers.py        — async fetchers: get_filing, get_transcript, get_financials, search_news
db/cache.py              — SQLite cache with per-type TTL; also stores completed sessions
```

**Data flow**: `build_context_packet` in `fetchers.py` runs all 4 fetchers in parallel via `asyncio.gather`, each checking SQLite cache first. The assembled `context` dict is injected into every prompt template.

**Cache TTLs** (in `db/cache.py`): financials = 1 day, news = 6 hours, 10-K/8-K = 7 days, transcripts = 90 days. DB file lives at `db/alphalens.db` (auto-created on first run).

**Prompt design**: Each prompt function takes prior-round `round_summary` fields (≤150 tokens) rather than full round output, keeping context manageable. The judge round only sees summaries and score progressions.

**Model**: `claude-sonnet-4-20250514`, `MAX_TOK = 1500` per round.

## Cache management

```python
from db import cache
cache.invalidate("NVDA")               # clear all NVDA entries
cache.invalidate("NVDA", "financials") # clear only financials
```

## Key conventions

- All Claude responses must be valid JSON — prompts enforce this via `JSON_RULE`. The `_call_claude()` function strips markdown fences if the model adds them and logs a warning on parse failure.
- The `filing` key is excluded from the saved session dict to avoid storing large raw HTML text.
- SEC EDGAR requires a `User-Agent` header; it's set to `AlphaLens research@alphalens.local` in `fetchers.py`.
