"""
Formatter: output professionale per CLI (rich) e Telegram (Markdown).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich import box

import config
from agent.scoring import ScoreBreakdown

console = Console()


def print_welcome():
    """Stampa il banner di benvenuto."""
    banner = """
    ╔══════════════════════════════════════════════════════╗
    ║         ALPHA — Professional Market Analyst          ║
    ║      Senior Quant & Macro | Hedge Fund Style         ║
    ╚══════════════════════════════════════════════════════╝
    """
    console.print(banner, style="bold cyan")
    now = datetime.now(timezone.utc)
    console.print(
        f"  📅 {now.strftime('%A, %d %B %Y')} | "
        f"⏰ {now.strftime('%H:%M')} UTC",
        style="dim"
    )
    console.print()


def print_brief(content: str):
    """Stampa il morning brief con formattazione rich."""
    console.print(
        Panel(
            content,
            title="[bold yellow]📊 MORNING BRIEF[/bold yellow]",
            border_style="yellow",
            expand=False,
        )
    )


def print_score(score: ScoreBreakdown, symbol: str = "", direction: str = ""):
    """Stampa il breakdown dello score in formato tabella."""
    title = f"ALPHA SCORE — {symbol} {direction.upper()}" if symbol else "ALPHA SCORE"

    table = Table(
        title=title,
        box=box.DOUBLE_EDGE,
        show_header=True,
        header_style="bold white",
        border_style="cyan",
    )
    table.add_column("Criterio",        style="bold", width=30)
    table.add_column("Score",           justify="center", width=10)
    table.add_column("Max",             justify="center", style="dim", width=6)
    table.add_column("Note",            style="italic", width=45)

    rows = [
        ("Struttura HTF (D1/H4)",     score.htf_structure,     20, score.htf_notes),
        ("Livelli di Liquidità",      score.liquidity_levels,   20, score.liquidity_notes),
        ("Allineamento Macro/News",   score.macro_alignment,    20, score.macro_notes),
        ("Risk / Reward",             score.risk_reward,        20, score.rr_notes),
        ("Timing Sessione",           score.session_timing,     20, score.session_notes),
    ]

    for criterio, pts, max_pts, note in rows:
        pct = pts / max_pts if max_pts > 0 else 0
        if pct >= 0.8:
            score_style = "bold green"
        elif pct >= 0.5:
            score_style = "bold yellow"
        else:
            score_style = "bold red"
        table.add_row(
            criterio,
            Text(f"{pts:.0f}", style=score_style),
            f"{max_pts}",
            note[:43] + "…" if len(note) > 43 else note,
        )

    # Totale
    total = score.total
    if total >= 80:
        total_style = "bold green"
    elif total >= 60:
        total_style = "bold yellow"
    elif total >= 40:
        total_style = "bold yellow"
    else:
        total_style = "bold red"

    table.add_section()
    table.add_row(
        "[bold]TOTALE[/bold]",
        Text(f"{total:.0f}", style=total_style),
        "100",
        "",
    )

    console.print(table)

    # Verdetto
    if total >= 80:
        style = "bold green"
    elif total >= 60:
        style = "bold yellow"
    elif total >= 40:
        style = "bold yellow"
    else:
        style = "bold red"

    console.print(
        Panel(score.verdict, border_style=style, expand=False)
    )


def print_analysis(text: str, title: str = "ALPHA ANALYSIS"):
    """Stampa analisi qualitativa AI."""
    console.print(
        Panel(text, title=f"[bold cyan]{title}[/bold cyan]", border_style="cyan")
    )


def print_error(msg: str):
    console.print(f"[bold red]❌ {msg}[/bold red]")


def print_info(msg: str):
    console.print(f"[dim]{msg}[/dim]")


def print_warning(msg: str):
    console.print(f"[bold yellow]⚠️  {msg}[/bold yellow]")


def print_success(msg: str):
    console.print(f"[bold green]✅ {msg}[/bold green]")


# ─── Formattazione Telegram ────────────────────────────────────────────────

def to_telegram_markdown(text: str) -> str:
    """
    Converte il testo per Telegram MarkdownV2.
    Effettua l'escape dei caratteri speciali richiesti.
    """
    # Caratteri da escapare per MarkdownV2
    special_chars = r"_*[]()~`>#+-=|{}.!"
    result = []
    in_code_block = False
    for char in text:
        if char == "`":
            in_code_block = not in_code_block
            result.append(char)
        elif in_code_block:
            result.append(char)
        elif char in special_chars:
            result.append(f"\\{char}")
        else:
            result.append(char)
    return "".join(result)


def format_brief_for_telegram(brief_text: str) -> str:
    """Formatta il morning brief per Telegram (limite 4096 caratteri)."""
    header = "📊 *MORNING BRIEF* — Alpha Analyst\n\n"
    if len(brief_text) > 3800:
        brief_text = brief_text[:3800] + "\n\n_[Analisi troncata — usa /brief per il testo completo]_"
    return header + brief_text


def format_score_for_telegram(score: ScoreBreakdown, symbol: str, direction: str) -> str:
    """Formatta score per Telegram."""
    total = score.total
    if total >= 80:
        emoji = "🟢"
    elif total >= 60:
        emoji = "🟡"
    elif total >= 40:
        emoji = "🟠"
    else:
        emoji = "🔴"

    lines = [
        f"*ALPHA SCORE — {symbol} {direction.upper()}*",
        f"{emoji} *Score: {total:.0f}/100*",
        "",
        f"• Struttura HTF:      {score.htf_structure:.0f}/20",
        f"• Livelli Liquidità:  {score.liquidity_levels:.0f}/20",
        f"• Macro/News:         {score.macro_alignment:.0f}/20",
        f"• Risk/Reward:        {score.risk_reward:.0f}/20",
        f"• Timing Sessione:    {score.session_timing:.0f}/20",
        "",
        f"*Verdetto:* {score.verdict}",
    ]
    return "\n".join(lines)
