"""
Bull vs Bear debate agent loop.
Supports multiple LLM providers — set LLM_PROVIDER=gemini|nvidia|openrouter in .env.
"""
import asyncio
import json
import os
import uuid
from google import genai
from google.genai import types
from openai import OpenAI

from db import cache
from tools.market_detector import detect_market
from tools.fetchers import build_context_packet
from prompts.debate_prompts import (
    bull_round1, bear_round2, bull_round3, bear_round4, judge_round5,
    thesis_validator,
)
from utils.md_exporter import export_session

MAX_TOK = 8192

MODELS = {
    "gemini":     "gemini-2.5-flash",
    "nvidia":     "minimaxai/minimax-m2.7",
    "openrouter": os.environ.get("OPENROUTER_MODEL", ""),
}


# ---------------------------------------------------------------------------
# Per-provider callers
# ---------------------------------------------------------------------------

def _call_gemini(prompt: str, client: genai.Client) -> tuple[dict, int]:
    resp = client.models.generate_content(
        model=MODELS["gemini"],
        contents=prompt,
        config=types.GenerateContentConfig(
            max_output_tokens=MAX_TOK,
            response_mime_type="application/json",
        ),
    )
    raw = resp.text.strip()
    tokens = resp.usage_metadata.total_token_count if resp.usage_metadata else 0
    return _parse_json(raw), tokens


def _call_nvidia(prompt: str, client: OpenAI) -> tuple[dict, int]:
    resp = client.chat.completions.create(
        model=MODELS["nvidia"],
        messages=[{"role": "user", "content": prompt}],
        max_tokens=MAX_TOK,
    )
    raw = resp.choices[0].message.content.strip()
    tokens = resp.usage.total_tokens if resp.usage else 0
    return _parse_json(raw), tokens


def _call_openrouter(prompt: str, client: OpenAI) -> tuple[dict, int]:
    resp = client.chat.completions.create(
        model=MODELS["openrouter"],
        messages=[{"role": "user", "content": prompt}],
        max_tokens=MAX_TOK,
    )
    raw = resp.choices[0].message.content.strip()
    tokens = resp.usage.total_tokens if resp.usage else 0
    return _parse_json(raw), tokens


def _call_llm(prompt: str, client) -> tuple[dict, int]:
    provider = os.environ.get("LLM_PROVIDER", "gemini").lower()
    if provider == "nvidia":
        return _call_nvidia(prompt, client)
    if provider == "openrouter":
        return _call_openrouter(prompt, client)
    return _call_gemini(prompt, client)


# keep old name for test_debate_mock.py compatibility
_call_claude = _call_llm


def _parse_json(raw: str) -> dict:
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"  [warn] JSON parse failed: {e}")
        print(f"  [raw] {raw[:200]}")
        return {"error": str(e), "raw": raw}


def _make_client():
    provider = os.environ.get("LLM_PROVIDER", "gemini").lower()
    if provider == "nvidia":
        api_key = os.environ.get("NVIDIA_API_KEY")
        if not api_key:
            raise ValueError("NVIDIA_API_KEY not set")
        return OpenAI(base_url="https://integrate.api.nvidia.com/v1", api_key=api_key)
    if provider == "openrouter":
        api_key = os.environ.get("OPENROUTER_API_KEY")
        if not api_key:
            raise ValueError("OPENROUTER_API_KEY not set")
        if not os.environ.get("OPENROUTER_MODEL"):
            raise ValueError("OPENROUTER_MODEL not set (e.g. google/gemini-2.5-flash)")
        return OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=api_key,
            default_headers={"X-Title": "AlphaLens"},
        )
    else:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not set")
        return genai.Client(api_key=api_key)


# ---------------------------------------------------------------------------
# Main debate loop
# ---------------------------------------------------------------------------

