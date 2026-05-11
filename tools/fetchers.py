"""
Tool functions — each checks cache first, fetches on miss, writes back.
All accept MarketInfo instead of raw ticker strings.
"""
import asyncio
import httpx
import yfinance as yf
from db import cache
from tools.market_detector import MarketInfo

# ---------------------------------------------------------------------------
# SEC EDGAR helpers
# ---------------------------------------------------------------------------

EDGAR_BASE = "https://data.sec.gov"
HEADERS = {"User-Agent": "AlphaLens research@alphalens.local"}  # EDGAR requires this


# ---------------------------------------------------------------------------
# Individual fetchers (cache-aware)
# ---------------------------------------------------------------------------

async def get_filing(market: MarketInfo, year: int | None = None) -> dict:
    if market.tier == 2:
        return {"available": False, "reason": "No public filing API for SET"}

    # ADR detection — check yfinance country; if not US, switch to 20-F
    form_type = market.filing_form  # "10-K" by default
    try:
        info = yf.Ticker(market.ticker_yf).info
        country = info.get("country", "United States")
        if country and country != "United States":
            form_type = "20-F"
    except Exception:
        pass

    period = str(year) if year else "latest"
    key = cache.make_key(market.ticker_clean, form_type.replace("-", ""), period)

    hit = cache.get(key)
    if hit:
        print(f"  [cache hit] {key}")
        return hit

    print(f"  [fetch] {market.ticker_clean} {form_type} from EDGAR...")
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            sub_url = f"{EDGAR_BASE}/submissions/CIK{market.ticker_clean.upper().zfill(10)}.json"
            r = await client.get(sub_url, headers=HEADERS)
            r.raise_for_status()
            sub = r.json()

            filings    = sub.get("filings", {}).get("recent", {})
            forms      = filings.get("form", [])
            accessions = filings.get("accessionNumber", [])
            dates      = filings.get("filingDate", [])

            idx = next((i for i, f in enumerate(forms) if f == form_type), None)
            if idx is None:
                # Fallback: 10-K not found → try 20-F
                if form_type == "10-K":
                    idx = next((i for i, f in enumerate(forms) if f == "20-F"), None)
                    if idx is not None:
                        form_type = "20-F"
            if idx is None:
                return {"available": False, "error": f"No {form_type} found for {market.ticker_clean}", "sections": {}}

            accession  = accessions[idx].replace("-", "")
            filed_date = dates[idx]
            cik = str(sub.get("cik", "")).zfill(10)

            index_url = f"{EDGAR_BASE}/Archives/edgar/data/{int(cik)}/{accession}/index.json"
            idx_r = await client.get(index_url, headers=HEADERS)
            idx_r.raise_for_status()
            index = idx_r.json()

            primary_doc = None
            for item in index.get("directory", {}).get("item", []):
                name = item.get("name", "")
                if name.endswith((".htm", ".html")) and "ex" not in name.lower():
                    primary_doc = name
                    break

            if primary_doc:
                doc_url = f"{EDGAR_BASE}/Archives/edgar/data/{int(cik)}/{accession}/{primary_doc}"
                doc_r = await client.get(doc_url, headers=HEADERS)
                raw_text = doc_r.text[:50_000]
            else:
                raw_text = ""

            result = {
                "available":  True,
                "ticker":     market.ticker_clean,
                "form_type":  form_type,
                "filed_date": filed_date,
                "accession":  accession,
                "sections": {
                    "raw_excerpt": raw_text[:8_000],
                },
                "source": f"SEC EDGAR {form_type} filed {filed_date}",
            }

        except Exception as e:
            result = {
                "available": False,
                "error": str(e),
                "ticker": market.ticker_clean,
                "form_type": form_type,
                "sections": {},
            }

    cache.set(key, result, data_type=form_type.replace("-", ""))
    return result


