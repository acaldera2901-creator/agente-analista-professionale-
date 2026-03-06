"""
TelegramBot: bot Telegram per accesso mobile all'analista Alpha.
Richiede TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID nel .env.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

import config

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from agent.analyst import MarketAnalyst


class TelegramBot:
    """
    Bot Telegram con comandi per il trader mobile.

    Comandi:
    /brief       — Morning brief completo
    /analisi     — Analisi di un pair (es: /analisi EURUSD)
    /score       — Valutazione setup (es: /score EURUSD long 1.0850 1.0820 1.0920)
    /livelli     — Livelli S/R e Fibonacci (es: /livelli XAUUSD)
    /news        — News recenti con sentiment
    /calendario  — Calendario economico del giorno
    /stato       — Stato del bot e prossimo brief
    /chat        — Chat libera con Alpha (es: /chat Cosa pensi del dollaro oggi?)
    """

    def __init__(self, analyst: "MarketAnalyst"):
        self.analyst = analyst
        self._app = None
        self._enabled = bool(config.TELEGRAM_BOT_TOKEN)

        if not self._enabled:
            logger.warning("TELEGRAM_BOT_TOKEN non configurato — bot Telegram disabilitato")

    def is_enabled(self) -> bool:
        return self._enabled

    def start(self):
        """Avvia il bot in modalità polling (blocking)."""
        if not self._enabled:
            raise RuntimeError("Bot Telegram non configurato. Aggiungi TELEGRAM_BOT_TOKEN al .env")

        try:
            from telegram.ext import Application, CommandHandler, MessageHandler, filters

            app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

            # Registra handlers
            app.add_handler(CommandHandler("start",      self._cmd_start))
            app.add_handler(CommandHandler("brief",      self._cmd_brief))
            app.add_handler(CommandHandler("analisi",    self._cmd_analisi))
            app.add_handler(CommandHandler("score",      self._cmd_score))
            app.add_handler(CommandHandler("livelli",    self._cmd_livelli))
            app.add_handler(CommandHandler("news",       self._cmd_news))
            app.add_handler(CommandHandler("calendario", self._cmd_calendario))
            app.add_handler(CommandHandler("stato",      self._cmd_stato))
            app.add_handler(CommandHandler("chat",       self._cmd_chat))
            app.add_handler(CommandHandler("help",       self._cmd_help))

            # Messaggi liberi → chat con Alpha
            app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_text))

            self._app = app
            logger.info("Bot Telegram avviato in polling...")
            app.run_polling(drop_pending_updates=True)

        except ImportError:
            logger.error("python-telegram-bot non installato: pip install 'python-telegram-bot[job-queue]'")
        except Exception as e:
            logger.error(f"Errore avvio bot Telegram: {e}")

    async def send_message(self, text: str, parse_mode: str = "Markdown"):
        """Invia messaggio proattivo al trader (per brief automatico)."""
        if not self._enabled or not self._app:
            return
        try:
            from telegram.constants import ParseMode
            await self._app.bot.send_message(
                chat_id=config.TELEGRAM_CHAT_ID,
                text=text[:4096],
                parse_mode=parse_mode,
            )
        except Exception as e:
            logger.error(f"Errore invio Telegram: {e}")

    # ──────────────────────────────────────────────────────────────────────────
    # Command Handlers
    # ──────────────────────────────────────────────────────────────────────────

    async def _cmd_start(self, update, context):
        await update.message.reply_text(
            "👋 Sono *Alpha*, il tuo analista di mercato professionale.\n\n"
            "Usa /help per vedere i comandi disponibili.",
            parse_mode="Markdown",
        )

    async def _cmd_help(self, update, context):
        help_text = (
            "*ALPHA — Comandi disponibili:*\n\n"
            "📊 `/brief` — Morning brief completo\n"
            "🔍 `/analisi EURUSD` — Analisi di un pair\n"
            "🎯 `/score EURUSD long 1.0850 1.0820 1.0920` — Valuta un setup\n"
            "📐 `/livelli EURUSD` — Livelli S/R e Fibonacci\n"
            "📰 `/news` — News recenti con sentiment\n"
            "📅 `/calendario` — Calendario economico oggi\n"
            "ℹ️ `/stato` — Stato bot e prossimo brief\n"
            "💬 `/chat domanda` — Chat libera con Alpha\n\n"
            "_Puoi anche scrivere direttamente senza comandi._"
        )
        await update.message.reply_text(help_text, parse_mode="Markdown")

    async def _cmd_brief(self, update, context):
        await update.message.reply_text("⏳ Generando morning brief...")
        try:
            brief = self.analyst.morning_brief()
            # Tronca se troppo lungo
            if len(brief) > 4096:
                parts = [brief[i:i+4096] for i in range(0, len(brief), 4096)]
                for part in parts[:3]:
                    await update.message.reply_text(part)
            else:
                await update.message.reply_text(brief)
        except Exception as e:
            await update.message.reply_text(f"❌ Errore: {e}")

    async def _cmd_analisi(self, update, context):
        args = context.args
        if not args:
            await update.message.reply_text(
                "Specifica il pair: `/analisi EURUSD`", parse_mode="Markdown"
            )
            return

        pair_input = args[0].upper()
        symbol = self._resolve_symbol(pair_input)

        await update.message.reply_text(f"⏳ Analizzando {pair_input}...")
        try:
            analysis = self.analyst.get_pair_analysis(symbol)
            await update.message.reply_text(analysis[:4096])
        except Exception as e:
            await update.message.reply_text(f"❌ Errore: {e}")

    async def _cmd_score(self, update, context):
        """
        Uso: /score EURUSD long 1.0850 1.0820 1.0920
        Formato: /score [PAIR] [long/short] [entry] [stop_loss] [take_profit]
        """
        args = context.args
        if len(args) < 5:
            await update.message.reply_text(
                "Uso: `/score EURUSD long 1.0850 1.0820 1.0920`\n"
                "Formato: `[PAIR] [long/short] [entry] [SL] [TP]`",
                parse_mode="Markdown",
            )
            return

        try:
            pair_input = args[0].upper()
            direction = args[1].lower()
            entry = float(args[2])
            sl = float(args[3])
            tp = float(args[4])
            description = " ".join(args[5:]) if len(args) > 5 else ""
        except ValueError:
            await update.message.reply_text("❌ Prezzi non validi. Usa numeri decimali (es: 1.0850)")
            return

        symbol = self._resolve_symbol(pair_input)
        await update.message.reply_text(f"⏳ Valutando setup {pair_input} {direction.upper()}...")

        try:
            score, analysis = self.analyst.evaluate_trade(
                symbol=symbol,
                direction=direction,
                entry=entry,
                stop_loss=sl,
                take_profit=tp,
                description=description,
            )
            from reports.formatter import format_score_for_telegram
            score_text = format_score_for_telegram(score, pair_input, direction)
            await update.message.reply_text(score_text, parse_mode="Markdown")
            await update.message.reply_text(analysis[:4096])
        except Exception as e:
            await update.message.reply_text(f"❌ Errore: {e}")

    async def _cmd_livelli(self, update, context):
        args = context.args
        if not args:
            await update.message.reply_text(
                "Specifica il pair: `/livelli EURUSD`", parse_mode="Markdown"
            )
            return

        pair_input = args[0].upper()
        symbol = self._resolve_symbol(pair_input)

        await update.message.reply_text(f"⏳ Calcolando livelli per {pair_input}...")
        try:
            from data.fetcher import DataFetcher
            from data.technical import TechnicalAnalyzer
            fetcher = DataFetcher()
            ta = TechnicalAnalyzer()
            df = fetcher.get_ohlcv(symbol, "4h")
            if df is None or df.empty:
                await update.message.reply_text("❌ Dati non disponibili per questo pair")
                return

            summary = ta.analyze(df, symbol, "4h")
            if not summary:
                await update.message.reply_text("❌ Analisi non disponibile")
                return

            lvl = summary.levels
            price = summary.current_price
            fmt = ".5f" if price < 10000 else ".2f"
            lines = [
                f"*📐 Livelli — {pair_input}*",
                f"Prezzo: `{price:{fmt}}`",
                "",
                f"*Pivot Point:* `{lvl.pivot:{fmt}}`",
                f"R2: `{lvl.pivot_r2:{fmt}}` | R1: `{lvl.pivot_r1:{fmt}}`",
                f"S1: `{lvl.pivot_s1:{fmt}}` | S2: `{lvl.pivot_s2:{fmt}}`",
                "",
                "*Resistenze (Swing High):*",
                *[f"  🔴 `{r:{fmt}}`" for r in lvl.resistance_levels[:3]],
                "",
                "*Supporti (Swing Low):*",
                *[f"  🟢 `{s:{fmt}}`" for s in lvl.support_levels[:3]],
                "",
                "*Fibonacci (H4):*",
                *[f"  {k}: `{v:{fmt}}`" for k, v in list(lvl.fib_levels.items())[:6]],
            ]
            await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
        except Exception as e:
            await update.message.reply_text(f"❌ Errore: {e}")

    async def _cmd_news(self, update, context):
        try:
            ctx = self.analyst.fundamental.get_full_context()
            lines = ["*📰 News recenti:*\n"]
            for n in ctx.news[:8]:
                emoji = "📈" if n.sentiment == "positive" else ("📉" if n.sentiment == "negative" else "📰")
                lines.append(f"{emoji} {n.headline[:80]}")
                lines.append(f"   _{n.source} | {n.datetime_utc}_\n")
            await update.message.reply_text("\n".join(lines)[:4096], parse_mode="Markdown")
        except Exception as e:
            await update.message.reply_text(f"❌ Errore: {e}")

    async def _cmd_calendario(self, update, context):
        try:
            ctx = self.analyst.fundamental.get_full_context()
            lines = ["*📅 Calendario Economico — oggi:*\n"]
            if not ctx.economic_events_today:
                lines.append("Nessun evento in calendario")
            else:
                for ev in ctx.economic_events_today[:15]:
                    impact_emoji = "🔴" if ev.impact == "High" else ("🟡" if ev.impact == "Medium" else "⚪")
                    actual = f" → {ev.actual}" if ev.actual and ev.actual not in ("", "None") else ""
                    lines.append(
                        f"{impact_emoji} `{ev.time_utc}` *{ev.currency}* — {ev.event}"
                        f"\n   Prev: {ev.previous} | Fcast: {ev.forecast}{actual}\n"
                    )
            await update.message.reply_text("\n".join(lines)[:4096], parse_mode="Markdown")
        except Exception as e:
            await update.message.reply_text(f"❌ Errore: {e}")

    async def _cmd_stato(self, update, context):
        from data.sessions import SessionTracker
        session = SessionTracker()
        info = session.get_current_session()
        text = (
            f"✅ *Alpha — Online*\n\n"
            f"{info.session_label}\n\n"
            f"⏰ Brief automatico: {config.ANALYSIS_HOUR:02d}:{config.ANALYSIS_MINUTE:02d} {config.TIMEZONE}"
        )
        await update.message.reply_text(text, parse_mode="Markdown")

    async def _cmd_chat(self, update, context):
        message = " ".join(context.args) if context.args else ""
        if not message:
            await update.message.reply_text(
                "Scrivi la tua domanda: `/chat Cosa pensi del dollaro oggi?`",
                parse_mode="Markdown",
            )
            return
        await update.message.reply_text("⏳ Alpha sta analizzando...")
        try:
            response = self.analyst.chat(message)
            await update.message.reply_text(response[:4096])
        except Exception as e:
            await update.message.reply_text(f"❌ Errore: {e}")

    async def _handle_text(self, update, context):
        """Messaggi liberi → chat con Alpha."""
        message = update.message.text
        await update.message.reply_text("⏳ Alpha sta analizzando...")
        try:
            response = self.analyst.chat(message)
            await update.message.reply_text(response[:4096])
        except Exception as e:
            await update.message.reply_text(f"❌ Errore: {e}")

    # ──────────────────────────────────────────────────────────────────────────
    # Utility
    # ──────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _resolve_symbol(pair_input: str) -> str:
        """Converte input utente in simbolo Yahoo Finance."""
        mapping = {
            "EURUSD": "EURUSD=X", "EUR/USD": "EURUSD=X",
            "GBPUSD": "GBPUSD=X", "GBP/USD": "GBPUSD=X",
            "USDJPY": "USDJPY=X", "USD/JPY": "USDJPY=X",
            "USDCHF": "USDCHF=X", "USD/CHF": "USDCHF=X",
            "AUDUSD": "AUDUSD=X", "AUD/USD": "AUDUSD=X",
            "USDCAD": "USDCAD=X", "USD/CAD": "USDCAD=X",
            "NZDUSD": "NZDUSD=X", "NZD/USD": "NZDUSD=X",
            "XAUUSD": "GC=F",     "GOLD": "GC=F",     "ORO": "GC=F",
            "BTCUSD": "BTC-USD",  "BITCOIN": "BTC-USD", "BTC": "BTC-USD",
            "ETHUSD": "ETH-USD",  "ETH": "ETH-USD",
            "DXY":    "DX=F",
        }
        return mapping.get(pair_input.replace(" ", "").replace("/", ""), pair_input)
