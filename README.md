# AlphaLens

A structured Bull vs Bear debate engine for stock investment thesis analysis. Given a ticker and thesis, AlphaLens fetches real financial data then runs 5 rounds of adversarial reasoning with an LLM — Bull opens, Bear responds, Bull rebuts, Bear closes, Judge synthesizes — all returning strict JSON.

## How it works

```
Input: NVDA + thesis
    ↓
Market detection → data tier (US = full, TH = financials only)
    ↓
Parallel fetch: SEC 10-K/20-F filing, earnings transcript, yfinance metrics
    ↓
Thesis validator → rewritten to be specific & falsifiable
    ↓
R1 Bull opens  →  R2 Bear attacks  →  R3 Bull rebuts  →  R4 Bear closes
    ↓
R5 Judge: unrebutted claims, verdict, 3-scenario risk matrix, open questions
    ↓
Saved to SQLite + exported to Markdown
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Create a `.env` file:

```
LLM_PROVIDER=gemini          # or "nvidia", "openrouter"
GEMINI_API_KEY=<key>
NVIDIA_API_KEY=<key>
OPENROUTER_API_KEY=<key>
OPENROUTER_MODEL=tencent/hy3-preview:free
```

## Usage

```bash
# Full debate with live network data
python agent/debate.py NVDA "NVDA will grow for 5 more years driven by AI demand"

# Mock debate — hardcoded NVDA context, no network calls (fast for development)
python test_debate_mock.py NVDA "NVDA will grow for 5 more years driven by AI demand"
```

Output goes to the console (score progression + verdict), `db/alphalens.db` (full session), and `notes/<TICKER>_<DATE>_<ID>.md` (Markdown export).

## LLM providers

| Provider | Model |
|----------|-------|
| `gemini` | `gemini-2.5-flash` |
| `nvidia` | `minimaxai/minimax-m2.7` |
| `openrouter` | set via `OPENROUTER_MODEL` env var |

Switch providers by changing `LLM_PROVIDER` in `.env`.

## Market support

| Ticker | Tier | Data available |
|--------|------|----------------|
| US (NYSE/NASDAQ) | 1 | Financials + SEC 10-K/20-F + earnings transcript |
| Thai `.BK` (SET) | 2 | Financials only |

## Architecture

```
agent/debate.py          — 5-round orchestration loop, CLI entrypoint
prompts/debate_prompts.py — prompt templates for each role/round (strict JSON output)
tools/fetchers.py        — async fetchers: SEC EDGAR, yfinance (cache-first)
tools/market_detector.py — classifies tickers: US tier-1 vs TH tier-2
db/cache.py              — SQLite cache (TTL-based) + debate session storage
utils/md_exporter.py     — exports sessions to Markdown + attempts Obsidian open
```

**Cache TTLs:** financials = 1 day, news = 6 hours, 10-K/8-K = 7 days, transcripts = 90 days.

## Cache management

```python
from db import cache

cache.invalidate("NVDA")               # clear all NVDA entries
cache.invalidate("NVDA", "financials") # clear only financials

session = cache.load_session("session_id")
```

## Scoring

Each side scores independently (1–10) per round:

| Score | Meaning |
|-------|---------|
| 9–10 | Airtight, near-certain |
| 7–8 | Strong, high conviction |
| 5–6 | Balanced, contested |
| 3–4 | Losing ground |
| 1–2 | Collapsing |

The judge produces a 3-scenario risk matrix (bull / base / bear) with probabilities summing to 100%.