async def get_transcript(market: MarketInfo, quarter: str = "latest", year: int | None = None) -> dict:
    if market.tier == 2:
        return {"available": False, "reason": "No transcript for SET"}

    period = f"{year}_{quarter}" if year else f"latest_{quarter}"
    key = cache.make_key(market.ticker_clean, "transcript", period)

    hit = cache.get(key)
    if hit:
        print(f"  [cache hit] {key}")
        return hit

    print(f"  [fetch] {market.ticker_clean} earnings transcript (8-K EX-99) from EDGAR...")
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            sub_url = f"{EDGAR_BASE}/submissions/CIK{market.ticker_clean.upper().zfill(10)}.json"
            r = await client.get(sub_url, headers=HEADERS)
            r.raise_for_status()
            sub = r.json()

            filings    = sub.get("filings", {}).get("recent", {})
            forms      = filings.get("form", [])
            accessions = filings.get("accessionNumber", [])
            dates      = filings.get("filingDate", [])

            idx = next((i for i, f in enumerate(forms) if f == "8-K"), None)
            if idx is None:
                return {"available": False, "error": "No 8-K found", "ticker": market.ticker_clean, "qa_pairs": [], "prepared_remarks": ""}

            accession  = accessions[idx].replace("-", "")
            filed_date = dates[idx]
            cik = str(sub.get("cik", "")).zfill(10)

            index_url = f"{EDGAR_BASE}/Archives/edgar/data/{int(cik)}/{accession}/index.json"
            idx_r = await client.get(index_url, headers=HEADERS)
            idx_r.raise_for_status()
            index = idx_r.json()

            ex99 = next(
                (item["name"] for item in index.get("directory", {}).get("item", [])
                 if "ex99" in item["name"].lower() or "ex-99" in item["name"].lower()),
                None
            )

            if ex99:
                doc_url = f"{EDGAR_BASE}/Archives/edgar/data/{int(cik)}/{accession}/{ex99}"
                doc_r = await client.get(doc_url, headers=HEADERS)
                raw = doc_r.text[:15_000]
            else:
                raw = ""

            result = {
                "available":        True,
                "ticker":           market.ticker_clean,
                "filed_date":       filed_date,
                "prepared_remarks": raw[:6_000],
                "qa_pairs":         [],
                "source":           f"SEC EDGAR 8-K EX-99 filed {filed_date}",
            }

        except Exception as e:
            result = {
                "available":        False,
                "error":            str(e),
                "ticker":           market.ticker_clean,
                "prepared_remarks": "",
                "qa_pairs":         [],
            }

    cache.set(key, result, data_type="transcript")
    return result


async def get_financials(market: MarketInfo, periods: int = 8) -> dict:
    key = cache.make_key(market.ticker_clean, "financials", f"{periods}Q")

    hit = cache.get(key)
    if hit:
        print(f"  [cache hit] {key}")
        return hit

    print(f"  [fetch] {market.ticker_clean} financials via yfinance...")
    try:
        t = yf.Ticker(market.ticker_yf)
        info = t.info or {}

        ttm = {
            "market_cap":       info.get("marketCap"),
            "revenue_ttm":      info.get("totalRevenue"),
            "gross_margin":     info.get("grossMargins"),
            "operating_margin": info.get("operatingMargins"),
            "net_margin":       info.get("profitMargins"),
            "pe_ratio":         info.get("trailingPE"),
            "forward_pe":       info.get("forwardPE"),
            "ev_ebitda":        info.get("enterpriseToEbitda"),
            "price_to_book":    info.get("priceToBook"),
            "debt_to_equity":   info.get("debtToEquity"),
            "current_ratio":    info.get("currentRatio"),
            "roe":              info.get("returnOnEquity"),
            "fcf":              info.get("freeCashflow"),
            "revenue_growth":   info.get("revenueGrowth"),
            "earnings_growth":  info.get("earningsGrowth"),
        }

        result = {
            "ticker":   market.ticker_clean,
            "currency": info.get("currency", market.currency),
            "sector":   info.get("sector", ""),
            "industry": info.get("industry", ""),
            "ttm":      ttm,
            "source":   "yfinance",
        }

    except Exception as e:
        result = {"error": str(e), "ticker": market.ticker_clean, "ttm": {}}

    cache.set(key, result, data_type="financials")
    return result


# ---------------------------------------------------------------------------
# Round 0: assemble context_packet
# ---------------------------------------------------------------------------

async def build_context_packet(market: MarketInfo, thesis: str) -> dict:
    """Fetch data sources in parallel for tier 1; financials only for tier 2."""
    print(f"\n[Round 0] Fetching context for {market.ticker_clean} (parallel)...")

    if market.tier == 1:
        filing, transcript, financials = await asyncio.gather(
            get_filing(market),
            get_transcript(market),
            get_financials(market),
        )
    else:
        financials = await get_financials(market)
        filing     = {"available": False}
        transcript = {"available": False}

    return {
        "ticker":      market.ticker_clean,
        "thesis":      thesis,
        "market_info": market.__dict__,
        "financials":  financials,
        "filing":      filing,
        "transcript":  transcript,
    }