async def run_debate(ticker: str, thesis: str, verbose: bool = True) -> dict:
    provider   = os.environ.get("LLM_PROVIDER", "gemini").lower()
    client     = _make_client()
    session_id = str(uuid.uuid4())
    total_tokens = 0
    rounds       = []

    def log(msg: str):
        if verbose:
            print(msg)

    market  = detect_market(ticker)
    context = await build_context_packet(market, thesis)
    log(f"\n{'='*60}")
    log(f"  Debate: {market.ticker_clean} | {thesis[:60]}...")
    log(f"  Market: {market.market} ({market.exchange}) | Tier: {market.tier}")
    log(f"  Provider: {provider} ({MODELS.get(provider, '?')})")
    log(f"  Session: {session_id}")
    log(f"{'='*60}")

    tier   = market.tier
    sector = context.get("financials", {}).get("sector", "")

    log("\n[Pre-Round] Validating thesis...")
    validated, t = _call_llm(thesis_validator(market.ticker_clean, thesis, context), client)
    total_tokens += t
    thesis_final = validated.get("rewritten", thesis)
    log(f"  Original:  {thesis}")
    log(f"  Rewritten: {thesis_final}")
    log(f"  Horizon:   {validated.get('time_horizon')}")

    log("\n[Round 1] Bull opening argument...")
    bull_r1, t = _call_llm(bull_round1(market.ticker_clean, thesis_final, context, tier, sector), client)
    total_tokens += t
    rounds.append(bull_r1)
    log(f"  Bull score: {bull_r1.get('score')}/10  |  tokens: {t}")
    log(f"  Summary: {bull_r1.get('round_summary', '')}...")

    log("\n[Round 2] Bear response...")
    bear_r2, t = _call_llm(bear_round2(market.ticker_clean, thesis_final, context, bull_r1, tier, sector), client)
    total_tokens += t
    rounds.append(bear_r2)
    log(f"  Bear score: {bear_r2.get('score')}/10  |  tokens: {t}")
    log(f"  Summary: {bear_r2.get('round_summary', '')}...")

    log("\n[Round 3] Bull rebuttal...")
    bull_r3, t = _call_llm(bull_round3(market.ticker_clean, thesis_final, context, bull_r1, bear_r2, tier, sector), client)
    total_tokens += t
    rounds.append(bull_r3)
    delta = bull_r3.get("score_delta", 0)
    log(f"  Bull score: {bull_r3.get('score')}/10 (delta {delta:+d})  |  tokens: {t}")
    log(f"  New evidence: {bull_r3.get('new_evidence', '')}")

    log("\n[Round 4] Bear closing argument...")
    bear_r4, t = _call_llm(bear_round4(market.ticker_clean, thesis_final, context, bear_r2, bull_r3, tier, sector), client)
    total_tokens += t
    rounds.append(bear_r4)
    delta = bear_r4.get("score_delta", 0)
    log(f"  Bear score: {bear_r4.get('score')}/10 (delta {delta:+d})  |  tokens: {t}")
    log(f"  Collapse condition: {bear_r4.get('thesis_collapse_condition', '')}")

    log("\n[Round 5] Judge synthesizing...")
    judge, t = _call_llm(judge_round5(market.ticker_clean, thesis_final, [bull_r1, bear_r2, bull_r3, bear_r4]), client)
    total_tokens += t
    log(f"  Verdict: {judge.get('thesis_verdict', {}).get('strength', '?').upper()}")
    log(f"  Tokens used total: {total_tokens}")

    session = {
        "session_id":    session_id,
        "ticker":        ticker,
        "thesis":        thesis,
        "thesis_final":  thesis_final,
        "rounds":        rounds,
        "judge":         judge,
        "tokens_used":   total_tokens,
        "context":       {k: v for k, v in context.items() if k != "filing"},
    }
    cache.save_session(session)
    export_session(session)
    log(f"\n[done] Session saved → {session_id}")

    return session


# ---------------------------------------------------------------------------
# Pretty-print results
# ---------------------------------------------------------------------------

def print_results(session: dict) -> None:
    rounds = session.get("rounds", [])
    judge  = session.get("judge", {})

    print(f"\n{'='*60}")
    print(f"  DEBATE RESULTS: {session['ticker']}")
    print(f"  Thesis: {session['thesis']}")
    print(f"{'='*60}")

    bull_rounds = [r for r in rounds if r.get("role") == "bull"]
    bear_rounds = [r for r in rounds if r.get("role") == "bear"]
    bull_scores = [r.get("score", "?") for r in bull_rounds]
    bear_scores = [r.get("score", "?") for r in bear_rounds]
    print(f"\n  Score progression:")
    print(f"  Bull: {' → '.join(str(s) for s in bull_scores)}/10")
    print(f"  Bear: {' → '.join(str(s) for s in bear_scores)}/10")

    print(f"\n  Bull's strongest unrebutted:")
    bu = judge.get("bull_strongest_unrebutted", {})
    print(f"  → {bu.get('claim', '-')} {bu.get('source', '')}")

    print(f"\n  Bear's strongest unrebutted:")
    bru = judge.get("bear_strongest_unrebutted", {})
    print(f"  → {bru.get('claim', '-')} {bru.get('source', '')}")

    print(f"\n  Risk matrix:")
    for row in judge.get("risk_matrix", []):
        print(f"  {row.get('scenario','-'):6} | {row.get('probability','?'):3}% | "
              f"{row.get('price_impact','?'):6} | {row.get('key_condition','')[:50]}")

    verdict = judge.get("thesis_verdict", {})
    print(f"\n  Verdict: {verdict.get('strength', '?').upper()}")
    print(f"  {verdict.get('summary', '')}")
    print(f"\n  Key watch: {verdict.get('key_watch', '')}")
    print(f"\n  Total tokens used: {session.get('tokens_used', 0)}")
    print(f"  Session ID: {session.get('session_id')}")
    print(f"{'='*60}\n")


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    ticker = sys.argv[1] if len(sys.argv) > 1 else "NVDA"
    thesis = sys.argv[2] if len(sys.argv) > 2 else \
        "NVDA will continue growing for 5 more years driven by AI infrastructure demand"

    session = asyncio.run(run_debate(ticker, thesis))
    print_results(session)
