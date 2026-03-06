"""
SessionTracker: rileva la sessione di mercato attiva e fornisce contesto temporale.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

import pytz

import config


@dataclass
class SessionInfo:
    current_sessions: list[str]        # sessioni attive ora
    is_overlap: bool                    # London/NY overlap (alta liquidità)
    next_session: str                   # prossima sessione
    minutes_to_next: int                # minuti alla prossima sessione
    is_high_liquidity: bool             # orario ad alta liquidità
    session_label: str                  # etichetta human-readable
    utc_hour: int
    utc_minute: int


class SessionTracker:
    """Monitora le sessioni di mercato Forex/Crypto."""

    SESSIONS = {
        "asian":   {"start": 0,  "end": 9,  "label": "Asiatica",  "emoji": "🌏"},
        "london":  {"start": 7,  "end": 16, "label": "Londra",    "emoji": "🇬🇧"},
        "newyork": {"start": 13, "end": 22, "label": "New York",  "emoji": "🇺🇸"},
    }

    # London Open e NY Open: orari di massima liquidità
    HIGH_LIQUIDITY_WINDOWS = [
        (7, 9),    # London Open
        (13, 15),  # NY Open
        (7, 8),    # Pre-London
    ]

    def get_current_session(self, dt: Optional[datetime] = None) -> SessionInfo:
        """Analizza la sessione attuale basandosi sull'ora UTC."""
        if dt is None:
            dt = datetime.now(timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)

        utc_hour = dt.hour
        utc_minute = dt.minute

        active = [
            name for name, s in self.SESSIONS.items()
            if s["start"] <= utc_hour < s["end"]
        ]

        is_overlap = "london" in active and "newyork" in active
        is_high_liq = any(
            start <= utc_hour < end
            for start, end in self.HIGH_LIQUIDITY_WINDOWS
        )

        # Prossima sessione
        next_sess, mins_to_next = self._next_session(utc_hour, utc_minute)

        # Label descrittiva
        if is_overlap:
            label = "🔥 Overlap London/New York — Massima liquidità"
        elif active:
            labels = [f"{self.SESSIONS[s]['emoji']} {self.SESSIONS[s]['label']}" for s in active]
            label = " | ".join(labels)
        else:
            label = "🌙 Mercati calmi (pre-Asiatica)"

        return SessionInfo(
            current_sessions=active,
            is_overlap=is_overlap,
            next_session=next_sess,
            minutes_to_next=mins_to_next,
            is_high_liquidity=is_high_liq or is_overlap,
            session_label=label,
            utc_hour=utc_hour,
            utc_minute=utc_minute,
        )

    def get_session_timing_score(self) -> float:
        """
        Score 0.0–1.0 per il timing della sessione.
        1.0 = London/NY Open (massima liquidità)
        0.5 = Durante sessione attiva
        0.0 = Zona morta
        """
        info = self.get_current_session()
        if info.is_overlap:
            return 1.0
        if info.is_high_liquidity:
            return 0.9
        if info.current_sessions:
            return 0.5
        return 0.1

    def format_for_brief(self) -> str:
        """Formatta info sessione per il morning brief."""
        info = self.get_current_session()
        lines = [
            f"⏰ Ora UTC: {info.utc_hour:02d}:{info.utc_minute:02d}",
            f"📍 Sessione: {info.session_label}",
        ]
        if info.next_session:
            h, m = divmod(info.minutes_to_next, 60)
            time_str = f"{h}h {m}min" if h > 0 else f"{m}min"
            next_label = self.SESSIONS.get(info.next_session, {}).get("label", info.next_session)
            lines.append(f"⏭️  Prossima: Sessione {next_label} tra {time_str}")
        return "\n".join(lines)

    def _next_session(self, utc_hour: int, utc_minute: int) -> tuple[str, int]:
        """Calcola la prossima sessione e i minuti mancanti."""
        order = ["asian", "london", "newyork"]
        current_mins = utc_hour * 60 + utc_minute

        for name in order:
            s = self.SESSIONS[name]
            start_mins = s["start"] * 60
            if start_mins > current_mins:
                return name, start_mins - current_mins

        # Next day asian
        return "asian", (24 * 60 - current_mins)
