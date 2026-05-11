"""
Market detector — pure function, no network calls.
Classifies a ticker into US (tier 1) or TH/SET (tier 2).
ADR detection (10-K → 20-F fallback) is handled in get_filing().
"""
from dataclasses import dataclass, field


@dataclass
class MarketInfo:
    ticker_raw:   str
    ticker_yf:    str
    ticker_clean: str
    market:       str        # "US" | "TH"
    exchange:     str        # "NYSE/NASDAQ" | "SET"
    tier:         int        # 1 = full (financials + filing + transcript), 2 = partial (financials only)
    filing_form:  str | None # "10-K" | "20-F" | None
    currency:     str        # "USD" | "THB"
    data_sources: list[str] = field(default_factory=list)


def detect_market(ticker: str) -> MarketInfo:
    """Classify ticker into market/tier without any network calls."""
    ticker = ticker.upper().strip()

    if ticker.endswith(".BK"):
        return MarketInfo(
            ticker_raw=ticker,
            ticker_yf=ticker,
            ticker_clean=ticker.removesuffix(".BK"),
            market="TH",
            exchange="SET",
            tier=2,
            filing_form=None,
            currency="THB",
            data_sources=["financials"],
        )

    return MarketInfo(
        ticker_raw=ticker,
        ticker_yf=ticker,
        ticker_clean=ticker,
        market="US",
        exchange="NYSE/NASDAQ",
        tier=1,
        filing_form="10-K",
        currency="USD",
        data_sources=["financials", "filing", "transcript"],
    )
