"""
Mock context packet — ใช้ทดสอบ debate loop โดยไม่ต้องมี network
รัน: python test_debate_mock.py NVDA "NVDA จะโตต่ออีก 5 ปีจาก AI demand"
"""
import asyncio
import sys
import os
sys.path.insert(0, ".")

# Mock context packet แทน build_context_packet
MOCK_CONTEXT = {
    "ticker": "NVDA",
    "thesis": "NVDA will grow for 5 more years driven by AI infrastructure demand",
    "financials": {
        "ticker": "NVDA",
        "sector": "Technology",
        "industry": "Semiconductors",
        "ttm": {
            "market_cap":       2_900_000_000_000,
            "revenue_ttm":      88_400_000_000,
            "gross_margin":     0.746,
            "operating_margin": 0.617,
            "net_margin":       0.553,
            "pe_ratio":         52.3,
            "forward_pe":       34.1, 
            "ev_ebitda":        44.2,
            "debt_to_equity":   42.1,
            "roe":              1.238,
            "fcf":              60_800_000_000,
            "revenue_growth":   1.22,
            "earnings_growth":  1.68,
        },
        "source": "mock_data",
    },
    "filing": {
        "ticker": "NVDA",
        "form_type": "10-K",
        "filed_date": "2024-02-21",
        "sections": {
            "raw_excerpt": """
BUSINESS OVERVIEW
NVIDIA is a computing infrastructure company. Our Data Center segment revenue was
$47.5 billion for fiscal 2024, representing 217% year-over-year growth. Our H100
and A100 GPUs are the primary compute platform for training large language models.

RISK FACTORS
We are dependent on a limited number of customers. Microsoft, Meta, Google, and
Amazon collectively represent approximately 40% of our Data Center revenue. These
customers are investing heavily in custom silicon development (Google TPU, Amazon
Trainium, Microsoft Maia) which could reduce demand for our products over time.

Our products are manufactured by TSMC. Any disruption to TSMC's operations,
geopolitical tensions involving Taiwan, or competition for advanced node capacity
could materially impact our ability to meet customer demand.

Gross margins improved to 74.6% in fiscal 2024 from 56.9% in fiscal 2023,
driven by strong pricing power in the AI accelerator market. However, as competition
increases from AMD, Intel, and custom silicon, we expect margin compression over time.

MD&A
Data Center revenue of $47.5B grew 217% YoY. Gaming revenue of $10.4B grew 15% YoY.
Professional Visualization revenue declined 1% YoY. Automotive revenue grew 21% YoY.
We ended fiscal 2024 with $25.9B in cash and cash equivalents.
Inventory increased to $5.3B from $4.6B a year ago — building buffer for demand.
""",
        },
        "source": "SEC EDGAR 10-K mock",
    },
    "transcript": {
        "ticker": "NVDA",
        "filed_date": "2024-11-20",
        "prepared_remarks": """
Jensen Huang, CEO:
We are seeing extraordinary demand for our Blackwell architecture. Every cloud provider,
enterprise, and sovereign nation is building AI infrastructure. Our supply is fully
allocated through the next several quarters. We believe we are in the early innings of
a multi-year infrastructure buildout cycle.

Colette Kress, CFO:
Data Center revenue of $30.8B grew 112% sequentially. We expect Q4 revenue of $37.5B
plus or minus 2%. Gross margin guidance of 73.5% reflects Blackwell ramp costs.
We see no demand destruction. Backlog continues to build.
""",
        "qa_pairs": [
            {
                "analyst": "Joseph Moore, Morgan Stanley",
                "question": "Can you talk about the sustainability of hyperscaler capex?",
                "executive": "Jensen Huang",
                "answer": "Hyperscalers are spending because they see ROI from AI services. Every $1 of NVIDIA compute generates many dollars of cloud revenue. This is a returns-driven capex cycle, not a build-and-hope cycle."
            },
            {
                "analyst": "Stacy Rasgon, Bernstein",
                "question": "Custom silicon — how much of a risk is it?",
                "executive": "Jensen Huang",
                "answer": "Custom chips are optimized for specific inference workloads. CUDA ecosystem, software stack, and general-purpose programmability are our moat. Custom chips and NVIDIA will coexist."
            }
        ],
        "source": "mock transcript",
    },
    "news": {
        "ticker": "NVDA",
        "articles": [
            {"title": "NVIDIA Blackwell demand exceeds supply, CEO says", "publisher": "Reuters", "sentiment_score": 0.8},
            {"title": "Amazon launches Trainium 3, stepping up custom AI chip push", "publisher": "WSJ", "sentiment_score": -0.3},
            {"title": "NVIDIA stock hits record as AI capex spending accelerates", "publisher": "Bloomberg", "sentiment_score": 0.7},
            {"title": "Analysts raise NVDA price targets after Q3 beat", "publisher": "CNBC", "sentiment_score": 0.6},
            {"title": "Concerns grow over NVIDIA customer concentration risk", "publisher": "FT", "sentiment_score": -0.4},
        ],
        "overall_sentiment": "bullish",
        "source": "mock_news",
    },
}


