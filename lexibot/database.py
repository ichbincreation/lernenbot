from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiosqlite


GRAMMAR_LEVELS = ("A1", "A2", "B1", "B2", "OTHER")
LEVEL_ORDER = {level: index for index, level in enumerate(GRAMMAR_LEVELS, start=1)}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def isoformat(dt: datetime) -> str:
    return dt.isoformat()


def local_today() -> str:
    return datetime.now().date().isoformat()


def normalize_text(value: str) -> str:
    return " ".join(value.strip().lower().split())


def stringify(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "\n".join(str(item).strip() for item in value if str(item).strip())
    return str(value).strip()


def parse_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    text = str(value).strip()
    if not text:
        return []

    if text.startswith("["):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]

    if "\n" in text:
        return [part.strip() for part in text.splitlines() if part.strip()]

    if "," in text:
        return [part.strip() for part in text.split(",") if part.strip()]

    return [text]


def parse_int_list(value: Any) -> list[int]:
    items: list[int] = []
    for item in parse_list(value):
        try:
            items.append(int(item))
        except ValueError:
            continue
    return items


def unique_preserve_order(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        key = normalize_text(item)
        if not key or key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def unique_ints(items: list[int]) -> list[int]:
    seen: set[int] = set()
    result: list[int] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def normalize_article(value: Any, word: str = "") -> str:
    article = normalize_text(stringify(value))
    if article in {"der", "die", "das"}:
        return article
    if article in {"plural", "pl", "die plural", "die(pl)"}:
        return "plural"

    normalized_word = normalize_text(word)
    for item in ("der", "die", "das"):
        if normalized_word.startswith(f"{item} "):
            return item
    return ""


def split_word_and_article(raw_word: str, provided_article: Any = "") -> tuple[str, str]:
    clean_word = " ".join(raw_word.strip().split())
    article = normalize_article(provided_article, clean_word)

    lowered = clean_word.lower()
    for candidate in ("der ", "die ", "das "):
        if lowered.startswith(candidate):
            if not article:
                article = candidate.strip()
            clean_word = clean_word[len(candidate) :].strip()
            break

    return clean_word, article


def normalize_word_key(word: str) -> str:
    clean_word, _article = split_word_and_article(word, "")
    return normalize_text(clean_word)


def make_duplicate_key(word: str, translation: str) -> str:
    return f"{normalize_word_key(word)}|{normalize_text(translation)}"


def normalize_grammar_level(value: Any) -> str:
    level = normalize_text(stringify(value)).replace(".", "")
    mapping = {
        "a1": "A1",
        "a2": "A2",
        "b1": "B1",
        "b2": "B2",
    }
    return mapping.get(level, "OTHER")


def padded_slots(slots: list[str]) -> list[str]:
    normalized = [slot.strip() for slot in slots if slot.strip()]
    normalized = unique_preserve_order(normalized)[:3]
    while len(normalized) < 3:
        normalized.append("")
    return normalized


class Database:
    def __init__(self, path: Path, default_reminder_times: list[str] | None = None) -> None:
        self.path = path
        self.conn: aiosqlite.Connection | None = None
        self.default_reminder_times = padded_slots(default_reminder_times or ["09:00", "14:00", "20:00"])

    async def connect(self) -> None:
        self.conn = await aiosqlite.connect(self.path)
        self.conn.row_factory = aiosqlite.Row
        await self.conn.execute("PRAGMA foreign_keys = ON;")
        await self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                reminders_enabled INTEGER NOT NULL DEFAULT 1,
                mix_counter INTEGER NOT NULL DEFAULT 0,
                daily_actions INTEGER NOT NULL DEFAULT 0,
                daily_actions_date TEXT,
                reminder_times TEXT NOT NULL DEFAULT '[]',
                last_reminder_key TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS words (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word TEXT NOT NULL,
                word_key TEXT DEFAULT '',
                duplicate_key TEXT DEFAULT '',
                article TEXT DEFAULT '',
                transcription TEXT DEFAULT '',
                translation TEXT NOT NULL,
                example TEXT DEFAULT '',
                example_translation TEXT DEFAULT '',
                grammar TEXT DEFAULT '',
                related_grammar_ids TEXT NOT NULL DEFAULT '[]',
                notes TEXT DEFAULT '',
                source TEXT DEFAULT '',
                content_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS grammar_topics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                level TEXT NOT NULL DEFAULT 'OTHER',
                content TEXT NOT NULL,
                examples TEXT DEFAULT '',
                tags TEXT DEFAULT '',
                order_index INTEGER NOT NULL DEFAULT 0,
                content_hash TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS progress (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                word_id INTEGER NOT NULL,
                status INTEGER NOT NULL DEFAULT 1,
                shown_count INTEGER NOT NULL DEFAULT 0,
                correct_count INTEGER NOT NULL DEFAULT 0,
                error_count INTEGER NOT NULL DEFAULT 0,
                next_repeat_at TEXT,
                last_seen_at TEXT,
                last_result TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(user_id, word_id),
                FOREIGN KEY(user_id) REFERENCES users(user_id) ON DELETE CASCADE,
                FOREIGN KEY(word_id) REFERENCES words(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_progress_user_repeat
            ON progress(user_id, next_repeat_at);
            """
        )
        await self._run_migrations()
        await self.conn.commit()

    async def _run_migrations(self) -> None:
        default_times_json = json.dumps(self.default_reminder_times, ensure_ascii=False)
        await self._ensure_column("users", "reminder_times", "TEXT NOT NULL DEFAULT '[]'")
        await self._ensure_column("users", "last_reminder_key", "TEXT NOT NULL DEFAULT ''")
        await self._ensure_column("words", "word_key", "TEXT DEFAULT ''")
        await self._ensure_column("words", "duplicate_key", "TEXT DEFAULT ''")
        await self._ensure_column("words", "article", "TEXT DEFAULT ''")
        await self._ensure_column("words", "example_translation", "TEXT DEFAULT ''")
        await self._ensure_column("words", "related_grammar_ids", "TEXT NOT NULL DEFAULT '[]'")
        await self._ensure_column("grammar_topics", "level", "TEXT NOT NULL DEFAULT 'OTHER'")
        await self._ensure_column("grammar_topics", "order_index", "INTEGER NOT NULL DEFAULT 0")

        await self.conn.execute(
            """
            UPDATE users
            SET reminder_times = ?
            WHERE reminder_times IS NULL OR TRIM(reminder_times) = ''
            """,
            (default_times_json,),
        )
        await self.conn.execute(
            """
            UPDATE users
            SET last_reminder_key = ''
            WHERE last_reminder_key IS NULL
            """
        )
        await self.conn.execute(
            """
            UPDATE words
            SET related_grammar_ids = '[]'
            WHERE related_grammar_ids IS NULL OR TRIM(related_grammar_ids) = ''
            """
        )
        await self._refresh_word_keys()
        await self._normalize_grammar_levels()
        await self._rebuild_grammar_order()

    async def _refresh_word_keys(self) -> None:
        rows = await self._fetchall(
            "SELECT id, word, translation FROM words"
        )
        for row in rows:
            word_key = normalize_word_key(str(row["word"]))
            duplicate_key = make_duplicate_key(str(row["word"]), str(row["translation"]))
            await self.conn.execute(
                """
                UPDATE words
                SET word_key = ?, duplicate_key = ?
                WHERE id = ?
                """,
                (word_key, duplicate_key, int(row["id"])),
            )

    async def _normalize_grammar_levels(self) -> None:
        rows = await self._fetchall("SELECT id, level FROM grammar_topics")
        for row in rows:
            level = normalize_grammar_level(row["level"])
            await self.conn.execute(
                "UPDATE grammar_topics SET level = ? WHERE id = ?",
                (level, int(row["id"])),
            )

    async def _ensure_column(self, table: str, column: str, definition: str) -> None:
        rows = await self._fetchall(f"PRAGMA table_info({table})")
        existing = {str(row["name"]) for row in rows}
        if column in existing:
            return
        await self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")

    async def _rebuild_grammar_order(self) -> None:
        for level in GRAMMAR_LEVELS:
            rows = await self._fetchall(
                """
                SELECT id
                FROM grammar_topics
                WHERE level = ?
                ORDER BY
                    CASE WHEN order_index <= 0 THEN 1 ELSE 0 END,
                    order_index ASC,
                    id ASC
                """,
                (level,),
            )
            for index, row in enumerate(rows, start=1):
                await self.conn.execute(
                    "UPDATE grammar_topics SET order_index = ? WHERE id = ?",
                    (index, int(row["id"])),
                )

    async def close(self) -> None:
        if self.conn is not None:
            await self.conn.close()

    async def _fetchone(self, query: str, params: tuple[Any, ...] = ()) -> aiosqlite.Row | None:
        cursor = await self.conn.execute(query, params)
        row = await cursor.fetchone()
        await cursor.close()
        return row

    async def _fetchall(self, query: str, params: tuple[Any, ...] = ()) -> list[aiosqlite.Row]:
        cursor = await self.conn.execute(query, params)
        rows = await cursor.fetchall()
        await cursor.close()
        return rows

    async def upsert_user(self, user_id: int, username: str | None, first_name: str | None) -> None:
        now = isoformat(utc_now())
        today = local_today()
        default_times_json = json.dumps(self.default_reminder_times, ensure_ascii=False)
        await self.conn.execute(
            """
            INSERT INTO users (
                user_id, username, first_name, reminders_enabled, mix_counter,
                daily_actions, daily_actions_date, reminder_times, last_reminder_key,
                created_at, updated_at
            )
            VALUES (?, ?, ?, 1, 0, 0, ?, ?, '', ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username=excluded.username,
                first_name=excluded.first_name,
                updated_at=excluded.updated_at
            """,
            (user_id, username or "", first_name or "", today, default_times_json, now, now),
        )
        await self.conn.commit()
        await self.reset_daily_actions_if_needed(user_id)
        await self.ensure_user_reminder_defaults(user_id)

    async def ensure_user_reminder_defaults(self, user_id: int) -> None:
        row = await self._fetchone(
            "SELECT reminder_times FROM users WHERE user_id = ?",
            (user_id,),
        )
        if row is None:
            return
        slots = padded_slots(parse_list(row["reminder_times"]))
        await self.conn.execute(
            "UPDATE users SET reminder_times = ?, updated_at = ? WHERE user_id = ?",
            (json.dumps(slots, ensure_ascii=False), isoformat(utc_now()), user_id),
        )
        await self.conn.commit()

    async def get_setting(self, key: str) -> str | None:
        row = await self._fetchone("SELECT value FROM app_settings WHERE key = ?", (key,))
        return None if row is None else str(row["value"])

    async def set_setting(self, key: str, value: str) -> None:
        await self.conn.execute(
            """
            INSERT INTO app_settings(key, value)
            VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value=excluded.value
            """,
            (key, value),
        )
        await self.conn.commit()

    async def get_users_for_reminders(self) -> list[aiosqlite.Row]:
        return await self._fetchall(
            """
            SELECT user_id, reminder_times, last_reminder_key
            FROM users
            WHERE reminders_enabled = 1
            ORDER BY user_id
            """
        )

    async def mark_reminder_sent(self, user_id: int, reminder_key: str) -> None:
        await self.conn.execute(
            "UPDATE users SET last_reminder_key = ?, updated_at = ? WHERE user_id = ?",
            (reminder_key, isoformat(utc_now()), user_id),
        )
        await self.conn.commit()

    async def reset_daily_actions_if_needed(self, user_id: int) -> None:
        row = await self._fetchone(
            "SELECT daily_actions_date FROM users WHERE user_id = ?",
            (user_id,),
        )
        if row is None:
            return
        today = local_today()
        if row["daily_actions_date"] != today:
            await self.conn.execute(
                """
                UPDATE users
                SET daily_actions = 0, daily_actions_date = ?, updated_at = ?
                WHERE user_id = ?
                """,
                (today, isoformat(utc_now()), user_id),
            )
            await self.conn.commit()

    async def increment_daily_actions(self, user_id: int, amount: int = 1) -> None:
        await self.reset_daily_actions_if_needed(user_id)
        await self.conn.execute(
            """
            UPDATE users
            SET daily_actions = daily_actions + ?, updated_at = ?
            WHERE user_id = ?
            """,
            (amount, isoformat(utc_now()), user_id),
        )
        await self.conn.commit()

    async def set_reminders_enabled(self, user_id: int, enabled: bool) -> None:
        await self.conn.execute(
            "UPDATE users SET reminders_enabled = ?, updated_at = ? WHERE user_id = ?",
            (1 if enabled else 0, isoformat(utc_now()), user_id),
        )
        await self.conn.commit()

    async def get_reminders_enabled(self, user_id: int) -> bool:
        row = await self._fetchone(
            "SELECT reminders_enabled FROM users WHERE user_id = ?",
            (user_id,),
        )
        return bool(row["reminders_enabled"]) if row else True

    async def get_user_reminder_settings(self, user_id: int) -> dict[str, Any]:
        row = await self._fetchone(
            """
            SELECT reminders_enabled, reminder_times
            FROM users
            WHERE user_id = ?
            """,
            (user_id,),
        )
        if row is None:
            return {"enabled": True, "slots": self.default_reminder_times.copy()}
        return {
            "enabled": bool(row["reminders_enabled"]),
            "slots": padded_slots(parse_list(row["reminder_times"])),
        }

    async def set_user_reminder_slot(self, user_id: int, slot_index: int, time_value: str) -> list[str]:
        settings = await self.get_user_reminder_settings(user_id)
        slots = settings["slots"]
        clean_value = time_value.strip()
        slots[slot_index] = clean_value

        for index, slot in enumerate(list(slots)):
            if index != slot_index and slot == clean_value:
                slots[index] = ""

        slots = padded_slots(slots)
        await self.conn.execute(
            "UPDATE users SET reminder_times = ?, updated_at = ? WHERE user_id = ?",
            (json.dumps(slots, ensure_ascii=False), isoformat(utc_now()), user_id),
        )
        await self.conn.commit()
        return slots

    async def clear_user_reminder_slot(self, user_id: int, slot_index: int) -> list[str]:
        settings = await self.get_user_reminder_settings(user_id)
        slots = settings["slots"]
        slots[slot_index] = ""
        slots = padded_slots(slots)
        await self.conn.execute(
            "UPDATE users SET reminder_times = ?, updated_at = ? WHERE user_id = ?",
            (json.dumps(slots, ensure_ascii=False), isoformat(utc_now()), user_id),
        )
        await self.conn.commit()
        return slots

    async def reset_user_reminder_slots(self, user_id: int) -> list[str]:
        slots = self.default_reminder_times.copy()
        await self.conn.execute(
            "UPDATE users SET reminder_times = ?, updated_at = ? WHERE user_id = ?",
            (json.dumps(slots, ensure_ascii=False), isoformat(utc_now()), user_id),
        )
        await self.conn.commit()
        return slots

    async def _existing_grammar_by_hash(self, content_hash: str) -> aiosqlite.Row | None:
        return await self._fetchone(
            "SELECT * FROM grammar_topics WHERE content_hash = ?",
            (content_hash,),
        )

    async def _existing_grammar_by_title(self, title: str) -> aiosqlite.Row | None:
        return await self._fetchone(
            "SELECT * FROM grammar_topics WHERE LOWER(title) = LOWER(?) LIMIT 1",
            (title,),
        )

    async def _next_grammar_order(self, level: str) -> int:
        row = await self._fetchone(
            "SELECT COALESCE(MAX(order_index), 0) AS max_value FROM grammar_topics WHERE level = ?",
            (level,),
        )
        return int(row["max_value"]) + 1 if row else 1

    async def _merge_grammar_topic(
        self,
        existing: aiosqlite.Row,
        title: str,
        level: str,
        content: str,
        examples: list[str],
        tags: list[str],
    ) -> bool:
        merged_title = title or str(existing["title"])
        merged_level = str(existing["level"] or "OTHER")
        if merged_level == "OTHER" and level != "OTHER":
            merged_level = level

        merged_content = str(existing["content"])
        if content and (not merged_content or len(content) > len(merged_content)):
            merged_content = content

        merged_examples = unique_preserve_order(parse_list(existing["examples"]) + examples)
        merged_tags = unique_preserve_order(parse_list(existing["tags"]) + tags)

        changed = (
            merged_title != str(existing["title"])
            or merged_level != str(existing["level"])
            or merged_content != str(existing["content"])
            or "\n".join(merged_examples) != str(existing["examples"])
            or ", ".join(merged_tags) != str(existing["tags"])
        )
        if not changed:
            return False

        await self.conn.execute(
            """
            UPDATE grammar_topics
            SET title = ?, level = ?, content = ?, examples = ?, tags = ?
            WHERE id = ?
            """,
            (
                merged_title,
                merged_level,
                merged_content,
                "\n".join(merged_examples),
                ", ".join(merged_tags),
                int(existing["id"]),
            ),
        )
        return True

    async def _resolve_related_grammar_ids(self, values: Any) -> list[int]:
        raw_items = parse_list(values)
        if not raw_items:
            return []

        all_topics = await self._fetchall(
            "SELECT id, title FROM grammar_topics ORDER BY level ASC, order_index ASC, id ASC"
        )
        title_map = {normalize_text(str(row["title"])): int(row["id"]) for row in all_topics}

        resolved: list[int] = []
        for item in raw_items:
            try:
                resolved.append(int(item))
                continue
            except ValueError:
                pass
            grammar_id = title_map.get(normalize_text(item))
            if grammar_id is not None:
                resolved.append(grammar_id)
        return unique_ints(resolved)

    async def _existing_word_duplicate(self, word: str, translation: str) -> aiosqlite.Row | None:
        duplicate_key = make_duplicate_key(word, translation)
        existing = await self._fetchone(
            "SELECT * FROM words WHERE duplicate_key = ? LIMIT 1",
            (duplicate_key,),
        )
        if existing is not None:
            return existing

        candidates = await self._fetchall(
            "SELECT * FROM words WHERE LOWER(translation) = LOWER(?)",
            (translation,),
        )
        target_key = normalize_word_key(word)
        for row in candidates:
            if normalize_word_key(str(row["word"])) == target_key:
                return row
        return None

    async def _merge_word(
        self,
        existing: aiosqlite.Row,
        word: str,
        article: str,
        translation: str,
        transcription: str,
        example: str,
        example_translation: str,
        grammar: str,
        related_grammar_ids: list[int],
        notes: str,
        source: str,
    ) -> bool:
        merged_word = str(existing["word"] or "")
        if word and (normalize_word_key(merged_word) != normalize_word_key(word) or merged_word.lower().startswith(("der ", "die ", "das "))):
            merged_word = word

        merged_article = article or str(existing["article"] or "")
        merged_transcription = transcription or str(existing["transcription"] or "")
        merged_example = example or str(existing["example"] or "")
        merged_example_translation = example_translation or str(existing["example_translation"] or "")
        existing_grammar = str(existing["grammar"] or "")
        merged_grammar = existing_grammar
        if grammar and (not existing_grammar or len(grammar) > len(existing_grammar)):
            merged_grammar = grammar
        merged_notes = notes or str(existing["notes"] or "")
        merged_source = source or str(existing["source"] or "")
        merged_related = unique_ints(parse_int_list(existing["related_grammar_ids"]) + related_grammar_ids)
        merged_word_key = normalize_word_key(merged_word)
        merged_duplicate_key = make_duplicate_key(merged_word, translation or str(existing["translation"]))

        changed = (
            merged_word != str(existing["word"] or "")
            or merged_word_key != str(existing["word_key"] or "")
            or merged_duplicate_key != str(existing["duplicate_key"] or "")
            or merged_article != str(existing["article"] or "")
            or merged_transcription != str(existing["transcription"] or "")
            or merged_example != str(existing["example"] or "")
            or merged_example_translation != str(existing["example_translation"] or "")
            or merged_grammar != str(existing["grammar"] or "")
            or json.dumps(merged_related, ensure_ascii=False) != str(existing["related_grammar_ids"] or "[]")
            or merged_notes != str(existing["notes"] or "")
            or merged_source != str(existing["source"] or "")
        )
        if not changed:
            return False

        await self.conn.execute(
            """
            UPDATE words
            SET word = ?, word_key = ?, duplicate_key = ?, article = ?, transcription = ?,
                example = ?, example_translation = ?, grammar = ?, related_grammar_ids = ?,
                notes = ?, source = ?
            WHERE id = ?
            """,
            (
                merged_word,
                merged_word_key,
                merged_duplicate_key,
                merged_article,
                merged_transcription,
                merged_example,
                merged_example_translation,
                merged_grammar,
                json.dumps(merged_related, ensure_ascii=False),
                merged_notes,
                merged_source,
                int(existing["id"]),
            ),
        )
        return True

    async def import_content(self, payload: Any) -> dict[str, int]:
        if isinstance(payload, list):
            words_items = payload
            grammar_items: list[Any] = []
        elif isinstance(payload, dict):
            words_items = payload.get("words", [])
            grammar_items = payload.get("grammar_topics", payload.get("grammar", []))
        else:
            raise ValueError("JSON должен быть массивом слов или объектом с keys words / grammar_topics.")

        if not isinstance(words_items, list) or not isinstance(grammar_items, list):
            raise ValueError("Поля words и grammar_topics должны быть массивами.")

        result = {
            "words_added": 0,
            "words_updated": 0,
            "words_skipped": 0,
            "grammar_added": 0,
            "grammar_updated": 0,
            "grammar_skipped": 0,
        }
        now = isoformat(utc_now())

        for item in grammar_items:
            if not isinstance(item, dict):
                result["grammar_skipped"] += 1
                continue

            title = stringify(item.get("title"))
            content = stringify(item.get("content"))
            if not title or not content:
                result["grammar_skipped"] += 1
                continue

            level = normalize_grammar_level(item.get("level") or item.get("module"))
            examples = unique_preserve_order(parse_list(item.get("examples")))
            tags = unique_preserve_order(parse_list(item.get("tags")))
            content_hash = hashlib.sha256(
                f"{normalize_text(title)}|{normalize_text(content)}".encode("utf-8")
            ).hexdigest()

            existing = await self._existing_grammar_by_hash(content_hash)
            if existing is None:
                existing = await self._existing_grammar_by_title(title)

            if existing is not None:
                changed = await self._merge_grammar_topic(existing, title, level, content, examples, tags)
                if changed:
                    result["grammar_updated"] += 1
                else:
                    result["grammar_skipped"] += 1
                continue

            order_index = await self._next_grammar_order(level)
            cursor = await self.conn.execute(
                """
                INSERT INTO grammar_topics (
                    title, level, content, examples, tags, order_index, content_hash, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title,
                    level,
                    content,
                    "\n".join(examples),
                    ", ".join(tags),
                    order_index,
                    content_hash,
                    now,
                ),
            )
            result["grammar_added"] += max(cursor.rowcount, 0)
            await cursor.close()

        for item in words_items:
            if not isinstance(item, dict):
                result["words_skipped"] += 1
                continue

            raw_word = stringify(item.get("word"))
            translation = stringify(item.get("translation"))
            if not raw_word or not translation:
                result["words_skipped"] += 1
                continue

            word, article = split_word_and_article(raw_word, item.get("article"))
            if not word:
                result["words_skipped"] += 1
                continue

            transcription = stringify(item.get("transcription"))
            example = stringify(item.get("example"))
            example_translation = stringify(item.get("example_translation") or item.get("exampleTranslation"))
            grammar = stringify(item.get("grammar") or item.get("grammar_info"))
            notes = stringify(item.get("notes"))
            source = stringify(item.get("source"))
            related_grammar_ids = await self._resolve_related_grammar_ids(
                item.get("related_grammar")
                or item.get("related_grammar_ids")
                or item.get("grammar_links")
            )

            content_hash = hashlib.sha256(
                f"{make_duplicate_key(word, translation)}".encode("utf-8")
            ).hexdigest()
            existing = await self._existing_word_duplicate(word, translation)

            if existing is not None:
                changed = await self._merge_word(
                    existing=existing,
                    word=word,
                    article=article,
                    translation=translation,
                    transcription=transcription,
                    example=example,
                    example_translation=example_translation,
                    grammar=grammar,
                    related_grammar_ids=related_grammar_ids,
                    notes=notes,
                    source=source,
                )
                if changed:
                    result["words_updated"] += 1
                else:
                    result["words_skipped"] += 1
                continue

            cursor = await self.conn.execute(
                """
                INSERT INTO words (
                    word, word_key, duplicate_key, article, transcription, translation,
                    example, example_translation, grammar, related_grammar_ids, notes,
                    source, content_hash, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    word,
                    normalize_word_key(word),
                    make_duplicate_key(word, translation),
                    article,
                    transcription,
                    translation,
                    example,
                    example_translation,
                    grammar,
                    json.dumps(related_grammar_ids, ensure_ascii=False),
                    notes,
                    source,
                    content_hash,
                    now,
                ),
            )
            result["words_added"] += max(cursor.rowcount, 0)
            await cursor.close()

        await self._rebuild_grammar_order()
        await self.conn.commit()
        return result

    async def _grammar_id_to_title_map(self) -> dict[int, str]:
        rows = await self._fetchall("SELECT id, title FROM grammar_topics")
        return {int(row["id"]): str(row["title"]) for row in rows}

    async def export_content(self) -> dict[str, Any]:
        words_rows = await self._fetchall(
            """
            SELECT
                word, article, transcription, translation, example, example_translation,
                grammar, related_grammar_ids, notes, source
            FROM words
            ORDER BY id
            """
        )
        grammar_rows = await self._fetchall(
            """
            SELECT title, level, content, examples, tags, order_index
            FROM grammar_topics
            ORDER BY
                CASE level
                    WHEN 'A1' THEN 1
                    WHEN 'A2' THEN 2
                    WHEN 'B1' THEN 3
                    WHEN 'B2' THEN 4
                    ELSE 5
                END,
                order_index ASC,
                id ASC
            """
        )
        grammar_map = await self._grammar_id_to_title_map()

        words = [
            {
                "word": row["word"],
                "article": row["article"],
                "transcription": row["transcription"],
                "translation": row["translation"],
                "example": row["example"],
                "example_translation": row["example_translation"],
                "grammar": row["grammar"],
                "related_grammar": [
                    grammar_map[item_id]
                    for item_id in parse_int_list(row["related_grammar_ids"])
                    if item_id in grammar_map
                ],
                "notes": row["notes"],
                "source": row["source"],
            }
            for row in words_rows
        ]
        grammar_topics = [
            {
                "title": row["title"],
                "level": row["level"],
                "content": row["content"],
                "examples": row["examples"].splitlines() if row["examples"] else [],
                "tags": [tag.strip() for tag in row["tags"].split(",") if tag.strip()],
                "order": int(row["order_index"]),
            }
            for row in grammar_rows
        ]
        return {"words": words, "grammar_topics": grammar_topics}

    async def get_word(self, word_id: int) -> aiosqlite.Row | None:
        return await self._fetchone("SELECT * FROM words WHERE id = ?", (word_id,))

    async def get_word_for_user(self, user_id: int, word_id: int) -> dict[str, Any] | None:
        row = await self._fetchone(
            """
            SELECT
                w.*,
                COALESCE(p.status, -1) AS status
            FROM words AS w
            LEFT JOIN progress AS p
              ON p.word_id = w.id AND p.user_id = ?
            WHERE w.id = ?
            """,
            (user_id, word_id),
        )
        if row is None:
            return None

        payload = dict(row)
        grammar_map = await self._grammar_id_to_title_map()
        payload["related_grammar_titles"] = [
            grammar_map[item_id]
            for item_id in parse_int_list(payload.get("related_grammar_ids"))
            if item_id in grammar_map
        ]
        return payload

    async def get_related_grammar_topics_for_word(self, word_id: int) -> list[dict[str, Any]]:
        word = await self.get_word(word_id)
        if word is None:
            return []
        ids = parse_int_list(word["related_grammar_ids"])
        if not ids:
            return []

        placeholders = ", ".join("?" for _ in ids)
        rows = await self._fetchall(
            f"""
            SELECT id, title, level, content, examples, tags, order_index
            FROM grammar_topics
            WHERE id IN ({placeholders})
            ORDER BY
                CASE level
                    WHEN 'A1' THEN 1
                    WHEN 'A2' THEN 2
                    WHEN 'B1' THEN 3
                    WHEN 'B2' THEN 4
                    ELSE 5
                END,
                order_index ASC,
                id ASC
            """,
            tuple(ids),
        )
        return [dict(row) for row in rows]

    async def update_word_field(self, word_id: int, field: str, value: str) -> bool:
        word = await self.get_word(word_id)
        if word is None:
            return False

        allowed_simple_fields = {
            "transcription",
            "translation",
            "example",
            "example_translation",
            "grammar",
            "notes",
            "source",
        }
        normalized_field = field.strip().lower()

        if normalized_field in allowed_simple_fields:
            new_value = value.strip()
            if normalized_field == "translation":
                await self.conn.execute(
                    """
                    UPDATE words
                    SET translation = ?, duplicate_key = ?, content_hash = ?
                    WHERE id = ?
                    """,
                    (
                        new_value,
                        make_duplicate_key(str(word["word"]), new_value),
                        hashlib.sha256(make_duplicate_key(str(word["word"]), new_value).encode("utf-8")).hexdigest(),
                        word_id,
                    ),
                )
            else:
                await self.conn.execute(
                    f"UPDATE words SET {normalized_field} = ? WHERE id = ?",
                    (new_value, word_id),
                )
            await self.conn.commit()
            return True

        if normalized_field == "article":
            article = normalize_article(value, str(word["word"]))
            await self.conn.execute(
                "UPDATE words SET article = ? WHERE id = ?",
                (article, word_id),
            )
            await self.conn.commit()
            return True

        if normalized_field == "word":
            new_word, article = split_word_and_article(value, str(word["article"]))
            if not new_word:
                return False
            await self.conn.execute(
                """
                UPDATE words
                SET word = ?, word_key = ?, duplicate_key = ?, article = ?, content_hash = ?
                WHERE id = ?
                """,
                (
                    new_word,
                    normalize_word_key(new_word),
                    make_duplicate_key(new_word, str(word["translation"])),
                    article,
                    hashlib.sha256(make_duplicate_key(new_word, str(word["translation"])).encode("utf-8")).hexdigest(),
                    word_id,
                ),
            )
            await self.conn.commit()
            return True

        if normalized_field == "related_grammar":
            related_ids = await self._resolve_related_grammar_ids(value)
            await self.conn.execute(
                "UPDATE words SET related_grammar_ids = ? WHERE id = ?",
                (json.dumps(related_ids, ensure_ascii=False), word_id),
            )
            await self.conn.commit()
            return True

        return False

    async def get_progress(self, user_id: int, word_id: int) -> aiosqlite.Row | None:
        return await self._fetchone(
            "SELECT * FROM progress WHERE user_id = ? AND word_id = ?",
            (user_id, word_id),
        )

    async def _ensure_progress(self, user_id: int, word_id: int) -> aiosqlite.Row:
        progress = await self.get_progress(user_id, word_id)
        if progress is not None:
            return progress

        now = isoformat(utc_now())
        await self.conn.execute(
            """
            INSERT INTO progress (
                user_id, word_id, status, shown_count, correct_count,
                error_count, next_repeat_at, last_seen_at, last_result, created_at, updated_at
            )
            VALUES (?, ?, 1, 0, 0, 0, ?, ?, 'new', ?, ?)
            """,
            (
                user_id,
                word_id,
                isoformat(utc_now() + timedelta(hours=6)),
                now,
                now,
                now,
            ),
        )
        await self.conn.commit()
        return await self.get_progress(user_id, word_id)

    async def _get_next_new_word(self, user_id: int) -> aiosqlite.Row | None:
        return await self._fetchone(
            """
            SELECT w.*
            FROM words AS w
            WHERE NOT EXISTS (
                SELECT 1
                FROM progress AS p
                WHERE p.user_id = ? AND p.word_id = w.id
            )
            ORDER BY w.id
            LIMIT 1
            """,
            (user_id,),
        )

    async def _get_due_review_word(self, user_id: int) -> aiosqlite.Row | None:
        return await self._fetchone(
            """
            SELECT w.*, p.status, p.correct_count, p.error_count, p.shown_count
            FROM progress AS p
            JOIN words AS w ON w.id = p.word_id
            WHERE p.user_id = ?
              AND p.next_repeat_at IS NOT NULL
              AND p.next_repeat_at <= ?
            ORDER BY p.next_repeat_at ASC, p.last_seen_at ASC
            LIMIT 1
            """,
            (user_id, isoformat(utc_now())),
        )

    async def _get_fallback_review_word(self, user_id: int) -> aiosqlite.Row | None:
        return await self._fetchone(
            """
            SELECT w.*, p.status, p.correct_count, p.error_count, p.shown_count
            FROM progress AS p
            JOIN words AS w ON w.id = p.word_id
            WHERE p.user_id = ?
            ORDER BY
                CASE WHEN p.last_seen_at IS NULL THEN 0 ELSE 1 END,
                p.last_seen_at ASC,
                p.shown_count ASC,
                w.id ASC
            LIMIT 1
            """,
            (user_id,),
        )

    async def select_next_word(self, user_id: int) -> dict[str, Any] | None:
        await self.reset_daily_actions_if_needed(user_id)
        user = await self._fetchone("SELECT mix_counter FROM users WHERE user_id = ?", (user_id,))
        if user is None:
            return None

        prefer_review = (int(user["mix_counter"]) + 1) % 6 == 0
        new_word = await self._get_next_new_word(user_id)
        review_word = await self._get_due_review_word(user_id)
        fallback_word = await self._get_fallback_review_word(user_id)

        selected: aiosqlite.Row | None = None
        delivery_mode = "new"
        now = utc_now()
        now_iso = isoformat(now)

        if prefer_review:
            if review_word is not None:
                selected = review_word
                delivery_mode = "review"
            elif new_word is not None:
                selected = new_word
            elif fallback_word is not None:
                selected = fallback_word
                delivery_mode = "review"
        else:
            if new_word is not None:
                selected = new_word
            elif review_word is not None:
                selected = review_word
                delivery_mode = "review"
            elif fallback_word is not None:
                selected = fallback_word
                delivery_mode = "review"

        if selected is None:
            return None

        word_id = int(selected["id"])
        if delivery_mode == "new":
            await self.conn.execute(
                """
                INSERT INTO progress (
                    user_id, word_id, status, shown_count, correct_count, error_count,
                    next_repeat_at, last_seen_at, last_result, created_at, updated_at
                )
                VALUES (?, ?, 1, 1, 0, 0, ?, ?, 'new', ?, ?)
                """,
                (
                    user_id,
                    word_id,
                    isoformat(now + timedelta(hours=6)),
                    now_iso,
                    now_iso,
                    now_iso,
                ),
            )
        else:
            await self.conn.execute(
                """
                UPDATE progress
                SET shown_count = shown_count + 1,
                    last_seen_at = ?,
                    updated_at = ?
                WHERE user_id = ? AND word_id = ?
                """,
                (now_iso, now_iso, user_id, word_id),
            )

        await self.conn.execute(
            "UPDATE users SET mix_counter = mix_counter + 1, updated_at = ? WHERE user_id = ?",
            (now_iso, user_id),
        )
        await self.conn.commit()

        progress = await self.get_progress(user_id, word_id)
        result = dict(selected)
        result["delivery_mode"] = delivery_mode
        result["status"] = int(progress["status"]) if progress else 1
        result["correct_count"] = int(progress["correct_count"]) if progress else 0
        result["error_count"] = int(progress["error_count"]) if progress else 0
        return result

    async def mark_correct(self, user_id: int, word_id: int) -> datetime:
        progress = await self._ensure_progress(user_id, word_id)
        correct_count = int(progress["correct_count"]) + 1

        if correct_count == 1:
            next_repeat = utc_now() + timedelta(days=1)
        elif correct_count == 2:
            next_repeat = utc_now() + timedelta(days=3)
        elif correct_count == 3:
            next_repeat = utc_now() + timedelta(days=7)
        else:
            next_repeat = utc_now() + timedelta(days=14)

        status = 2 if correct_count >= 2 else 1
        now = isoformat(utc_now())
        await self.conn.execute(
            """
            UPDATE progress
            SET status = ?, correct_count = ?, next_repeat_at = ?, last_result = 'correct',
                updated_at = ?
            WHERE user_id = ? AND word_id = ?
            """,
            (status, correct_count, isoformat(next_repeat), now, user_id, word_id),
        )
        await self.conn.commit()
        await self.increment_daily_actions(user_id)
        return next_repeat

    async def mark_wrong(self, user_id: int, word_id: int) -> datetime:
        progress = await self._ensure_progress(user_id, word_id)
        error_count = int(progress["error_count"]) + 1
        next_repeat = utc_now() + timedelta(hours=2)
        now = isoformat(utc_now())
        await self.conn.execute(
            """
            UPDATE progress
            SET status = 1, error_count = ?, next_repeat_at = ?, last_result = 'wrong',
                updated_at = ?
            WHERE user_id = ? AND word_id = ?
            """,
            (error_count, isoformat(next_repeat), now, user_id, word_id),
        )
        await self.conn.commit()
        return next_repeat

    async def mark_known(self, user_id: int, word_id: int) -> datetime:
        await self._ensure_progress(user_id, word_id)
        next_repeat = utc_now() + timedelta(days=7)
        now = isoformat(utc_now())
        await self.conn.execute(
            """
            UPDATE progress
            SET status = 2,
                correct_count = CASE WHEN correct_count < 2 THEN 2 ELSE correct_count END,
                next_repeat_at = ?,
                last_result = 'known',
                updated_at = ?
            WHERE user_id = ? AND word_id = ?
            """,
            (isoformat(next_repeat), now, user_id, word_id),
        )
        await self.conn.commit()
        await self.increment_daily_actions(user_id)
        return next_repeat

    async def mark_later(self, user_id: int, word_id: int) -> datetime:
        progress = await self._ensure_progress(user_id, word_id)
        delay = timedelta(days=1) if int(progress["status"]) == 2 else timedelta(hours=6)
        next_repeat = utc_now() + delay
        await self.conn.execute(
            """
            UPDATE progress
            SET next_repeat_at = ?, last_result = 'later', updated_at = ?
            WHERE user_id = ? AND word_id = ?
            """,
            (isoformat(next_repeat), isoformat(utc_now()), user_id, word_id),
        )
        await self.conn.commit()
        return next_repeat

    async def get_stats(self, user_id: int) -> dict[str, Any]:
        await self.reset_daily_actions_if_needed(user_id)
        totals = await self._fetchone(
            """
            SELECT
                (SELECT COUNT(*) FROM words) AS total_words,
                (SELECT COUNT(*) FROM grammar_topics) AS total_grammar,
                (SELECT COUNT(*) FROM progress WHERE user_id = ? AND status = 1) AS in_progress,
                (SELECT COUNT(*) FROM progress WHERE user_id = ? AND status = 2) AS learned
            """,
            (user_id, user_id),
        )
        user = await self._fetchone(
            """
            SELECT reminders_enabled, daily_actions, reminder_times
            FROM users
            WHERE user_id = ?
            """,
            (user_id,),
        )
        total_words = int(totals["total_words"]) if totals else 0
        in_progress = int(totals["in_progress"]) if totals else 0
        learned = int(totals["learned"]) if totals else 0

        return {
            "total_words": total_words,
            "total_grammar": int(totals["total_grammar"]) if totals else 0,
            "not_started": max(total_words - in_progress - learned, 0),
            "in_progress": in_progress,
            "learned": learned,
            "daily_actions": int(user["daily_actions"]) if user else 0,
            "reminders_enabled": bool(user["reminders_enabled"]) if user else True,
            "reminder_slots": padded_slots(parse_list(user["reminder_times"])) if user else self.default_reminder_times.copy(),
        }

    def _status_where_clause(self, filter_name: str) -> tuple[str, tuple[Any, ...]]:
        normalized = filter_name.lower()
        if normalized == "new":
            return "COALESCE(p.status, -1) = -1", ()
        if normalized == "progress":
            return "COALESCE(p.status, -1) = 1", ()
        if normalized == "learned":
            return "COALESCE(p.status, -1) = 2", ()
        return "1 = 1", ()

    async def get_user_words_page(
        self,
        user_id: int,
        filter_name: str = "all",
        page: int = 1,
        page_size: int = 4,
    ) -> tuple[list[dict[str, Any]], int]:
        where_clause, extra_params = self._status_where_clause(filter_name)
        total_row = await self._fetchone(
            f"""
            SELECT COUNT(*) AS total
            FROM words AS w
            LEFT JOIN progress AS p
              ON p.word_id = w.id AND p.user_id = ?
            WHERE {where_clause}
            """,
            (user_id, *extra_params),
        )
        total = int(total_row["total"]) if total_row else 0
        total_pages = max((total + page_size - 1) // page_size, 1)
        safe_page = min(max(page, 1), total_pages)
        offset = (safe_page - 1) * page_size

        rows = await self._fetchall(
            f"""
            SELECT
                w.id,
                w.word,
                w.article,
                w.transcription,
                w.translation,
                w.example,
                w.example_translation,
                w.grammar,
                w.notes,
                w.source,
                COALESCE(p.status, -1) AS status
            FROM words AS w
            LEFT JOIN progress AS p
              ON p.word_id = w.id AND p.user_id = ?
            WHERE {where_clause}
            ORDER BY w.id
            LIMIT ? OFFSET ?
            """,
            (user_id, *extra_params, page_size, offset),
        )
        return [dict(row) for row in rows], total_pages

    async def get_words_page(
        self,
        user_id: int,
        page: int,
        page_size: int = 8,
    ) -> tuple[list[dict[str, Any]], int]:
        return await self.get_user_words_page(user_id, "all", page, page_size)

    async def get_grammar_level_counts(self) -> dict[str, int]:
        rows = await self._fetchall(
            """
            SELECT level, COUNT(*) AS total
            FROM grammar_topics
            GROUP BY level
            """
        )
        result = {level: 0 for level in GRAMMAR_LEVELS}
        for row in rows:
            result[str(row["level"])] = int(row["total"])
        return result

    async def get_grammar_page(
        self,
        page: int,
        page_size: int = 5,
        level: str = "ALL",
    ) -> tuple[list[dict[str, Any]], int]:
        normalized_level = normalize_grammar_level(level) if level != "ALL" else "ALL"
        if normalized_level == "ALL":
            total_row = await self._fetchone("SELECT COUNT(*) AS total FROM grammar_topics")
            total = int(total_row["total"]) if total_row else 0
            total_pages = max((total + page_size - 1) // page_size, 1)
            safe_page = min(max(page, 1), total_pages)
            offset = (safe_page - 1) * page_size
            rows = await self._fetchall(
                """
                SELECT id, title, level, content, examples, tags, order_index
                FROM grammar_topics
                ORDER BY
                    CASE level
                        WHEN 'A1' THEN 1
                        WHEN 'A2' THEN 2
                        WHEN 'B1' THEN 3
                        WHEN 'B2' THEN 4
                        ELSE 5
                    END,
                    order_index ASC,
                    id ASC
                LIMIT ? OFFSET ?
                """,
                (page_size, offset),
            )
            return [dict(row) for row in rows], total_pages

        total_row = await self._fetchone(
            "SELECT COUNT(*) AS total FROM grammar_topics WHERE level = ?",
            (normalized_level,),
        )
        total = int(total_row["total"]) if total_row else 0
        total_pages = max((total + page_size - 1) // page_size, 1)
        safe_page = min(max(page, 1), total_pages)
        offset = (safe_page - 1) * page_size
        rows = await self._fetchall(
            """
            SELECT id, title, level, content, examples, tags, order_index
            FROM grammar_topics
            WHERE level = ?
            ORDER BY order_index ASC, id ASC
            LIMIT ? OFFSET ?
            """,
            (normalized_level, page_size, offset),
        )
        return [dict(row) for row in rows], total_pages

    async def get_grammar_admin_list(self) -> list[dict[str, Any]]:
        rows = await self._fetchall(
            """
            SELECT id, title, level, order_index
            FROM grammar_topics
            ORDER BY
                CASE level
                    WHEN 'A1' THEN 1
                    WHEN 'A2' THEN 2
                    WHEN 'B1' THEN 3
                    WHEN 'B2' THEN 4
                    ELSE 5
                END,
                order_index ASC,
                id ASC
            """
        )
        return [dict(row) for row in rows]

    async def get_grammar_topic(self, grammar_id: int) -> dict[str, Any] | None:
        row = await self._fetchone(
            """
            SELECT id, title, level, content, examples, tags, order_index
            FROM grammar_topics
            WHERE id = ?
            """,
            (grammar_id,),
        )
        return dict(row) if row else None

    async def move_grammar_topic(self, grammar_id: int, new_position: int) -> bool:
        topic = await self._fetchone(
            "SELECT id, level FROM grammar_topics WHERE id = ?",
            (grammar_id,),
        )
        if topic is None:
            return False

        rows = await self._fetchall(
            """
            SELECT id
            FROM grammar_topics
            WHERE level = ?
            ORDER BY order_index ASC, id ASC
            """,
            (str(topic["level"]),),
        )
        ids = [int(row["id"]) for row in rows]
        if grammar_id not in ids:
            return False

        ids.remove(grammar_id)
        safe_position = min(max(new_position, 1), len(ids) + 1)
        ids.insert(safe_position - 1, grammar_id)

        for index, item_id in enumerate(ids, start=1):
            await self.conn.execute(
                "UPDATE grammar_topics SET order_index = ? WHERE id = ?",
                (index, item_id),
            )
        await self.conn.commit()
        return True

    async def delete_grammar_topic(self, grammar_id: int) -> bool:
        row = await self._fetchone(
            "SELECT id, level FROM grammar_topics WHERE id = ?",
            (grammar_id,),
        )
        if row is None:
            return False

        words = await self._fetchall("SELECT id, related_grammar_ids FROM words")
        for word in words:
            ids = [item for item in parse_int_list(word["related_grammar_ids"]) if item != grammar_id]
            await self.conn.execute(
                "UPDATE words SET related_grammar_ids = ? WHERE id = ?",
                (json.dumps(ids, ensure_ascii=False), int(word["id"])),
            )

        await self.conn.execute("DELETE FROM grammar_topics WHERE id = ?", (grammar_id,))
        await self._rebuild_grammar_order()
        await self.conn.commit()
        return True

    async def clear_grammar_topics(self, level: str | None = None) -> int:
        if level:
            normalized_level = normalize_grammar_level(level)
            row = await self._fetchone(
                "SELECT COUNT(*) AS total FROM grammar_topics WHERE level = ?",
                (normalized_level,),
            )
            total = int(row["total"]) if row else 0
            to_delete = await self._fetchall(
                "SELECT id FROM grammar_topics WHERE level = ?",
                (normalized_level,),
            )
            delete_ids = {int(item["id"]) for item in to_delete}
            if delete_ids:
                words = await self._fetchall("SELECT id, related_grammar_ids FROM words")
                for word in words:
                    ids = [item for item in parse_int_list(word["related_grammar_ids"]) if item not in delete_ids]
                    await self.conn.execute(
                        "UPDATE words SET related_grammar_ids = ? WHERE id = ?",
                        (json.dumps(ids, ensure_ascii=False), int(word["id"])),
                    )
                await self.conn.execute("DELETE FROM grammar_topics WHERE level = ?", (normalized_level,))
                await self._rebuild_grammar_order()
                await self.conn.commit()
            return total

        row = await self._fetchone("SELECT COUNT(*) AS total FROM grammar_topics")
        total = int(row["total"]) if row else 0
        await self.conn.execute("DELETE FROM grammar_topics")
        await self.conn.execute("UPDATE words SET related_grammar_ids = '[]'")
        await self.conn.commit()
        return total

    async def dump_content_as_json(self) -> str:
        payload = await self.export_content()
        return json.dumps(payload, ensure_ascii=False, indent=2)
