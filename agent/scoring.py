"""
SetupScorer: motore di valutazione pre-trade professionale (score 0-100).
5 criteri da 20 punti ciascuno, stile hedge fund.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import config
from data.sessions import SessionTracker
from data.technical import TechnicalSummary


@dataclass
class ScoreBreakdown:
    htf_structure: float        # 0-20: trade a favore del trend principale (H4+D1)?
    liquidity_levels: float     # 0-20: sweep liquidità o Order Block istituzionale?
    macro_alignment: float      # 0-20: fondamentali supportano la direzione?
    risk_reward: float          # 0-20: RR ≥ 1:2? (<1:2 = 0 automatici)
    session_timing: float       # 0-20: London/NY Open o zona morta?

    htf_notes: str = ""
    liquidity_notes: str = ""
    macro_notes: str = ""
    rr_notes: str = ""
    session_notes: str = ""

    @property
    def total(self) -> float:
        return (
            self.htf_structure
            + self.liquidity_levels
            + self.macro_alignment
            + self.risk_reward
            + self.session_timing
        )

    @property
    def verdict(self) -> str:
        t = self.total
        if t >= config.SCORE_THRESHOLDS["excellent"]:
            return config.SCORE_LABELS["excellent"]
        elif t >= config.SCORE_THRESHOLDS["good"]:
            return config.SCORE_LABELS["good"]
        elif t >= config.SCORE_THRESHOLDS["average"]:
            return config.SCORE_LABELS["average"]
        return config.SCORE_LABELS["poor"]

    @property
    def verdict_short(self) -> str:
        t = self.total
        if t >= 80:
            return "ISTITUZIONALE"
        elif t >= 60:
            return "ACCETTABILE"
        elif t >= 40:
            return "MEDIO"
        return "RIFIUTATO"

    def format_breakdown(self) -> str:
        lines = [
            f"{'─' * 48}",
            f"  ANALISI PRE-TRADE — Score: {self.total:.0f}/100",
            f"{'─' * 48}",
            f"  [1] Struttura HTF (D1/H4)    {self.htf_structure:>5.0f}/20",
            f"      └─ {self.htf_notes}",
            f"  [2] Livelli di Liquidità      {self.liquidity_levels:>5.0f}/20",
            f"      └─ {self.liquidity_notes}",
            f"  [3] Allineamento Macro/News   {self.macro_alignment:>5.0f}/20",
            f"      └─ {self.macro_notes}",
            f"  [4] Risk / Reward             {self.risk_reward:>5.0f}/20",
            f"      └─ {self.rr_notes}",
            f"  [5] Timing Sessione           {self.session_timing:>5.0f}/20",
            f"      └─ {self.session_notes}",
            f"{'─' * 48}",
            f"  VERDETTO: {self.verdict}",
            f"{'─' * 48}",
        ]
        return "\n".join(lines)


@dataclass
class TradeSetup:
    """Struttura dati per un setup di trading fornito dall'utente."""
    symbol: str
    direction: str          # "long" o "short"
    entry: float
    stop_loss: float
    take_profit: float
    description: str = ""
    timeframe: str = "1h"
    risk_reward: float = field(init=False)

    def __post_init__(self):
        risk = abs(self.entry - self.stop_loss)
        reward = abs(self.take_profit - self.entry)
        self.risk_reward = reward / risk if risk > 0 else 0.0


