"""
Prompt templates for every debate round.
All prompts instruct the LLM to return strict JSON — no markdown, no prose.
"""

# ---------------------------------------------------------------------------
# Shared instruction injected into every prompt
# ---------------------------------------------------------------------------

JSON_RULE = """
CRITICAL: Return ONLY valid JSON. No markdown fences, no explanation, no preamble.
Your entire response must be parseable by json.loads().
"""

SCORE_CALIBRATION = """
Score calibration — mandatory, apply before assigning score:
- 9-10: argument is airtight, opponent has no viable rebuttal
-  7-8: strong argument with 1-2 exploitable gaps
-  5-6: argument holds but opponent landed real hits this round
-  3-4: thesis is losing ground, core assumptions challenged
-  1-2: thesis is collapsing, unable to defend key claims

Rules:
- Opening score (Round 1/2) should rarely exceed 7
- Only escalate score if opponent FAILED to rebut your previous claims
- Must decrease score if opponent successfully challenged a key claim
- Bull and Bear scores are INDEPENDENT — avoid mirroring each other
"""

BANKING_SECTORS = {
    "Financial Services", "Banks", "Diversified Financials",
    "Insurance", "Capital Markets", "Consumer Finance",
    # SET equivalents
    "ธนาคาร", "ประกันภัย", "หลักทรัพย์",
}


def sector_rules(sector: str) -> str:
    if sector and any(s.lower() in sector.lower() for s in BANKING_SECTORS):
        return """
SECTOR RULES — Banking / Financial Services:
- gross_margin is MEANINGLESS for banks — do NOT cite it as evidence of anything
- Relevant metrics: net_margin, operating_margin, price_to_book, ROE, forward_pe vs pe_ratio
- NIM (net interest margin) compression is the primary risk — mention if directionally inferable
- NPL (non-performing loans) and credit costs matter more than revenue growth
- P/B < 1.0x is distressed signal BUT also classic value entry point — argue your side
- Revenue decline for banks often reflects rate environment, not structural failure
"""
    return ""


def filing_note(tier: int) -> str:
    if tier == 2:
        return """
NOTE: No SEC filing or earnings transcript is available for this ticker.
Base ALL arguments on financial metrics only.
Do NOT reference annual reports or earnings call transcripts.
Cite sources as: [Metric: gross_margin], [Metric: revenue_growth], etc.
"""
    return ""


# ---------------------------------------------------------------------------
# Thesis validator — called before Round 1
# ---------------------------------------------------------------------------

def thesis_validator(ticker: str, thesis: str, context: dict) -> str:
    fin = context.get("financials", {}).get("ttm", {})
    sector = context.get("financials", {}).get("sector", "")
    return f"""You are a debate moderator preparing a thesis for structured analysis.

Ticker: {ticker}
Sector: {sector}
Original thesis: "{thesis}"

Current metrics:
- P/E: {fin.get('pe_ratio')}
- Forward P/E: {fin.get('forward_pe')}
- P/B: {fin.get('price_to_book')}
- Revenue growth: {fin.get('revenue_growth')}
- Net margin: {fin.get('net_margin')}

Your job: Rewrite the thesis to be specific and falsifiable.

Rules:
1. Keep the ORIGINAL INTENT — do not change bull/bear direction
2. Add: time horizon (6m / 1y / 3y / 5y)
3. Add: measurable condition (price target OR metric threshold OR relative performance)
4. Max 2 sentences
5. If thesis is already specific enough, return it unchanged

{JSON_RULE}

Return exactly:
{{
  "original": "{thesis}",
  "rewritten": "<specific falsifiable thesis>",
  "time_horizon": "<6m | 1y | 3y | 5y>",
  "key_condition": "<what must be true for thesis to succeed>"
}}"""


# ---------------------------------------------------------------------------
# Round 1 — Bull opens
# ---------------------------------------------------------------------------

