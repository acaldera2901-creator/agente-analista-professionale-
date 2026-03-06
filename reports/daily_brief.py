"""
DailyBriefScheduler: gestisce il briefing automatico giornaliero (7:30 AM).
Usa APScheduler per il trigger orario configurabile.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Callable, Optional

import pytz
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

import config

logger = logging.getLogger(__name__)


class DailyBriefScheduler:
    """
    Gestisce lo scheduling del morning brief.
    Il brief viene generato ogni giorno all'orario configurato (default 7:30 AM).
    """

    def __init__(self, brief_callback: Callable[[], str], output_callback: Callable[[str], None]):
        """
        Args:
            brief_callback: funzione che genera il brief (returns str)
            output_callback: funzione che mostra/invia il brief (receives str)
        """
        self.brief_callback = brief_callback
        self.output_callback = output_callback
        self.scheduler = BackgroundScheduler(timezone=config.TIMEZONE)
        self._is_running = False

    def start(self):
        """Avvia lo scheduler."""
        tz = pytz.timezone(config.TIMEZONE)
        trigger = CronTrigger(
            hour=config.ANALYSIS_HOUR,
            minute=config.ANALYSIS_MINUTE,
            timezone=tz,
        )
        self.scheduler.add_job(
            self._run_brief,
            trigger=trigger,
            id="morning_brief",
            name=f"Morning Brief ({config.ANALYSIS_HOUR:02d}:{config.ANALYSIS_MINUTE:02d} {config.TIMEZONE})",
            replace_existing=True,
            misfire_grace_time=300,  # 5 minuti di tolleranza
        )
        self.scheduler.start()
        self._is_running = True

        next_run = self.scheduler.get_job("morning_brief").next_run_time
        if next_run:
            local_time = next_run.astimezone(tz)
            logger.info(f"Briefing schedulato: {local_time.strftime('%d/%m/%Y %H:%M %Z')}")
            return local_time
        return None

    def stop(self):
        """Ferma lo scheduler."""
        if self._is_running:
            self.scheduler.shutdown(wait=False)
            self._is_running = False

    def get_next_run(self) -> Optional[datetime]:
        """Restituisce la prossima esecuzione programmata."""
        if not self._is_running:
            return None
        job = self.scheduler.get_job("morning_brief")
        return job.next_run_time if job else None

    def trigger_now(self):
        """Esegue il brief immediatamente (per test o richiesta manuale)."""
        self._run_brief()

    def _run_brief(self):
        """Esegue il brief e passa l'output al callback."""
        try:
            logger.info("Avvio morning brief automatico...")
            brief_text = self.brief_callback()
            self.output_callback(brief_text)
        except Exception as e:
            logger.error(f"Errore durante il morning brief: {e}")
            self.output_callback(f"❌ Errore nel morning brief: {e}")


def format_next_run_message(next_run: Optional[datetime]) -> str:
    """Formatta un messaggio human-readable per il prossimo brief."""
    if next_run is None:
        return "⏰ Scheduler non attivo"

    tz = pytz.timezone(config.TIMEZONE)
    local_time = next_run.astimezone(tz)
    now = datetime.now(tz)
    delta = next_run.astimezone(timezone.utc) - datetime.now(timezone.utc)
    total_minutes = int(delta.total_seconds() / 60)
    hours, minutes = divmod(total_minutes, 60)

    if hours > 0:
        time_str = f"tra {hours}h {minutes}min"
    else:
        time_str = f"tra {minutes}min"

    return (
        f"⏰ Prossimo brief: {local_time.strftime('%H:%M')} "
        f"({local_time.strftime('%d/%m')}) — {time_str}"
    )
