#!/usr/bin/env python3
"""
ALPHA — Professional Market Analyst
Entry point principale: CLI interattiva + scheduler 7:30 AM + Telegram bot.

Uso:
  python main.py               # CLI interattiva (modalità predefinita)
  python main.py --brief       # Genera brief subito ed esce
  python main.py --daemon      # Modalità daemon (scheduler attivo, niente CLI)
  python main.py --telegram    # Avvia il bot Telegram
  python main.py --score EURUSD long 1.0850 1.0820 1.0920  # Score da CLI
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
from typing import Optional

from rich.console import Console
from rich.prompt import Prompt
from rich.rule import Rule

import config
from reports.formatter import (
    console,
    print_analysis,
    print_brief,
    print_error,
    print_info,
    print_score,
    print_success,
    print_warning,
    print_welcome,
)

logging.basicConfig(
    level=logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


# ─── Helpers ──────────────────────────────────────────────────────────────────

SYMBOL_MAP = {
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
}

def resolve_symbol(s: str) -> str:
    return SYMBOL_MAP.get(s.upper().replace(" ", "").replace("/", ""), s)


# ─── Main Application ─────────────────────────────────────────────────────────

class AlphaApp:
    """Applicazione principale dell'agente Alpha."""

    def __init__(self):
        self.analyst = None
        self.scheduler = None
        self.telegram_bot = None

    def initialize(self) -> bool:
        """Inizializza l'analista e controlla la configurazione."""
        # Verifica configurazione
        warnings = config.validate_config()
        for w in warnings:
            print_warning(w)

        if not config.ANTHROPIC_API_KEY or config.ANTHROPIC_API_KEY.startswith("sk-ant-your"):
            print_error(
                "ANTHROPIC_API_KEY mancante!\n"
                "  1. Copia .env.example → .env\n"
                "  2. Inserisci la tua API key Anthropic\n"
                "  3. Riavvia il programma"
            )
            return False

        try:
            from agent.analyst import MarketAnalyst
            self.analyst = MarketAnalyst()
            return True
        except Exception as e:
            print_error(f"Errore inizializzazione: {e}")
            return False

    def start_scheduler(self):
        """Avvia lo scheduler per il brief automatico."""
        if self.analyst is None:
            return

        from reports.daily_brief import DailyBriefScheduler, format_next_run_message

        def output_brief(text: str):
            print_brief(text)
            # Invia anche via Telegram se configurato
            if self.telegram_bot and self.telegram_bot.is_enabled():
                import asyncio
                try:
                    asyncio.run(self.telegram_bot.send_message(text[:4096]))
                except Exception:
                    pass

        self.scheduler = DailyBriefScheduler(
            brief_callback=self.analyst.morning_brief,
            output_callback=output_brief,
        )
        next_run = self.scheduler.start()

        from reports.daily_brief import format_next_run_message
        print_info(format_next_run_message(next_run))

    def run_brief_now(self):
        """Esegue il brief immediatamente."""
        if self.analyst is None:
            return
        print_info("Generando morning brief...")
        brief = self.analyst.morning_brief()
        print_brief(brief)

    def run_interactive_cli(self):
        """Avvia la CLI interattiva."""
        if self.analyst is None:
            return

        print_welcome()
        self._show_menu()

        while True:
            try:
                console.print(Rule(style="dim"))
                choice = Prompt.ask(
                    "\n[bold cyan]Alpha[/bold cyan]",
                    choices=["1", "2", "3", "4", "5", "r", "q"],
                    default="4",
                )
            except (KeyboardInterrupt, EOFError):
                break

            if choice == "q":
                console.print("\n[dim]Alpha offline. Buon trading.[/dim]\n")
                break
            elif choice == "1":
                self._cmd_brief()
            elif choice == "2":
                self._cmd_analyze_pair()
            elif choice == "3":
                self._cmd_score_trade()
            elif choice == "4":
                self._cmd_chat()
            elif choice == "5":
                self._cmd_news_calendar()
            elif choice == "r":
                self.analyst.reset_conversation()
                print_success("Memoria conversazione resettata.")

    # ──────────────────────────────────────────────────────────────────────────
    # CLI Commands
    # ──────────────────────────────────────────────────────────────────────────

    def _show_menu(self):
        console.print(
            "\n[bold]Cosa vuoi fare?[/bold]\n"
            "  [cyan]1[/cyan] — 📊 Morning Brief completo\n"
            "  [cyan]2[/cyan] — 🔍 Analisi singolo pair\n"
            "  [cyan]3[/cyan] — 🎯 Valutazione setup pre-trade\n"
            "  [cyan]4[/cyan] — 💬 Chat libera con Alpha [default]\n"
            "  [cyan]5[/cyan] — 📅 News & Calendario economico\n"
            "  [cyan]r[/cyan] — 🔄 Reset memoria conversazione\n"
            "  [cyan]q[/cyan] — ❌ Esci\n"
        )

    def _cmd_brief(self):
        print_info("Raccogliendo dati di mercato...")
        try:
            brief = self.analyst.morning_brief()
            print_brief(brief)
        except Exception as e:
            print_error(f"Errore brief: {e}")

    def _cmd_analyze_pair(self):
        pair_input = Prompt.ask(
            "Pair da analizzare",
            default="EURUSD",
        ).strip().upper()
        symbol = resolve_symbol(pair_input)
        try:
            analysis = self.analyst.get_pair_analysis(symbol)
            print_analysis(analysis, title=f"ALPHA — {config.display_name(symbol)}")
        except Exception as e:
            print_error(f"Errore analisi: {e}")

    def _cmd_score_trade(self):
        console.print("\n[bold]Inserisci i dettagli del setup:[/bold]")
        pair_input = Prompt.ask("Pair", default="EURUSD").strip().upper()
        symbol = resolve_symbol(pair_input)
        direction = Prompt.ask("Direzione", choices=["long", "short"], default="long")

        try:
            entry = float(Prompt.ask("Entry price"))
            sl    = float(Prompt.ask("Stop Loss"))
            tp    = float(Prompt.ask("Take Profit"))
        except ValueError:
            print_error("Prezzi non validi. Usa numeri decimali.")
            return

        description = Prompt.ask("Descrizione setup (opzionale)", default="")

        try:
            score, analysis = self.analyst.evaluate_trade(
                symbol=symbol,
                direction=direction,
                entry=entry,
                stop_loss=sl,
                take_profit=tp,
                description=description,
            )
            print_score(score, config.display_name(symbol), direction)
            print_analysis(analysis, title=f"ALPHA ANALYSIS — {config.display_name(symbol)}")
        except Exception as e:
            print_error(f"Errore valutazione: {e}")

    def _cmd_chat(self):
        console.print(
            "[dim]Chat con Alpha — Scrivi la tua domanda (invio vuoto per tornare al menu)[/dim]"
        )
        while True:
            try:
                msg = Prompt.ask("[bold cyan]Tu[/bold cyan]").strip()
            except (KeyboardInterrupt, EOFError):
                break

            if not msg:
                break

            print_info("Alpha sta analizzando...")
            try:
                response = self.analyst.chat(msg)
                print_analysis(response, title="ALPHA")
            except Exception as e:
                print_error(f"Errore: {e}")

    def _cmd_news_calendar(self):
        print_info("Recuperando dati fondamentali...")
        try:
            from data.fundamental import FundamentalAnalyzer
            fa = FundamentalAnalyzer()
            ctx = fa.get_full_context()
            print_analysis(ctx.summary_text, title="FUNDAMENTAL CONTEXT")
        except Exception as e:
            print_error(f"Errore: {e}")

    def stop(self):
        if self.scheduler:
            self.scheduler.stop()