def bull_round1(ticker: str, thesis: str, context: dict, tier: int, sector: str = "") -> str:
    fin = context.get("financials", {}).get("ttm", {})
    market_info = context.get("market_info", {})
    currency = market_info.get("currency", "USD")

    filing_section = f"""
Filing excerpt ({market_info.get('filing_form', '10-K')}):
{str(context.get('filing', {}).get('sections', {}).get('raw_excerpt', ''))[:3000]}
""" if tier == 1 else ""

    return f"""You are BULL — a senior analyst who STRONGLY believes this thesis is correct.

Ticker: {ticker}
Thesis: "{thesis}"
Currency: {currency}

Key financials available:
- Revenue TTM: {fin.get('revenue_ttm')}
- Gross margin: {fin.get('gross_margin')}
- P/E ratio: {fin.get('pe_ratio')}
- Revenue growth: {fin.get('revenue_growth')}
- FCF: {fin.get('fcf')}
{filing_section}
{sector_rules(sector)}
{filing_note(tier)}
{SCORE_CALIBRATION}
YOUR JOB: Build the strongest possible opening argument FOR the thesis.

RULES (non-negotiable):
1. Every claim MUST cite a source: [10-K 2024], [Metric: gross_margin], [Transcript: CEO quote]
2. Lead with 2-3 most powerful data points supporting the thesis
3. Anticipate the bear's strongest counter — address it preemptively
4. NO hedging. NO "however". NO "on the other hand"
5. score = your confidence (1-10) that the thesis is CORRECT
6. round_summary MUST be ≤150 tokens — this is passed to the next round instead of full text

{JSON_RULE}

Return this exact JSON shape:
{{
  "role": "bull",
  "round": 1,
  "score": <int 1-10>,
  "score_delta": 0,
  "score_reason": "<why this score>",
  "key_claims": [
    {{"claim": "<specific falsifiable statement>", "source": "<[source]>", "rebutted": false}}
  ],
  "argument": "<full argument text, 3-5 paragraphs>",
  "preemptive_defense": "<address most obvious bear case>",
  "round_summary": "<≤150 token summary for next round>"
}}"""


# ---------------------------------------------------------------------------
# Round 2 — Bear responds
# ---------------------------------------------------------------------------

def bear_round2(ticker: str, thesis: str, context: dict, bull_r1: dict, tier: int, sector: str = "") -> str:
    fin = context.get("financials", {}).get("ttm", {})
    market_info = context.get("market_info", {})
    currency = market_info.get("currency", "USD")

    filing_section = f"""
Filing excerpt ({market_info.get('filing_form', '10-K')}):
{str(context.get('filing', {}).get('sections', {}).get('raw_excerpt', ''))[:3000]}
""" if tier == 1 else ""

    return f"""You are BEAR — a short-seller who believes this thesis is fundamentally flawed.

Ticker: {ticker}
Thesis: "{thesis}"
Currency: {currency}

Key financials available:
- Revenue TTM: {fin.get('revenue_ttm')}
- Gross margin: {fin.get('gross_margin')}
- Debt/Equity: {fin.get('debt_to_equity')}
- EV/EBITDA: {fin.get('ev_ebitda')}
{filing_section}
{sector_rules(sector)}
{filing_note(tier)}
BULL'S ARGUMENT SUMMARY (Round 1):
{bull_r1.get('round_summary', '')}

BULL'S KEY CLAIMS:
{_format_claims(bull_r1.get('key_claims', []))}

BULL'S SCORE: {bull_r1.get('score')}/10

YOUR JOB: Dismantle bull's argument, then build your own bear case.

{SCORE_CALIBRATION}
RULES:
1. First — attack the WEAKEST assumption in bull's argument with counter-evidence
2. Every counter MUST cite a source from available data
3. Build YOUR bear case with 2 strongest structural risks
4. Find the one number in the data bull ignored — weaponize it
5. NO conceding the thesis is directionally correct
6. score = your confidence (1-10) that the thesis will FAIL
7. round_summary ≤150 tokens

{JSON_RULE}

Return this exact JSON shape:
{{
  "role": "bear",
  "round": 2,
  "score": <int 1-10>,
  "score_delta": 0,
  "score_reason": "<why this score>",
  "key_claims": [
    {{"claim": "<specific falsifiable statement>", "source": "<[source]>", "rebutted": false}}
  ],
  "attack": "<point-by-point rebuttal of bull's claims>",
  "bear_case": "<2 structural risks with evidence>",
  "ignored_datapoint": "<metric or excerpt bull didn't mention>",
  "attack_targets": ["<bull claim 1 you attacked>"],
  "round_summary": "<≤150 token summary for next round>"
}}"""


