import os
import re
from dataclasses import dataclass
from pathlib import Path


TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def load_dotenv_file(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def parse_admin_ids(*values: str) -> tuple[int, ...]:
    result: list[int] = []
    seen: set[int] = set()
    for raw in values:
        if not raw:
            continue
        for item in raw.split(","):
            value = item.strip()
            if not value:
                continue
            admin_id = int(value)
            if admin_id in seen:
                continue
            seen.add(admin_id)
            result.append(admin_id)
    return tuple(result)


@dataclass(slots=True)
class Config:
    bot_token: str
    admin_ids: tuple[int, ...]
    timezone: str
    database_path: Path
    reminder_times: list[str]
    exports_dir: Path
    template_path: Path

    @classmethod
    def load(cls) -> "Config":
        base_dir = Path(__file__).resolve().parent.parent
        load_dotenv_file(base_dir / ".env")

        bot_token = os.getenv("BOT_TOKEN", "").strip()
        if not bot_token:
            raise RuntimeError("В .env должен быть указан BOT_TOKEN")

        admin_ids = parse_admin_ids(
            os.getenv("ADMIN_IDS", "").strip(),
            os.getenv("ADMIN_ID", "").strip(),
        )
        timezone = os.getenv("TIMEZONE", "Europe/Berlin").strip() or "Europe/Berlin"
        database_path = base_dir / os.getenv("DATABASE_PATH", "data/lexibot.db")
        exports_dir = base_dir / os.getenv("EXPORTS_DIR", "exports")
        template_path = base_dir / "content_template.json"

        raw_times = os.getenv("REMINDER_TIMES", "09:00,14:00,20:00")
        reminder_times = [item.strip() for item in raw_times.split(",") if item.strip()]
        if not reminder_times:
            reminder_times = ["09:00", "14:00", "20:00"]
        reminder_times = reminder_times[:3]

        for reminder_time in reminder_times:
            if not TIME_RE.match(reminder_time):
                raise RuntimeError(
                    f"Некорректное время напоминания: {reminder_time}. Используйте HH:MM."
                )

        exports_dir.mkdir(parents=True, exist_ok=True)
        database_path.parent.mkdir(parents=True, exist_ok=True)

        return cls(
            bot_token=bot_token,
            admin_ids=admin_ids,
            timezone=timezone,
            database_path=database_path,
            reminder_times=reminder_times,
            exports_dir=exports_dir,
            template_path=template_path,
        )
