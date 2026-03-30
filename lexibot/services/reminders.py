from __future__ import annotations

import json
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from lexibot.config import Config
from lexibot.database import Database
from lexibot.keyboards import word_actions_keyboard
from lexibot.services.learning import format_word_card


logger = logging.getLogger(__name__)


class ReminderService:
    def __init__(self, bot: Bot, db: Database, config: Config) -> None:
        self.bot = bot
        self.db = db
        self.config = config
        self.scheduler = AsyncIOScheduler(timezone=ZoneInfo(config.timezone))

    def start(self) -> None:
        self.scheduler.add_job(
            self._run_tick,
            CronTrigger(second=0),
            id="reminder_tick",
            replace_existing=True,
        )
        self.scheduler.start()
        logger.info("Reminder scheduler started in timezone %s", self.config.timezone)

    def shutdown(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)

    async def _run_tick(self) -> None:
        now = datetime.now(ZoneInfo(self.config.timezone))
        current_label = now.strftime("%H:%M")
        reminder_key = f"{now.date().isoformat()}:{current_label}"

        users = await self.db.get_users_for_reminders()
        logger.info("Reminder tick %s: %s users checked", current_label, len(users))

        for user in users:
            user_id = int(user["user_id"])
            if str(user["last_reminder_key"] or "") == reminder_key:
                continue

            try:
                slots = json.loads(user["reminder_times"] or "[]")
            except json.JSONDecodeError:
                slots = []

            if current_label not in slots:
                continue

            try:
                word = await self.db.select_next_word(user_id)
                if not word:
                    await self.db.mark_reminder_sent(user_id, reminder_key)
                    continue

                await self.bot.send_message(
                    chat_id=user_id,
                    text=format_word_card(word, reminder=True),
                    reply_markup=word_actions_keyboard(int(word["id"])),
                )
                await self.db.mark_reminder_sent(user_id, reminder_key)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Failed to send reminder to %s: %s", user_id, exc)