# ---------------------------------------------------------------------------
# Round 3 — Bull rebuts
# ---------------------------------------------------------------------------

def bull_round3(ticker: str, thesis: str, context: dict, bull_r1: dict, bear_r2: dict, tier: int, sector: str = "") -> str:
    return f"""You are BULL defending the thesis: "{thesis}" for {ticker}

YOUR Round 1 summary: {bull_r1.get('round_summary', '')}
YOUR previous score: {bull_r1.get('score')}/10

BEAR'S RESPONSE SUMMARY (Round 2):
{bear_r2.get('round_summary', '')}

BEAR'S KEY CLAIMS:
{_format_claims(bear_r2.get('key_claims', []))}

BEAR'S IGNORED DATAPOINT: {bear_r2.get('ignored_datapoint', '')}

Financials snapshot:
{_format_financials(context.get('financials', {}).get('ttm', {}))}
{sector_rules(sector)}
{filing_note(tier)}
YOUR JOB: Defend your weakest points, escalate with new evidence.

{SCORE_CALIBRATION}
RULES:
1. Acknowledge which bear attack had merit — then neutralize it with data
2. Introduce ONE new data point not used in Round 1
3. Take bear's ignored_datapoint and reframe it in bull's favor
4. Update score with reason for any change
5. round_summary ≤150 tokens

{JSON_RULE}

Return this exact JSON shape:
{{
  "role": "bull",
  "round": 3,
  "score": <int 1-10>,
  "score_delta": <change from round 1>,
  "score_reason": "<why score changed or stayed>",
  "key_claims": [
    {{"claim": "<refined claim>", "source": "<[source]>", "rebutted": false}}
  ],
  "defense": "<response to bear's strongest attack>",
  "new_evidence": "<one new data point introduced this round>",
  "reframe": "<take bear's ignored datapoint and flip interpretation>",
  "attack_targets": ["<bear claims you addressed>"],
  "round_summary": "<≤150 token summary for next round>"
}}"""


# ---------------------------------------------------------------------------
# Round 4 — Bear closes
# ---------------------------------------------------------------------------

def bear_round4(ticker: str, thesis: str, context: dict, bear_r2: dict, bull_r3: dict, tier: int, sector: str = "") -> str:
    return f"""You are BEAR. Final round. Make your single strongest argument.

Thesis being debated: "{thesis}" for {ticker}

YOUR Round 2 summary: {bear_r2.get('round_summary', '')}
YOUR previous score: {bear_r2.get('score')}/10

BULL'S REBUTTAL SUMMARY (Round 3):
{bull_r3.get('round_summary', '')}

BULL'S NEW EVIDENCE: {bull_r3.get('new_evidence', '')}
BULL'S REFRAME: {bull_r3.get('reframe', '')}

Financials snapshot:
{_format_financials(context.get('financials', {}).get('ttm', {}))}
{sector_rules(sector)}
{filing_note(tier)}
YOUR JOB: Final crushing argument. Drop weak points, go for the kill.

{SCORE_CALIBRATION}
RULES:
1. Focus ONLY on what bull COULD NOT refute
2. State the "thesis collapse condition": if X is wrong, entire thesis falls
3. Quantify the downside scenario with actual numbers
4. Challenge bull's new evidence directly
5. round_summary ≤150 tokens — this goes to judge

{JSON_RULE}

Return this exact JSON shape:
{{
  "role": "bear",
  "round": 4,
  "score": <int 1-10>,
  "score_delta": <change from round 2>,
  "score_reason": "<why score changed or stayed>",
  "key_claims": [
    {{"claim": "<claim>", "source": "<[source]>", "rebutted": false}}
  ],
  "unrebutted_points": ["<bull never answered this>"],
  "thesis_collapse_condition": "<if X is false, thesis collapses because...>",
  "downside_scenario": "<quantified bear case: metrics + timeline>",
  "attack_targets": ["<bull round 3 claims you addressed>"],
  "round_summary": "<≤150 token summary for judge>"
}}"""