async def run_mock_debate(ticker: str, thesis: str):
    """Run the full debate loop with mock context (no network needed)."""
    from agent.debate import _call_claude, _make_client, print_results
    from prompts.debate_prompts import (
        bull_round1, bear_round2, bull_round3, bear_round4, judge_round5
    )
    from tools.market_detector import detect_market
    from utils.md_exporter import export_session
    from db import cache
    import uuid

    client       = _make_client()
    session_id   = str(uuid.uuid4())
    total_tokens = 0
    rounds       = []
    market       = detect_market(ticker)
    context      = {**MOCK_CONTEXT, "ticker": market.ticker_clean, "thesis": thesis,
                    "market_info": market.__dict__}
    tier         = market.tier

    print(f"\n{'='*60}")
    print(f"  BULL vs BEAR DEBATE (mock data)")
    print(f"  Ticker: {market.ticker_clean}")
    print(f"  Thesis: {thesis[:70]}...")
    print(f"{'='*60}")

    # Round 1 — Bull
    print("\n[Round 1] Bull opening...")
    bull_r1, t = _call_claude(bull_round1(market.ticker_clean, thesis, context, tier), client)
    total_tokens += t
    rounds.append(bull_r1)
    print(f"  Score: {bull_r1.get('score')}/10 | tokens: {t}")
    print(f"  Summary: {bull_r1.get('round_summary', '')[:100]}...")

    # Round 2 — Bear
    print("\n[Round 2] Bear responds...")
    bear_r2, t = _call_claude(bear_round2(market.ticker_clean, thesis, context, bull_r1, tier), client)
    total_tokens += t
    rounds.append(bear_r2)
    print(f"  Score: {bear_r2.get('score')}/10 | tokens: {t}")
    print(f"  Summary: {bear_r2.get('round_summary', '')[:100]}...")

    # Round 3 — Bull rebuts
    print("\n[Round 3] Bull rebuts...")
    bull_r3, t = _call_claude(bull_round3(market.ticker_clean, thesis, context, bull_r1, bear_r2, tier), client)
    total_tokens += t
    rounds.append(bull_r3)
    print(f"  Score: {bull_r3.get('score')}/10 (delta {bull_r3.get('score_delta', 0):+d}) | tokens: {t}")

    # Round 4 — Bear closes
    print("\n[Round 4] Bear closes...")
    bear_r4, t = _call_claude(bear_round4(market.ticker_clean, thesis, context, bear_r2, bull_r3, tier), client)
    total_tokens += t
    rounds.append(bear_r4)
    print(f"  Score: {bear_r4.get('score')}/10 (delta {bear_r4.get('score_delta', 0):+d}) | tokens: {t}")

    # Round 5 — Judge
    print("\n[Round 5] Judge synthesizing...")
    judge, t = _call_claude(judge_round5(market.ticker_clean, thesis, [bull_r1, bear_r2, bull_r3, bear_r4]), client)
    total_tokens += t
    print(f"  Verdict: {judge.get('thesis_verdict', {}).get('strength', '?').upper()} | tokens: {t}")

    session = {
        "session_id":  session_id,
        "ticker":      market.ticker_clean,
        "thesis":      thesis,
        "rounds":      rounds,
        "judge":       judge,
        "tokens_used": total_tokens,
    }
    cache.save_session(session)
    export_session(session)
    print_results(session)
    return session


if __name__ == "__main__":
    ticker = sys.argv[1] if len(sys.argv) > 1 else "NVDA"
    thesis = " ".join(sys.argv[2:]) if len(sys.argv) > 2 else \
        "NVDA will grow for 5 more years driven by AI infrastructure demand"
    asyncio.run(run_mock_debate(ticker, thesis))