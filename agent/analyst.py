"""
MarketAnalyst "Alpha": core AI agent che integra Claude API con tutti i dati di mercato.
"""

from __future__ import annotations

from typing import Optional

import anthropic

import config
from agent.prompts import (
    ALPHA_SYSTEM_PROMPT,
    ANTI_FOMO_TRIGGERS,
    DAILY_BRIEF_PROMPT,
    INTERACTIVE_PROMPT,
    TRADE_EVALUATION_PROMPT,
)
from agent.scoring import ScoreBreakdown, SetupScorer, TradeSetup
from data.fetcher import DataFetcher
from data.fundamental import FundamentalAnalyzer, FundamentalContext
from data.sessions import SessionTracker
from data.technical import TechnicalAnalyzer, TechnicalSummary


class MarketAnalyst:
    """
    Agente analista di mercato professionale "Alpha".
    Integra Claude API con analisi tecnica, fondamentale e scoring pre-trade.
    """

    def __init__(self):
        if not config.ANTHROPIC_API_KEY:
            raise ValueError(
                "ANTHROPIC_API_KEY non configurata. Aggiungi la chiave nel file .env"
            )
        self.client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        self.fetcher = DataFetcher()
        self.ta = TechnicalAnalyzer()
        self.fundamental = FundamentalAnalyzer()
        self.session = SessionTracker()
        self.scorer = SetupScorer()
        self.conversation_history: list[dict] = []

    # ──────────────────────────────────────────────────────────────────────────
    # Public API
    # ──────────────────────────────────────────────────────────────────────────

    def morning_brief(self) -> str:
        """
        Genera il morning brief completo (7:30 AM).
        Scarica dati di tutti gli asset e produce analisi strutturata.
        """
        print("⏳ Raccogliendo dati di mercato...")
        market_data_text = self._build_market_data_context()
        fundamental_ctx = self.fundamental.get_full_context()
        session_info = self.session.format_for_brief()

        prompt = DAILY_BRIEF_PROMPT.format(
            market_data=market_data_text,
            fundamental_context=fundamental_ctx.summary_text,
            session_info=session_info,
        )

        response = self._call_claude(prompt, reset_history=True)
        self.conversation_history.append({"role": "assistant", "content": response})
        return response

    def evaluate_trade(
        self,
        symbol: str,
        direction: str,
        entry: float,
        stop_loss: float,
        take_profit: float,
        description: str = "",
    ) -> tuple[ScoreBreakdown, str]:
        """
        Valuta un setup di trading: calcola lo score (0-100) e produce analisi AI.

        Returns:
            (ScoreBreakdown, analisi_testuale)
        """
        setup = TradeSetup(
            symbol=symbol,
            direction=direction,
            entry=entry,
            stop_loss=stop_loss,
            take_profit=take_profit,
            description=description,
        )

        # Dati tecnici multi-timeframe
        print(f"⏳ Analizzando {config.display_name(symbol)}...")
        mtf = self.fetcher.get_multi_timeframe(symbol)
        tech_h4  = self.ta.analyze(mtf.get("4h"),  symbol, "4h")  if mtf.get("4h")  is not None else None
        tech_h1  = self.ta.analyze(mtf.get("1h"),  symbol, "1h")  if mtf.get("1h")  is not None else None
        tech_m15 = self.ta.analyze(mtf.get("15m"), symbol, "15m") if mtf.get("15m") is not None else None

        # Contesto fondamentale
        fund_ctx = self.fundamental.get_full_context()

        # Scoring automatico
        score = self.scorer.score_setup(
            setup=setup,
            tech_h4=tech_h4,
            tech_h1=tech_h1,
            tech_m15=tech_m15,
            macro_sentiment=fund_ctx.overall_sentiment,
            news_alignment="neutral",
        )

        # Analisi AI qualitativa
        tech_context = self._format_tech_summary(tech_h4, tech_h1, tech_m15)
        prompt = TRADE_EVALUATION_PROMPT.format(
            symbol=config.display_name(symbol),
            direction=direction.upper(),
            entry=entry,
            stop_loss=stop_loss,
            take_profit=take_profit,
            risk_reward=f"{setup.risk_reward:.2f}:1",
            description=description or "Non specificata",
            technical_context=tech_context,
            score_breakdown=score.format_breakdown(),
            fundamental_context=fund_ctx.summary_text,
        )

        analysis = self._call_claude(prompt)
        self.conversation_history.append({
            "role": "assistant",
            "content": f"[Trade Evaluation {symbol}]\n{score.format_breakdown()}\n\n{analysis}",
        })
        return score, analysis

    def chat(self, user_message: str) -> str:
        """
        Chat interattiva con l'analista. Risponde a domande libere del trader.
        Rileva automaticamente messaggi FOMO e attiva il filtro appropriato.
        """
        # Anti-FOMO detection
        if self._detect_fomo(user_message):
            return self._anti_fomo_response(user_message)

        # Contesto di mercato leggero per la chat
        market_context = self._build_light_market_context()

        prompt = INTERACTIVE_PROMPT.format(
            user_message=user_message,
            market_context=market_context,
        )

        # Aggiunge alla conversazione per mantenere il contesto
        self.conversation_history.append({"role": "user", "content": user_message})
        response = self._call_claude_with_history(prompt)
        self.conversation_history.append({"role": "assistant", "content": response})
        return response

    def get_pair_analysis(self, symbol: str) -> str:
        """Analisi rapida di un singolo pair."""
        print(f"⏳ Analizzando {config.display_name(symbol)}...")
        mtf = self.fetcher.get_multi_timeframe(symbol)
        summaries = {}
        for tf, df in mtf.items():
            if df is not None and not df.empty:
                summaries[tf] = self.ta.analyze(df, symbol, tf)

        news = self.fundamental.get_news_for_pair(symbol)
        session = self.session.format_for_brief()
        price = self.fetcher.get_current_price(symbol)

        tech_text = self._format_tech_summary(
            summaries.get("4h"),
            summaries.get("1h"),
            summaries.get("15m"),
        )

        news_text = "\n".join(f"  • {n.headline[:70]}" for n in news[:3]) if news else "  Nessuna news rilevante"

        prompt = f"""
Fornisci un'analisi professionale completa di {config.display_name(symbol)}.

Prezzo corrente: {price if price else 'Non disponibile — chiedi all\'utente'}

Dati tecnici:
{tech_text}

News recenti:
{news_text}

Sessione:
{session}

Produci:
1. Bias principale (D1/H4): LONG / SHORT / NEUTRO con motivazione
2. Livelli chiave da monitorare (S1, R1, Fibonacci chiave)
3. Scenario preferenziale e scenario alternativo
4. Punto di invalidazione della tesi
5. Setup potenziale (se esiste)
"""
        response = self._call_claude(prompt)
        self.conversation_history.append({"role": "assistant", "content": response})
        return response

    def reset_conversation(self):
        """Resetta la memoria della conversazione."""
        self.conversation_history = []

    # ──────────────────────────────────────────────────────────────────────────
    # Internals — Claude API
    # ──────────────────────────────────────────────────────────────────────────

    def _call_claude(self, user_prompt: str, reset_history: bool = False) -> str:
        """Chiama Claude API con il system prompt di Alpha."""
        if reset_history:
            self.conversation_history = []

        messages = [{"role": "user", "content": user_prompt}]

        try:
            response = self.client.messages.create(
                model=config.CLAUDE_MODEL,
                max_tokens=4096,
                system=ALPHA_SYSTEM_PROMPT,
                messages=messages,
            )
            return response.content[0].text
        except anthropic.AuthenticationError:
            return "❌ Errore: ANTHROPIC_API_KEY non valida. Verifica il file .env"
        except anthropic.RateLimitError:
            return "⚠️ Rate limit raggiunto. Riprova tra qualche secondo."
        except Exception as e:
            return f"❌ Errore API: {e}"

    def _call_claude_with_history(self, prompt: str) -> str:
        """Chiama Claude mantenendo la storia della conversazione (max 20 messaggi)."""
        history = self.conversation_history[-20:] if len(self.conversation_history) > 20 else self.conversation_history
        messages = list(history) + [{"role": "user", "content": prompt}]

        try:
            response = self.client.messages.create(
                model=config.CLAUDE_MODEL,
                max_tokens=2048,
                system=ALPHA_SYSTEM_PROMPT,
                messages=messages,
            )
            return response.content[0].text
        except Exception as e:
            return f"❌ Errore API: {e}"

    # ──────────────────────────────────────────────────────────────────────────
    # Internals — Context builders
    # ──────────────────────────────────────────────────────────────────────────

    def _build_market_data_context(self) -> str:
        """Costruisce il contesto dati di mercato per il morning brief."""
        lines = []

        for pair in config.ALL_PAIRS:
            name = config.display_name(pair)
            lines.append(f"\n{'═' * 40}")
            lines.append(f"  {name}")
            lines.append(f"{'═' * 40}")

            mtf = self.fetcher.get_multi_timeframe(pair)
            for tf in ["1d", "4h", "1h"]:
                df = mtf.get(tf)
                if df is not None and not df.empty:
                    summary = self.ta.analyze(df, pair, tf)
                    if summary:
                        lines.append(self._format_single_summary(summary))

            price = self.fetcher.get_current_price(pair)
            if price:
                lines.append(f"  💹 Prezzo corrente: {price:.5f}" if price < 10000 else f"  💹 Prezzo corrente: {price:.2f}")

        return "\n".join(lines)

    def _build_light_market_context(self) -> str:
        """Contesto leggero (solo ultime quote) per la chat interattiva."""
        session = self.session.format_for_brief()
        prices = []
        for pair in config.ALL_PAIRS[:6]:
            p = self.fetcher.get_current_price(pair)
            if p:
                name = config.display_name(pair)
                prices.append(f"  {name}: {p:.5f}" if p < 10000 else f"  {name}: {p:.2f}")

        return f"{session}\n\nPrezzi correnti:\n" + "\n".join(prices)

    def _format_single_summary(self, s: TechnicalSummary) -> str:
        bias_emoji = {"strong_bullish": "🟢🟢", "bullish": "🟢", "neutral": "⚪",
                      "bearish": "🔴", "strong_bearish": "🔴🔴"}.get(s.overall_bias, "⚪")
        return (
            f"  [{s.timeframe}] {bias_emoji} Bias: {s.overall_bias} | "
            f"RSI: {s.momentum.rsi:.1f} | "
            f"EMA200: {'↑' if s.trend.above_200_ema else '↓'} | "
            f"ATR: {s.volatility.atr:.5f}"
        )

    def _format_tech_summary(
        self,
        h4: Optional[TechnicalSummary],
        h1: Optional[TechnicalSummary],
        m15: Optional[TechnicalSummary],
    ) -> str:
        lines = []
        for label, s in [("H4 (Trend principale)", h4), ("H1 (Conferma)", h1), ("M15 (Entry)", m15)]:
            if s:
                lines.append(f"\n{label}:")
                lines.append(f"  Bias: {s.overall_bias} | Score: {s.bias_score:.2f}")
                lines.append(f"  Prezzo: {s.current_price:.5f}" if s.current_price < 10000 else f"  Prezzo: {s.current_price:.2f}")
                lines.append(f"  RSI: {s.momentum.rsi:.1f} ({s.momentum.rsi_signal})")
                lines.append(f"  MACD: {s.momentum.macd_histogram:.6f} ({s.momentum.macd_cross})")
                lines.append(f"  EMA 9/21/50/200: {s.trend.ema_9:.5f} / {s.trend.ema_21:.5f} / {s.trend.ema_50:.5f} / {s.trend.ema_200:.5f}")
                levels = s.levels
                lines.append(f"  Resistenze: {[f'{r:.5f}' for r in levels.resistance_levels[:2]]}")
                lines.append(f"  Supporti:   {[f'{r:.5f}' for r in levels.support_levels[:2]]}")
                lines.append(f"  Pivot: {levels.pivot:.5f} | R1: {levels.pivot_r1:.5f} | S1: {levels.pivot_s1:.5f}")
            else:
                lines.append(f"\n{label}: dati non disponibili")
        return "\n".join(lines)

    # ──────────────────────────────────────────────────────────────────────────
    # Anti-FOMO
    # ──────────────────────────────────────────────────────────────────────────

    def _detect_fomo(self, message: str) -> bool:
        """Rileva segnali di FOMO o emotività nel messaggio del trader."""
        msg_lower = message.lower()
        return any(trigger in msg_lower for trigger in ANTI_FOMO_TRIGGERS)

    def _anti_fomo_response(self, user_message: str) -> str:
        prompt = f"""
Il trader ha scritto questo messaggio che mostra possibili segnali emotivi o FOMO:

"{user_message}"

Attiva il PROTOCOLLO ANTI-FOMO. Prima di rispondere alla richiesta diretta:

1. Identifica brevemente il segnale emotivo rilevato
2. Poni le 3 domande del protocollo interrogatorio
3. Spiega che risponderai SOLO dopo che il trader avrà risposto alle 3 domande

Sii diretto e professionale. Non paternalistico, ma autorevole.
"""
        return self._call_claude(prompt)
