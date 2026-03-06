"""
FundamentalAnalyzer: news sentiment, calendario economico, contesto macro.
Usa Finnhub (gratuito) per news e JBlanked API per il calendario economico.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

import requests

import config


@dataclass
class NewsItem:
    headline: str
    source: str
    sentiment: str      # "positive", "negative", "neutral"
    sentiment_score: float  # -1.0 → +1.0
    url: str
    datetime_utc: str


@dataclass
class EconomicEvent:
    time_utc: str
    currency: str
    event: str
    impact: str         # "High", "Medium", "Low"
    previous: str
    forecast: str
    actual: str


@dataclass
class FundamentalContext:
    news: list[NewsItem] = field(default_factory=list)
    economic_events_today: list[EconomicEvent] = field(default_factory=list)
    high_impact_events: list[EconomicEvent] = field(default_factory=list)
    overall_sentiment: str = "neutral"   # "bullish_usd", "bearish_usd", "neutral"
    sentiment_score: float = 0.0
    dxy_context: str = ""
    risk_sentiment: str = "neutral"      # "risk-on", "risk-off", "neutral"
    summary_text: str = ""


class FundamentalAnalyzer:
    """Analisi fondamentale: news, sentiment e calendario economico."""

    FINNHUB_BASE = "https://finnhub.io/api/v1"
    JBLANKED_BASE = "https://www.jblanked.com/news/api"

    # Keyword per rilevare risk sentiment
    RISK_OFF_KEYWORDS = ["inflation", "recession", "default", "crisis", "war", "conflict",
                         "fed hike", "rate hike", "tariff", "sanction"]
    RISK_ON_KEYWORDS  = ["growth", "recovery", "jobs", "nfp beat", "gdp beat", "rally",
                         "stimulus", "rate cut", "dovish"]

    def __init__(self):
        self._cache: dict[str, dict] = {}
        self._cache_ttl = 600  # 10 minuti

    def get_full_context(self) -> FundamentalContext:
        """Raccoglie tutto il contesto fondamentale."""
        ctx = FundamentalContext()

        ctx.news = self._get_market_news()
        ctx.economic_events_today = self._get_economic_calendar()
        ctx.high_impact_events = [e for e in ctx.economic_events_today if e.impact == "High"]

        if ctx.news:
            scores = [n.sentiment_score for n in ctx.news]
            ctx.sentiment_score = sum(scores) / len(scores)
            if ctx.sentiment_score > 0.1:
                ctx.overall_sentiment = "bullish_usd" if ctx.sentiment_score > 0.2 else "neutral"
            elif ctx.sentiment_score < -0.1:
                ctx.overall_sentiment = "bearish_usd" if ctx.sentiment_score < -0.2 else "neutral"

        ctx.risk_sentiment = self._assess_risk_sentiment(ctx.news, ctx.high_impact_events)
        ctx.summary_text = self._build_summary(ctx)

        return ctx

    def get_news_for_pair(self, symbol: str) -> list[NewsItem]:
        """News specifiche per un pair (es. EUR/USD → cerca EUR, USD, forex)."""
        symbol_map = {
            "EURUSD=X": ["EUR", "USD", "euro", "dollar", "ECB", "Fed"],
            "GBPUSD=X": ["GBP", "pound", "sterling", "BOE", "USD"],
            "USDJPY=X": ["JPY", "yen", "BOJ", "USD"],
            "USDCHF=X": ["CHF", "franc", "SNB", "USD"],
            "AUDUSD=X": ["AUD", "aussie", "RBA", "USD"],
            "USDCAD=X": ["CAD", "loonie", "BOC", "USD", "oil"],
            "GC=F":     ["gold", "XAU", "Fed", "inflation", "yields"],
            "BTC-USD":  ["bitcoin", "BTC", "crypto", "SEC", "ETF"],
        }
        keywords = symbol_map.get(symbol, [])
        all_news = self._get_market_news()
        if not keywords:
            return all_news[:5]
        filtered = [
            n for n in all_news
            if any(kw.lower() in n.headline.lower() for kw in keywords)
        ]
        return filtered[:5] if filtered else all_news[:3]

    # ──────────────────────────────────────────────────────────────────────────
    # Internals
    # ──────────────────────────────────────────────────────────────────────────

    def _get_market_news(self) -> list[NewsItem]:
        """Fetch news da Finnhub (categoria: forex, crypto)."""
        cached = self._cache.get("news")
        if cached and (time.time() - cached["ts"]) < self._cache_ttl:
            return cached["data"]

        items: list[NewsItem] = []

        if not config.FINNHUB_API_KEY or config.FINNHUB_API_KEY == "your-finnhub-key-here":
            return self._mock_news()

        try:
            for category in ["forex", "crypto"]:
                resp = requests.get(
                    f"{self.FINNHUB_BASE}/news",
                    params={"category": category, "token": config.FINNHUB_API_KEY},
                    timeout=10,
                )
                if resp.status_code == 200:
                    for art in resp.json()[:10]:
                        sentiment, score = self._classify_sentiment(art.get("headline", ""))
                        items.append(NewsItem(
                            headline=art.get("headline", ""),
                            source=art.get("source", ""),
                            sentiment=sentiment,
                            sentiment_score=score,
                            url=art.get("url", ""),
                            datetime_utc=datetime.fromtimestamp(
                                art.get("datetime", 0), tz=timezone.utc
                            ).strftime("%H:%M UTC"),
                        ))
        except Exception as e:
            print(f"[Fundamental] Errore news Finnhub: {e}")
            items = self._mock_news()

        self._cache["news"] = {"data": items, "ts": time.time()}
        return items

    def _get_economic_calendar(self) -> list[EconomicEvent]:
        """Fetch calendario economico da JBlanked API (gratuito)."""
        cached = self._cache.get("calendar")
        if cached and (time.time() - cached["ts"]) < self._cache_ttl:
            return cached["data"]

        events: list[EconomicEvent] = []

        try:
            # JBlanked API — calendar giornaliero da ForexFactory
            resp = requests.get(
                f"{self.JBLANKED_BASE}/forex-factory/calendar/day/",
                timeout=10,
            )
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, list):
                    for ev in data:
                        impact = ev.get("impact", ev.get("volatility", "Medium"))
                        if isinstance(impact, int):
                            impact = "High" if impact >= 3 else ("Medium" if impact == 2 else "Low")
                        events.append(EconomicEvent(
                            time_utc=ev.get("time", ev.get("date", "N/A")),
                            currency=ev.get("currency", ev.get("country", "")),
                            event=ev.get("event", ev.get("name", ev.get("title", ""))),
                            impact=str(impact),
                            previous=str(ev.get("previous", "")),
                            forecast=str(ev.get("forecast", ev.get("consensus", ""))),
                            actual=str(ev.get("actual", "")),
                        ))
        except Exception as e:
            print(f"[Fundamental] Errore calendario: {e}")
            events = self._mock_calendar()

        if not events:
            events = self._mock_calendar()

        self._cache["calendar"] = {"data": events, "ts": time.time()}
        return events

    def _classify_sentiment(self, text: str) -> tuple[str, float]:
        """Classifica sentiment di un testo news in modo semplice (keyword-based)."""
        text_lower = text.lower()

        positive_words = ["rise", "rally", "surge", "gain", "beat", "strong",
                          "bullish", "high", "growth", "recovery", "up", "positive"]
        negative_words = ["fall", "drop", "decline", "miss", "weak", "bearish",
                          "low", "recession", "crisis", "down", "negative", "risk"]

        pos = sum(1 for w in positive_words if w in text_lower)
        neg = sum(1 for w in negative_words if w in text_lower)
        total = pos + neg

        if total == 0:
            return "neutral", 0.0

        score = (pos - neg) / total
        if score > 0.2:
            return "positive", score
        elif score < -0.2:
            return "negative", score
        return "neutral", score

    def _assess_risk_sentiment(
        self, news: list[NewsItem], high_events: list[EconomicEvent]
    ) -> str:
        """Valuta il sentiment risk-on/risk-off del mercato."""
        all_text = " ".join(n.headline.lower() for n in news)
        all_text += " ".join(e.event.lower() for e in high_events)

        risk_off = sum(1 for kw in self.RISK_OFF_KEYWORDS if kw in all_text)
        risk_on  = sum(1 for kw in self.RISK_ON_KEYWORDS  if kw in all_text)

        if risk_off > risk_on + 1:
            return "risk-off"
        elif risk_on > risk_off + 1:
            return "risk-on"
        return "neutral"

    def _build_summary(self, ctx: FundamentalContext) -> str:
        """Costruisce testo riassuntivo del contesto fondamentale."""
        lines = []

        # Sentiment
        if ctx.risk_sentiment == "risk-off":
            lines.append("🔴 Risk Sentiment: RISK-OFF — Avversione al rischio dominante")
        elif ctx.risk_sentiment == "risk-on":
            lines.append("🟢 Risk Sentiment: RISK-ON — Propensione al rischio")
        else:
            lines.append("⚪ Risk Sentiment: NEUTRO")

        # High impact events
        if ctx.high_impact_events:
            lines.append(f"\n⚡ Eventi HIGH IMPACT oggi ({len(ctx.high_impact_events)}):")
            for ev in ctx.high_impact_events[:5]:
                actual = f" → Actual: {ev.actual}" if ev.actual and ev.actual != "None" else ""
                lines.append(f"  • [{ev.time_utc}] {ev.currency} — {ev.event} "
                              f"(Prev: {ev.previous} | Fcast: {ev.forecast}{actual})")
        else:
            lines.append("\n✅ Nessun evento HIGH IMPACT in calendario oggi")

        # Top news
        if ctx.news:
            lines.append("\n📰 News principali:")
            for n in ctx.news[:3]:
                emoji = "📈" if n.sentiment == "positive" else ("📉" if n.sentiment == "negative" else "📰")
                lines.append(f"  {emoji} {n.headline[:80]}...")

        return "\n".join(lines)

    # ── Mock data (fallback senza API keys) ───────────────────────────────────

    def _mock_news(self) -> list[NewsItem]:
        return [
            NewsItem(
                headline="[Demo] Configura FINNHUB_API_KEY in .env per news reali",
                source="Sistema",
                sentiment="neutral",
                sentiment_score=0.0,
                url="",
                datetime_utc=datetime.now(timezone.utc).strftime("%H:%M UTC"),
            )
        ]

    def _mock_calendar(self) -> list[EconomicEvent]:
        return [
            EconomicEvent(
                time_utc="N/A",
                currency="USD",
                event="[Demo] Configura .env per calendario reale",
                impact="Low",
                previous="",
                forecast="",
                actual="",
            )
        ]
