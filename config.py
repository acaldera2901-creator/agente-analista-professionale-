"""
Configurazione centralizzata per Agente Analista Professionale.
Carica tutte le impostazioni da .env con valori di default sensati.
"""

import os
from dotenv import load_dotenv

load_dotenv()


# ─── API Keys ───────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY", "")
FINNHUB_API_KEY: str = os.getenv("FINNHUB_API_KEY", "")
TELEGRAM_BOT_TOKEN: str = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID: str = os.getenv("TELEGRAM_CHAT_ID", "")

# ─── Modello AI ─────────────────────────────────────────────────────────────
CLAUDE_MODEL: str = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")

# ─── Scheduling ─────────────────────────────────────────────────────────────
ANALYSIS_HOUR: int = int(os.getenv("ANALYSIS_HOUR", "7"))
ANALYSIS_MINUTE: int = int(os.getenv("ANALYSIS_MINUTE", "30"))
TIMEZONE: str = os.getenv("TIMEZONE", "Europe/Rome")

# ─── Asset da analizzare ─────────────────────────────────────────────────────
def _parse_pairs(env_var: str, default: str) -> list[str]:
    raw = os.getenv(env_var, default)
    return [p.strip() for p in raw.split(",") if p.strip()]

FOREX_PAIRS: list[str] = _parse_pairs(
    "FOREX_PAIRS", "EURUSD=X,GBPUSD=X,USDJPY=X,USDCHF=X,AUDUSD=X,USDCAD=X"
)
METALS_PAIRS: list[str] = _parse_pairs("METALS_PAIRS", "GC=F")
CRYPTO_PAIRS: list[str] = _parse_pairs("CRYPTO_PAIRS", "BTC-USD")

ALL_PAIRS: list[str] = FOREX_PAIRS + METALS_PAIRS + CRYPTO_PAIRS

# Nomi display (per output umano)
PAIR_DISPLAY_NAMES: dict[str, str] = {
    "EURUSD=X": "EUR/USD",
    "GBPUSD=X": "GBP/USD",
    "USDJPY=X": "USD/JPY",
    "USDCHF=X": "USD/CHF",
    "AUDUSD=X": "AUD/USD",
    "USDCAD=X": "USD/CAD",
    "NZDUSD=X": "NZD/USD",
    "EURGBP=X": "EUR/GBP",
    "GC=F":     "XAUUSD (Oro)",
    "BTC-USD":  "BTC/USD",
    "ETH-USD":  "ETH/USD",
}

def display_name(pair: str) -> str:
    return PAIR_DISPLAY_NAMES.get(pair, pair)

# ─── Timeframe ───────────────────────────────────────────────────────────────
PRIMARY_TIMEFRAME: str = os.getenv("PRIMARY_TIMEFRAME", "4h")
SECONDARY_TIMEFRAME: str = os.getenv("SECONDARY_TIMEFRAME", "1h")
ENTRY_TIMEFRAME: str = os.getenv("ENTRY_TIMEFRAME", "15m")
DAILY_TIMEFRAME: str = "1d"

# Mapping timeframe Yahoo Finance → intervalli download
YF_INTERVAL_MAP: dict[str, str] = {
    "15m": "15m",
    "1h":  "1h",
    "4h":  "1h",   # yfinance non ha 4h nativo, aggrega da 1h
    "1d":  "1d",
}

YF_PERIOD_MAP: dict[str, str] = {
    "15m": "5d",
    "1h":  "30d",
    "4h":  "60d",
    "1d":  "365d",
}

CANDLES_HISTORY: int = int(os.getenv("CANDLES_HISTORY", "200"))

# ─── Sessioni di Mercato (UTC) ────────────────────────────────────────────────
SESSIONS: dict[str, dict] = {
    "asian":  {"start": 0,  "end": 9,  "label": "Sessione Asiatica",   "emoji": "🌏"},
    "london": {"start": 7,  "end": 16, "label": "Sessione Londra",     "emoji": "🇬🇧"},
    "newyork":{"start": 13, "end": 22, "label": "Sessione New York",   "emoji": "🇺🇸"},
}

# ─── Scoring Setup ────────────────────────────────────────────────────────────
SCORE_THRESHOLDS: dict[str, int] = {
    "excellent": 80,
    "good":      60,
    "average":   40,
}

SCORE_LABELS: dict[str, str] = {
    "excellent": "🟢 SETUP ISTITUZIONALE — Via libera.",
    "good":      "🟡 SETUP ACCETTABILE — Entrare con rischio dimezzato (0.5%).",
    "average":   "🟠 SETUP MEDIO — Aspettare migliore confluenza.",
    "poor":      "🔴 TRADE RIFIUTATO — Setup insufficiente.",
}

# ─── Indicatori Tecnici ───────────────────────────────────────────────────────
EMA_PERIODS: list[int] = [9, 21, 50, 200]
RSI_PERIOD: int = 14
ATR_PERIOD: int = 14
BB_PERIOD: int = 20
BB_STD: float = 2.0
MACD_FAST: int = 12
MACD_SLOW: int = 26
MACD_SIGNAL: int = 9
STOCH_K: int = 14
STOCH_D: int = 3

# Livelli Fibonacci standard
FIB_LEVELS: list[float] = [0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0, 1.272, 1.618]

# ─── Validazione configurazione ──────────────────────────────────────────────
def validate_config() -> list[str]:
    """Restituisce lista di warning per configurazioni mancanti."""
    warnings = []
    if not ANTHROPIC_API_KEY or ANTHROPIC_API_KEY.startswith("sk-ant-your"):
        warnings.append("ANTHROPIC_API_KEY non configurata — l'agente AI non funzionerà.")
    if not FINNHUB_API_KEY or FINNHUB_API_KEY == "your-finnhub-key-here":
        warnings.append("FINNHUB_API_KEY non configurata — news e sentiment disabilitati.")
    if not TELEGRAM_BOT_TOKEN:
        warnings.append("TELEGRAM_BOT_TOKEN non configurato — notifiche Telegram disabilitate.")
    return warnings