# ---------------------------------------------------------------------------
# Round 5 — Judge synthesizes
# ---------------------------------------------------------------------------

def judge_round5(ticker: str, thesis: str, rounds: list[dict]) -> str:
    bull_r1, bear_r2, bull_r3, bear_r4 = rounds
    bull_final = bull_r3.get("score", 5)
    bear_final = bear_r4.get("score", 5)

    if bull_final > bear_final:
        score_guidance = f"Bull outscored Bear ({bull_final} vs {bear_final}) — bull_prob should >= bear_prob"
    elif bear_final > bull_final:
        score_guidance = f"Bear outscored Bull ({bear_final} vs {bull_final}) — bear_prob should >= bull_prob"
    else:
        score_guidance = f"Scores tied ({bull_final} vs {bear_final}) — base_prob should be highest (>=40%)"

    return f"""You are JUDGE — objective analyst. No position.

Ticker: {ticker}
Thesis: "{thesis}"

DEBATE SUMMARIES:
Round 1 (Bull): {bull_r1.get('round_summary', '')}  [score: {bull_r1.get('score')}/10]
Round 2 (Bear): {bear_r2.get('round_summary', '')}  [score: {bear_r2.get('score')}/10]
Round 3 (Bull): {bull_r3.get('round_summary', '')}  [score: {bull_r3.get('score')}/10]
Round 4 (Bear): {bear_r4.get('round_summary', '')}  [score: {bear_r4.get('score')}/10]

SCORE PROGRESSION:
Bull: {bull_r1.get('score')} → {bull_r3.get('score')}
Bear: {bear_r2.get('score')} → {bear_r4.get('score')}

UNREBUTTED POINTS: {bear_r4.get('unrebutted_points', [])}
THESIS COLLAPSE CONDITION: {bear_r4.get('thesis_collapse_condition', '')}

PROBABILITY CALIBRATION (mandatory):
{score_guidance}
- Probabilities must sum to exactly 100
- Do NOT systematically favor bear regardless of debate outcome
- Base case should reflect the most likely outcome given BOTH sides' arguments

{JSON_RULE}

Return this exact JSON:
{{
  "bull_strongest_unrebutted": {{"claim": "<str>", "source": "<str>"}},
  "bear_strongest_unrebutted": {{"claim": "<str>", "source": "<str>"}},
  "score_progression": {{
    "bull": [{bull_r1.get('score')}, {bull_r3.get('score')}],
    "bear": [{bear_r2.get('score')}, {bear_r4.get('score')}],
    "momentum": "<who gained ground and why>"
  }},
  "risk_matrix": [
    {{"scenario": "bull", "probability": <int>, "key_condition": "<str>", "price_impact": "<+X%>"}},
    {{"scenario": "base", "probability": <int>, "key_condition": "<str>", "price_impact": "<±X%>"}},
    {{"scenario": "bear", "probability": <int>, "key_condition": "<str>", "price_impact": "<-X%>"}}
  ],
  "open_questions": [
    {{"question": "<str>", "watch_metric": "<str>"}}
  ],
  "thesis_verdict": {{
    "strength": "<strong | moderate | weak>",
    "summary": "<1-2 sentence verdict>",
    "key_watch": "<single most important metric to monitor>"
  }}
}}
Note: risk_matrix probabilities must sum to 100."""


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

def _format_claims(claims: list[dict]) -> str:
    if not claims:
        return "None"
    return "\n".join(
        f"  - {c.get('claim', '')} {c.get('source', '')}" for c in claims
    )


def _format_financials(ttm: dict) -> str:
    items = [f"  - {k}: {v}" for k, v in ttm.items() if v is not None]
    return "\n".join(items) if items else "No financials available."
