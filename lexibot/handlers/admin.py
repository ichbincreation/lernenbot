from __future__ import annotations

import io
import json
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import BufferedInputFile, Message

from lexibot.config import Config
from lexibot.database import Database, GRAMMAR_LEVELS, normalize_grammar_level
from lexibot.handlers.common import is_admin, register_user, split_text
from lexibot.services.learning import format_word_detail


router = Router()


ADMIN_HELP_TEXT = """
<b>Админ-команды</b>

/prompt - промты для наполнения базы
/template - шаблон JSON
/export - выгрузить текущую базу
/grammar_ids - посмотреть порядок грамматики и ID
/grammar_delete ID - удалить одно правило
/grammar_move ID POSITION - переставить правило внутри уровня
/grammar_clear YES - удалить всю грамматику
/grammar_clear A1 - удалить только раздел A1
/grammar_clear OTHER - удалить раздел OTHER
/word ID - полная карточка слова
/word_edit ID field value - изменить поле слова

Поля для /word_edit:
word, article, transcription, translation, example, example_translation, grammar, related_grammar, notes, source
""".strip()


async def ensure_admin(message: Message, db: Database, config: Config) -> bool:
    await register_user(message, db, config)
    if await is_admin(message.from_user.id, db, config):
        return True
    await message.answer("Команда доступна только админу.")
    return False


@router.message(Command("admin"))
async def cmd_admin(message: Message, db: Database, config: Config) -> None:
    if not await ensure_admin(message, db, config):
        return
    await message.answer(ADMIN_HELP_TEXT)


@router.message(Command("export"))
async def cmd_export(message: Message, db: Database, config: Config) -> None:
    if not await ensure_admin(message, db, config):
        return

    payload = await db.dump_content_as_json()
    filename = f"content_export_{datetime.now():%Y%m%d_%H%M%S}.json"
    await message.answer_document(
        BufferedInputFile(payload.encode("utf-8"), filename=filename),
        caption="Текущая база выгружена в JSON.",
    )


@router.message(Command("grammar_ids"))
async def cmd_grammar_ids(message: Message, db: Database, config: Config) -> None:
    if not await ensure_admin(message, db, config):
        return

    items = await db.get_grammar_admin_list()
    if not items:
        await message.answer("В базе пока нет грамматических тем.")
        return

    lines = ["<b>Грамматика по уровням</b>", ""]
    current_level = None
    for item in items:
        if item["level"] != current_level:
            current_level = item["level"]
            lines.append(f"\n<b>{current_level}</b>")
        lines.append(f"{item['order_index']}. ID {item['id']} - {item['title']}")

    for chunk in split_text("\n".join(lines), max_length=3500):
        await message.answer(chunk)


@router.message(Command("grammar_delete"))
async def cmd_grammar_delete(message: Message, db: Database, config: Config) -> None:
    if not await ensure_admin(message, db, config):
        return

    parts = (message.text or "").split()
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Использование: /grammar_delete ID")
        return

    grammar_id = int(parts[1])
    removed = await db.delete_grammar_topic(grammar_id)
    if not removed:
        await message.answer("Правило с таким ID не найдено.")
        return
    await message.answer("Правило удалено. Порядок внутри уровня пересобран.")


@router.message(Command("grammar_move"))
async def cmd_grammar_move(message: Message, db: Database, config: Config) -> None:
    if not await ensure_admin(message, db, config):
        return

    parts = (message.text or "").split()
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Использование: /grammar_move ID POSITION")
        return

    grammar_id = int(parts[1])
    new_position = int(parts[2])
    moved = await db.move_grammar_topic(grammar_id, new_position)
    if not moved:
        await message.answer("Не удалось переставить правило. Проверьте ID.")
        return
    await message.answer(f"Правило ID {grammar_id} перемещено на позицию {new_position}.")


@router.message(Command("grammar_clear"))
async def cmd_grammar_clear(message: Message, db: Database, config: Config) -> None:
    if not await ensure_admin(message, db, config):
        return

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2:
        await message.answer("Использование: /grammar_clear YES или /grammar_clear A1")
        return

    scope = parts[1].strip().upper()
    if scope == "YES":
        deleted = await db.clear_grammar_topics()
        await message.answer(f"Удалено грамматических тем: <b>{deleted}</b>")
        return

    normalized_level = normalize_grammar_level(scope)
    if normalized_level not in GRAMMAR_LEVELS:
        await message.answer("Укажите YES или уровень: A1, A2, B1, B2, OTHER")
        return

    deleted = await db.clear_grammar_topics(normalized_level)
    await message.answer(f"Удалено грамматических тем из {normalized_level}: <b>{deleted}</b>")


@router.message(Command("word"))
async def cmd_word(message: Message, db: Database, config: Config) -> None:
    if not await ensure_admin(message, db, config):
        return

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not parts[1].isdigit():
        await message.answer("Использование: /word ID")
        return

    word_id = int(parts[1])
    word = await db.get_word_for_user(message.from_user.id, word_id)
    if word is None:
        await message.answer("Слово с таким ID не найдено.")
        return

    await message.answer(format_word_detail(word, is_admin=True))


@router.message(Command("word_edit"))
async def cmd_word_edit(message: Message, db: Database, config: Config) -> None:
    if not await ensure_admin(message, db, config):
        return

    parts = (message.text or "").split(maxsplit=3)
    if len(parts) != 4 or not parts[1].isdigit():
        await message.answer("Использование: /word_edit ID field value")
        return

    word_id = int(parts[1])
    field = parts[2].strip()
    value = parts[3].strip()
    updated = await db.update_word_field(word_id, field, value)
    if not updated:
        await message.answer("Не удалось обновить поле. Проверьте ID и название поля.")
        return

    word = await db.get_word_for_user(message.from_user.id, word_id)
    await message.answer("Поле обновлено.\n\n" + format_word_detail(word, is_admin=True))


@router.message(F.document)
async def upload_json(message: Message, bot: Bot, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    if not await is_admin(message.from_user.id, db, config):
        await message.answer("Загрузка контента доступна только админу.")
        return

    if not message.document.file_name.lower().endswith(".json"):
        await message.answer("Загрузите JSON-файл.")
        return

    file_buffer = io.BytesIO()
    await bot.download(message.document, destination=file_buffer)
    file_buffer.seek(0)

    try:
        payload = json.loads(file_buffer.read().decode("utf-8"))
        result = await db.import_content(payload)
    except json.JSONDecodeError:
        await message.answer("Не удалось прочитать JSON. Проверьте формат файла.")
        return
    except ValueError as exc:
        await message.answer(f"Ошибка формата: {exc}")
        return
    except Exception as exc:  # noqa: BLE001
        await message.answer(f"Ошибка загрузки: {exc}")
        return

    await message.answer(
        "Импорт завершен.\n\n"
        f"Добавлено слов: <b>{result['words_added']}</b>\n"
        f"Обновлено слов: <b>{result['words_updated']}</b>\n"
        f"Пропущено слов: <b>{result['words_skipped']}</b>\n"
        f"Добавлено тем грамматики: <b>{result['grammar_added']}</b>\n"
        f"Обновлено тем грамматики: <b>{result['grammar_updated']}</b>\n"
        f"Пропущено тем грамматики: <b>{result['grammar_skipped']}</b>"
    )
