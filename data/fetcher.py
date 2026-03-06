"""
DataFetcher: scarica dati OHLCV per Forex, Gold e Crypto.
Usa yfinance come fonte primaria con cache in-memory.
"""

from __future__ import annotations

import time
import warnings
from datetime import datetime, timezone
from typing import Optional

import pandas as pd
import yfinance as yf

import config

warnings.filterwarnings("ignore", category=FutureWarning)


class DataFetcher:
    """Scarica e cachea dati OHLCV per tutti gli asset configurati."""

    def __init__(self):
        self._cache: dict[str, dict] = {}
        self._cache_ttl_seconds: int = 300  # 5 minuti

    # ──────────────────────────────────────────────────────────────────────────
    # Public API
    # ──────────────────────────────────────────────────────────────────────────

    def get_ohlcv(self, symbol: str, timeframe: str = "1h") -> Optional[pd.DataFrame]:
        """
        Scarica dati OHLCV per symbol e timeframe.

        Args:
            symbol: ticker Yahoo Finance (es. 'EURUSD=X', 'GC=F', 'BTC-USD')
            timeframe: '15m', '1h', '4h', '1d'

        Returns:
            DataFrame con colonne [Open, High, Low, Close, Volume]
            oppure None se errore.
        """
        cache_key = f"{symbol}_{timeframe}"
        cached = self._cache.get(cache_key)
        if cached and (time.time() - cached["ts"]) < self._cache_ttl_seconds:
            return cached["df"].copy()

        df = self._fetch_yfinance(symbol, timeframe)
        if df is not None and not df.empty:
            self._cache[cache_key] = {"df": df, "ts": time.time()}
        return df

    def get_current_price(self, symbol: str) -> Optional[float]:
        """Ritorna l'ultimo prezzo disponibile per symbol."""
        df = self.get_ohlcv(symbol, "1h")
        if df is not None and not df.empty:
            return float(df["Close"].iloc[-1])
        return None

    def get_multi_timeframe(self, symbol: str) -> dict[str, Optional[pd.DataFrame]]:
        """Scarica dati su tutti i timeframe principali per un symbol."""
        return {
            "15m": self.get_ohlcv(symbol, "15m"),
            "1h":  self.get_ohlcv(symbol, "1h"),
            "4h":  self.get_ohlcv(symbol, "4h"),
            "1d":  self.get_ohlcv(symbol, "1d"),
        }

    def get_all_pairs_data(self, timeframe: str = "1h") -> dict[str, Optional[pd.DataFrame]]:
        """Scarica dati per tutti i pair configurati."""
        results = {}
        for pair in config.ALL_PAIRS:
            results[pair] = self.get_ohlcv(pair, timeframe)
        return results

    def get_dxy_data(self) -> Optional[pd.DataFrame]:
        """Scarica dati per DXY (US Dollar Index)."""
        return self.get_ohlcv("DX=F", "1d")

    # ──────────────────────────────────────────────────────────────────────────
    # Internals
    # ──────────────────────────────────────────────────────────────────────────

    def _fetch_yfinance(self, symbol: str, timeframe: str) -> Optional[pd.DataFrame]:
        """Fetch da Yahoo Finance con gestione 4h (aggregazione da 1h)."""
        try:
            if timeframe == "4h":
                df_1h = self._fetch_raw_yfinance(symbol, "1h", period="60d")
                if df_1h is None or df_1h.empty:
                    return None
                return self._resample_to_4h(df_1h)
            else:
                interval = config.YF_INTERVAL_MAP.get(timeframe, timeframe)
                period = config.YF_PERIOD_MAP.get(timeframe, "30d")
                return self._fetch_raw_yfinance(symbol, interval, period=period)
        except Exception as e:
            print(f"[DataFetcher] Errore fetch {symbol} {timeframe}: {e}")
            return None

    def _fetch_raw_yfinance(
        self,
        symbol: str,
        interval: str,
        period: str = "30d",
    ) -> Optional[pd.DataFrame]:
        ticker = yf.Ticker(symbol)
        df = ticker.history(period=period, interval=interval, auto_adjust=True)
        if df is None or df.empty:
            return None
        # Normalizza colonne
        df = df[["Open", "High", "Low", "Close", "Volume"]].copy()
        df.index = pd.to_datetime(df.index, utc=True)
        df.index.name = "Datetime"
        df = df.dropna()
        # Limita ai più recenti N candles
        if len(df) > config.CANDLES_HISTORY:
            df = df.tail(config.CANDLES_HISTORY)
        return df

    @staticmethod
    def _resample_to_4h(df_1h: pd.DataFrame) -> pd.DataFrame:
        """Aggrega candele 1h in 4h."""
        df = df_1h.copy()
        df_4h = df.resample("4h").agg({
            "Open":   "first",
            "High":   "max",
            "Low":    "min",
            "Close":  "last",
            "Volume": "sum",
        }).dropna()
        return df_4h