# ─── Entrypoint ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Alpha — Professional Market Analyst")
    parser.add_argument("--brief",   action="store_true", help="Genera brief subito ed esce")
    parser.add_argument("--daemon",  action="store_true", help="Modalità daemon (solo scheduler)")
    parser.add_argument("--telegram", action="store_true", help="Avvia il bot Telegram")
    parser.add_argument("--score", nargs=5,
                        metavar=("PAIR", "DIRECTION", "ENTRY", "SL", "TP"),
                        help="Score da CLI: --score EURUSD long 1.0850 1.0820 1.0920")
    args = parser.parse_args()

    app = AlphaApp()

    if not app.initialize():
        sys.exit(1)

    # Modalità --brief: genera brief e termina
    if args.brief:
        app.run_brief_now()
        return

    # Modalità --score: valuta setup da CLI
    if args.score:
        pair, direction, entry, sl, tp = args.score
        try:
            score, analysis = app.analyst.evaluate_trade(
                symbol=resolve_symbol(pair),
                direction=direction,
                entry=float(entry),
                stop_loss=float(sl),
                take_profit=float(tp),
            )
            print_score(score, config.display_name(resolve_symbol(pair)), direction)
            print_analysis(analysis)
        except Exception as e:
            print_error(str(e))
        return

    # Avvia lo scheduler in background (sempre, tranne se non inizializzato)
    app.start_scheduler()

    # Modalità --telegram: avvia solo il bot Telegram (blocking)
    if args.telegram:
        if not config.TELEGRAM_BOT_TOKEN:
            print_error("TELEGRAM_BOT_TOKEN non configurato nel .env")
            sys.exit(1)
        from notifications.telegram_bot import TelegramBot
        app.telegram_bot = TelegramBot(app.analyst)
        print_success("Bot Telegram avviato. Premi Ctrl+C per fermare.")
        try:
            app.telegram_bot.start()
        except KeyboardInterrupt:
            pass
        finally:
            app.stop()
        return

    # Modalità --daemon: scheduler in background, niente CLI
    if args.daemon:
        print_success(f"Modalità daemon attiva. Brief automatico alle {config.ANALYSIS_HOUR:02d}:{config.ANALYSIS_MINUTE:02d} {config.TIMEZONE}")
        print_info("Premi Ctrl+C per fermare.")
        try:
            import time
            while True:
                time.sleep(60)
        except KeyboardInterrupt:
            pass
        finally:
            app.stop()
        return

    # Modalità predefinita: CLI interattiva
    try:
        app.run_interactive_cli()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop()
        console.print("\n[dim]Alpha offline.[/dim]\n")


if __name__ == "__main__":
    main()
