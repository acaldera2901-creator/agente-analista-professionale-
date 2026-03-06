"""
TechnicalAnalyzer: calcola tutti gli indicatori tecnici su DataFrame OHLCV.
Usa pandas-ta per RSI, MACD, BB, EMA, ATR, Stochastic + logica custom per S/R e Fibonacci.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np
import pandas as pd
import pandas_ta as ta

import config


# ─── Strutture dati output ───────────────────────────────────────────────────

@dataclass
class TrendSignal:
    direction: str          # "bullish", "bearish", "neutral"
    strength: float         # 0.0–1.0
    ema_9: float
    ema_21: float
    ema_50: float
    ema_200: float
    price: float
    above_200_ema: bool

@dataclass
class MomentumSignal:
    rsi: float
    rsi_signal: str         # "overbought", "oversold", "neutral"
    macd: float
    macd_signal_line: float
    macd_histogram: float
    macd_cross: str         # "bullish_cross", "bearish_cross", "none"
    stoch_k: float
    stoch_d: float
    stoch_signal: str       # "overbought", "oversold", "neutral"

@dataclass
class VolatilitySignal:
    atr: float
    atr_pct: float          # ATR come % del prezzo
    bb_upper: float
    bb_lower: float
    bb_mid: float
    bb_width: float
    bb_position: float      # 0=lower band, 1=upper band
    is_squeeze: bool

@dataclass
class KeyLevels:
    support_levels: list[float] = field(default_factory=list)
    resistance_levels: list[float] = field(default_factory=list)
    pivot: float = 0.0
    pivot_r1: float = 0.0
    pivot_r2: float = 0.0
    pivot_s1: float = 0.0
    pivot_s2: float = 0.0
    fib_levels: dict[str, float] = field(default_factory=dict)

@dataclass
class TechnicalSummary:
    symbol: str
    timeframe: str
    current_price: float
    trend: TrendSignal
    momentum: MomentumSignal
    volatility: VolatilitySignal
    levels: KeyLevels
    overall_bias: str       # "strong_bullish", "bullish", "neutral", "bearish", "strong_bearish"
    bias_score: float       # -1.0 (forte bearish) → +1.0 (forte bullish)


# ─── Analizzatore ────────────────────────────────────────────────────────────

class TechnicalAnalyzer:
    """Calcola indicatori tecnici completi su un DataFrame OHLCV."""

    def analyze(self, df: pd.DataFrame, symbol: str, timeframe: str) -> Optional[TechnicalSummary]:
        """
        Analisi tecnica completa su DataFrame OHLCV.

        Returns:
            TechnicalSummary o None se dati insufficienti.
        """
        if df is None or len(df) < 50:
            return None

        df = df.copy()
        close = df["Close"]
        high = df["High"]
        low = df["Low"]
        price = float(close.iloc[-1])

        trend = self._calc_trend(df, price)
        momentum = self._calc_momentum(df, price)
        volatility = self._calc_volatility(df, price)
        levels = self._calc_levels(df, price)
        bias, bias_score = self._calc_overall_bias(trend, momentum)

        return TechnicalSummary(
            symbol=symbol,
            timeframe=timeframe,
            current_price=price,
            trend=trend,
            momentum=momentum,
            volatility=volatility,
            levels=levels,
            overall_bias=bias,
            bias_score=bias_score,
        )

    # ──────────────────────────────────────────────────────────────────────────

    def _calc_trend(self, df: pd.DataFrame, price: float) -> TrendSignal:
        close = df["Close"]

        emas = {}
        for period in config.EMA_PERIODS:
            ema_series = ta.ema(close, length=period)
            emas[period] = float(ema_series.iloc[-1]) if ema_series is not None else price

        # Direzione trend
        bullish_signals = sum([
            price > emas[9],
            price > emas[21],
            price > emas[50],
            price > emas[200],
            emas[9] > emas[21],
            emas[21] > emas[50],
        ])
        strength = bullish_signals / 6.0

        if strength >= 0.67:
            direction = "bullish"
        elif strength <= 0.33:
            direction = "bearish"
        else:
            direction = "neutral"

        return TrendSignal(
            direction=direction,
            strength=strength,
            ema_9=emas[9],
            ema_21=emas[21],
            ema_50=emas[50],
            ema_200=emas[200],
            price=price,
            above_200_ema=price > emas[200],
        )

    def _calc_momentum(self, df: pd.DataFrame, price: float) -> MomentumSignal:
        close = df["Close"]

        # RSI
        rsi_series = ta.rsi(close, length=config.RSI_PERIOD)
        rsi = float(rsi_series.iloc[-1]) if rsi_series is not None else 50.0
        if rsi >= 70:
            rsi_signal = "overbought"
        elif rsi <= 30:
            rsi_signal = "oversold"
        else:
            rsi_signal = "neutral"

        # MACD
        macd_df = ta.macd(close, fast=config.MACD_FAST, slow=config.MACD_SLOW, signal=config.MACD_SIGNAL)
        macd_col = f"MACD_{config.MACD_FAST}_{config.MACD_SLOW}_{config.MACD_SIGNAL}"
        sig_col = f"MACDs_{config.MACD_FAST}_{config.MACD_SLOW}_{config.MACD_SIGNAL}"
        hist_col = f"MACDh_{config.MACD_FAST}_{config.MACD_SLOW}_{config.MACD_SIGNAL}"

        macd_val = float(macd_df[macd_col].iloc[-1]) if macd_df is not None else 0.0
        macd_sig = float(macd_df[sig_col].iloc[-1]) if macd_df is not None else 0.0
        macd_hist = float(macd_df[hist_col].iloc[-1]) if macd_df is not None else 0.0
        prev_hist = float(macd_df[hist_col].iloc[-2]) if (macd_df is not None and len(macd_df) > 1) else 0.0

        if prev_hist < 0 and macd_hist > 0:
            macd_cross = "bullish_cross"
        elif prev_hist > 0 and macd_hist < 0:
            macd_cross = "bearish_cross"
        else:
            macd_cross = "none"

        # Stochastic
        stoch_df = ta.stoch(df["High"], df["Low"], close, k=config.STOCH_K, d=config.STOCH_D)
        k_col = f"STOCHk_{config.STOCH_K}_{config.STOCH_D}_3"
        d_col = f"STOCHd_{config.STOCH_K}_{config.STOCH_D}_3"

        stoch_k = float(stoch_df[k_col].iloc[-1]) if (stoch_df is not None and k_col in stoch_df.columns) else 50.0
        stoch_d = float(stoch_df[d_col].iloc[-1]) if (stoch_df is not None and d_col in stoch_df.columns) else 50.0

        if stoch_k >= 80:
            stoch_signal = "overbought"
        elif stoch_k <= 20:
            stoch_signal = "oversold"
        else:
            stoch_signal = "neutral"

        return MomentumSignal(
            rsi=rsi,
            rsi_signal=rsi_signal,
            macd=macd_val,
            macd_signal_line=macd_sig,
            macd_histogram=macd_hist,
            macd_cross=macd_cross,
            stoch_k=stoch_k,
            stoch_d=stoch_d,
            stoch_signal=stoch_signal,
        )

    def _calc_volatility(self, df: pd.DataFrame, price: float) -> VolatilitySignal:
        close = df["Close"]
        high = df["High"]
        low = df["Low"]

        # ATR
        atr_series = ta.atr(high, low, close, length=config.ATR_PERIOD)
        atr = float(atr_series.iloc[-1]) if atr_series is not None else 0.0
        atr_pct = (atr / price * 100) if price > 0 else 0.0

        # Bollinger Bands
        bb_df = ta.bbands(close, length=config.BB_PERIOD, std=config.BB_STD)
        bb_upper_col = f"BBU_{config.BB_PERIOD}_{config.BB_STD}"
        bb_lower_col = f"BBL_{config.BB_PERIOD}_{config.BB_STD}"
        bb_mid_col   = f"BBM_{config.BB_PERIOD}_{config.BB_STD}"

        bb_upper = float(bb_df[bb_upper_col].iloc[-1]) if (bb_df is not None and bb_upper_col in bb_df.columns) else price * 1.01
        bb_lower = float(bb_df[bb_lower_col].iloc[-1]) if (bb_df is not None and bb_lower_col in bb_df.columns) else price * 0.99
        bb_mid   = float(bb_df[bb_mid_col].iloc[-1])   if (bb_df is not None and bb_mid_col   in bb_df.columns) else price

        bb_width = bb_upper - bb_lower
        bb_position = (price - bb_lower) / bb_width if bb_width > 0 else 0.5

        # Squeeze: BB width < media storica × 0.5
        if bb_df is not None and bb_upper_col in bb_df.columns:
            widths = bb_df[bb_upper_col] - bb_df[bb_lower_col]
            mean_width = float(widths.mean())
            is_squeeze = bb_width < mean_width * 0.5
        else:
            is_squeeze = False

        return VolatilitySignal(
            atr=atr,
            atr_pct=atr_pct,
            bb_upper=bb_upper,
            bb_lower=bb_lower,
            bb_mid=bb_mid,
            bb_width=bb_width,
            bb_position=bb_position,
            is_squeeze=is_squeeze,
        )

    def _calc_levels(self, df: pd.DataFrame, price: float) -> KeyLevels:
        # Pivot Points (Classic) sull'ultima candela D1 o ultima sessione
        last = df.iloc[-1]
        prev = df.iloc[-2] if len(df) > 1 else last

        h = float(prev["High"])
        l = float(prev["Low"])
        c = float(prev["Close"])

        pivot  = (h + l + c) / 3
        r1 = 2 * pivot - l
        r2 = pivot + (h - l)
        s1 = 2 * pivot - h
        s2 = pivot - (h - l)

        # Swing Highs/Lows per S/R dinamici (lookback 20 candele)
        lookback = min(50, len(df))
        recent = df.tail(lookback)
        swing_highs = self._find_swing_highs(recent, n=3)
        swing_lows = self._find_swing_lows(recent, n=3)

        # Fibonacci (swing high → low del range recente)
        swing_high = float(recent["High"].max())
        swing_low  = float(recent["Low"].min())
        fib_range = swing_high - swing_low
        fib_levels: dict[str, float] = {}
        for level in config.FIB_LEVELS:
            label = f"{level:.1%}".replace("%", "")
            # Retracement da high → low
            fib_levels[label] = swing_high - (fib_range * level)

        return KeyLevels(
            support_levels=sorted(swing_lows, reverse=True)[:4],
            resistance_levels=sorted(swing_highs)[:4],
            pivot=pivot,
            pivot_r1=r1,
            pivot_r2=r2,
            pivot_s1=s1,
            pivot_s2=s2,
            fib_levels=fib_levels,
        )

    def _calc_overall_bias(
        self, trend: TrendSignal, momentum: MomentumSignal
    ) -> tuple[str, float]:
        score = 0.0

        # Trend contribuisce per 60%
        if trend.direction == "bullish":
            score += 0.6 * trend.strength
        elif trend.direction == "bearish":
            score -= 0.6 * trend.strength

        # Momentum contribuisce per 40%
        mom_score = 0.0
        if momentum.rsi_signal == "oversold":
            mom_score += 0.4
        elif momentum.rsi_signal == "overbought":
            mom_score -= 0.4
        else:
            mom_score += (momentum.rsi - 50) / 50 * 0.3

        if momentum.macd_histogram > 0:
            mom_score += 0.2
        elif momentum.macd_histogram < 0:
            mom_score -= 0.2

        score += mom_score * 0.4
        score = max(-1.0, min(1.0, score))

        if score >= 0.5:
            bias = "strong_bullish"
        elif score >= 0.2:
            bias = "bullish"
        elif score <= -0.5:
            bias = "strong_bearish"
        elif score <= -0.2:
            bias = "bearish"
        else:
            bias = "neutral"

        return bias, score

    @staticmethod
    def _find_swing_highs(df: pd.DataFrame, n: int = 3) -> list[float]:
        """Trova i principali swing high nel DataFrame."""
        highs = df["High"].values
        swing_highs = []
        for i in range(2, len(highs) - 2):
            if highs[i] == max(highs[i-2:i+3]):
                swing_highs.append(float(highs[i]))
        return sorted(set(swing_highs))[-n:] if swing_highs else [float(df["High"].max())]

    @staticmethod
    def _find_swing_lows(df: pd.DataFrame, n: int = 3) -> list[float]:
        """Trova i principali swing low nel DataFrame."""
        lows = df["Low"].values
        swing_lows = []
        for i in range(2, len(lows) - 2):
            if lows[i] == min(lows[i-2:i+3]):
                swing_lows.append(float(lows[i]))
        return sorted(set(swing_lows))[:n] if swing_lows else [float(df["Low"].min())]