class SetupScorer:
    """
    Valuta un setup di trading con un punteggio 0-100.
    Funziona in due modalità:
    1. Con dati tecnici completi (TechnicalSummary multi-timeframe)
    2. Solo da descrizione testuale (passata all'AI per scoring soggettivo)
    """

    def __init__(self):
        self.session_tracker = SessionTracker()

    def score_setup(
        self,
        setup: TradeSetup,
        tech_h4: Optional[TechnicalSummary] = None,
        tech_h1: Optional[TechnicalSummary] = None,
        tech_m15: Optional[TechnicalSummary] = None,
        macro_sentiment: str = "neutral",
        news_alignment: str = "neutral",
    ) -> ScoreBreakdown:
        """
        Valuta un setup con score 0-100.

        Args:
            setup: dettagli del trade (entry, SL, TP, direzione)
            tech_h4: analisi tecnica H4 (trend principale)
            tech_h1: analisi tecnica H1 (conferma)
            tech_m15: analisi tecnica M15 (entry)
            macro_sentiment: "bullish_usd" / "bearish_usd" / "neutral"
            news_alignment: "supports" / "against" / "neutral"
        """
        htf_pts, htf_notes = self._score_htf_structure(setup, tech_h4, tech_h1)
        liq_pts, liq_notes = self._score_liquidity_levels(setup, tech_h4, tech_h1, tech_m15)
        mac_pts, mac_notes = self._score_macro_alignment(setup, macro_sentiment, news_alignment)
        rr_pts,  rr_notes  = self._score_risk_reward(setup)
        sess_pts, sess_notes = self._score_session_timing()

        return ScoreBreakdown(
            htf_structure=htf_pts,
            liquidity_levels=liq_pts,
            macro_alignment=mac_pts,
            risk_reward=rr_pts,
            session_timing=sess_pts,
            htf_notes=htf_notes,
            liquidity_notes=liq_notes,
            macro_notes=mac_notes,
            rr_notes=rr_notes,
            session_notes=sess_notes,
        )

    # ──────────────────────────────────────────────────────────────────────────
    # Criteri di scoring
    # ──────────────────────────────────────────────────────────────────────────

    def _score_htf_structure(
        self,
        setup: TradeSetup,
        tech_h4: Optional[TechnicalSummary],
        tech_h1: Optional[TechnicalSummary],
    ) -> tuple[float, str]:
        """Score struttura HTF: trade a favore del trend D1/H4?"""
        if tech_h4 is None and tech_h1 is None:
            return 10.0, "Dati tecnici non disponibili — score parziale assegnato"

        is_long = setup.direction.lower() == "long"
        points = 0.0
        notes_parts = []

        # H4 structure (peso maggiore)
        if tech_h4:
            h4_bias = tech_h4.overall_bias
            h4_aligned = (
                (is_long  and h4_bias in ("bullish", "strong_bullish")) or
                (not is_long and h4_bias in ("bearish", "strong_bearish"))
            )
            if h4_aligned:
                points += 12
                strength = "forte" if "strong" in h4_bias else "moderato"
                notes_parts.append(f"H4 {h4_bias} ({strength})")
            elif h4_bias == "neutral":
                points += 6
                notes_parts.append("H4 neutro (cautela)")
            else:
                notes_parts.append("❌ H4 contro il setup")

        # H1 conferma
        if tech_h1:
            h1_bias = tech_h1.overall_bias
            h1_aligned = (
                (is_long  and h1_bias in ("bullish", "strong_bullish")) or
                (not is_long and h1_bias in ("bearish", "strong_bearish"))
            )
            if h1_aligned:
                points += 8
                notes_parts.append("H1 confermato")
            elif h1_bias == "neutral":
                points += 4
                notes_parts.append("H1 neutro")
            else:
                notes_parts.append("⚠️ H1 discordante")

        points = min(20.0, points)
        return points, " | ".join(notes_parts) if notes_parts else "Analisi struttura non disponibile"

    def _score_liquidity_levels(
        self,
        setup: TradeSetup,
        tech_h4: Optional[TechnicalSummary],
        tech_h1: Optional[TechnicalSummary],
        tech_m15: Optional[TechnicalSummary],
    ) -> tuple[float, str]:
        """Score livelli di liquidità: entry vicina a S/R, Order Block o Fibonacci?"""
        if not any([tech_h4, tech_h1, tech_m15]):
            return 8.0, "Livelli non verificabili senza dati tecnici"

        points = 0.0
        notes_parts = []
        entry = setup.entry

        # Usa i livelli dal timeframe più rilevante disponibile
        for tech in [tech_h4, tech_h1, tech_m15]:
            if tech is None:
                continue
            levels = tech.levels

            # Verifica prossimità a Pivot
            pivot_proximity = self._pct_distance(entry, levels.pivot)
            if pivot_proximity < 0.1:
                points += 5
                notes_parts.append(f"Entry vicina al Pivot ({pivot_proximity:.2f}%)")
                break

            # Verifica prossimità a S/R
            all_sr = levels.support_levels + levels.resistance_levels
            min_dist = min((self._pct_distance(entry, lvl) for lvl in all_sr), default=999)
            if min_dist < 0.15:
                points += 8
                notes_parts.append(f"Entry su livello S/R chiave ({min_dist:.2f}%)")
                break
            elif min_dist < 0.3:
                points += 5
                notes_parts.append(f"Entry vicina a S/R ({min_dist:.2f}%)")
                break

        # Fibonacci check
        if tech_h4 and tech_h4.levels.fib_levels:
            fib_vals = list(tech_h4.levels.fib_levels.values())
            min_fib_dist = min((self._pct_distance(entry, f) for f in fib_vals), default=999)
            if min_fib_dist < 0.2:
                points += 7
                notes_parts.append(f"Entry su livello Fibonacci ({min_fib_dist:.2f}%)")
            elif min_fib_dist < 0.5:
                points += 3
                notes_parts.append(f"Entry vicina a Fibonacci ({min_fib_dist:.2f}%)")

        if not notes_parts:
            notes_parts.append("Entry non su livello chiave identificabile")

        points = min(20.0, points)
        return points, " | ".join(notes_parts)

    def _score_macro_alignment(
        self,
        setup: TradeSetup,
        macro_sentiment: str,
        news_alignment: str,
    ) -> tuple[float, str]:
        """Score allineamento macro: fondamentali supportano la direzione?"""
        points = 0.0
        notes_parts = []
        is_long = setup.direction.lower() == "long"

        # Macro sentiment (10 punti)
        if macro_sentiment == "neutral":
            points += 10
            notes_parts.append("Macro neutro")
        elif (is_long and macro_sentiment == "bullish_usd" and setup.symbol in ["GC=F", "BTC-USD"]):
            # USD bullish = risk-off = bearish per Gold e Crypto
            points += 0
            notes_parts.append("⚠️ USD strength sfavorisce i long su Gold/Crypto")
        elif (is_long and macro_sentiment == "bearish_usd"):
            points += 15
            notes_parts.append("✅ USD weakness supporta il setup long")
        elif (not is_long and macro_sentiment == "bullish_usd"):
            points += 15
            notes_parts.append("✅ USD strength supporta il setup short")
        else:
            points += 5
            notes_parts.append("Macro parzialmente allineato")

        # News alignment (10 punti)
        if news_alignment == "supports":
            points += 5
            notes_parts.append("News confermano")
        elif news_alignment == "against":
            points -= 5
            notes_parts.append("⚠️ News contro il setup")
        else:
            notes_parts.append("News neutre")

        points = max(0.0, min(20.0, points))
        return points, " | ".join(notes_parts)

    def _score_risk_reward(self, setup: TradeSetup) -> tuple[float, str]:
        """Score R/R: sotto 1:2 → 0 punti automatici."""
        rr = setup.risk_reward

        if rr < 1.0:
            return 0.0, f"❌ RR {rr:.2f}:1 — Insufficiente (minimo 1:2 richiesto)"
        elif rr < 2.0:
            return 0.0, f"❌ RR {rr:.2f}:1 — Sotto il minimo accettabile (1:2)"
        elif rr < 3.0:
            return 12.0, f"RR {rr:.2f}:1 — Accettabile (target: ≥1:3)"
        elif rr < 4.0:
            return 16.0, f"✅ RR {rr:.2f}:1 — Buono"
        else:
            return 20.0, f"✅✅ RR {rr:.2f}:1 — Eccellente"

    def _score_session_timing(self) -> tuple[float, str]:
        """Score timing sessione: London/NY Open = massima liquidità."""
        session = self.session_tracker.get_current_session()
        timing_score = self.session_tracker.get_session_timing_score()

        points = timing_score * 20

        if session.is_overlap:
            note = "🔥 London/NY Overlap — Liquidità massima"
        elif session.is_high_liquidity:
            note = "✅ London/NY Open — Alta liquidità"
        elif session.current_sessions:
            active = ", ".join(session.current_sessions)
            note = f"Sessione {active} — Liquidità media"
        else:
            note = "⚠️ Zona morta — Liquidità bassa, spread elevati"

        return min(20.0, points), note

    @staticmethod
    def _pct_distance(price: float, level: float) -> float:
        """Distanza percentuale tra prezzo e livello."""
        if level == 0:
            return 999.0
        return abs(price - level) / level * 100
