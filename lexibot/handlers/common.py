from __future__ import annotations

import re

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, FSInputFile, Message

from lexibot.config import Config
from lexibot.database import Database
from lexibot.keyboards import (
    grammar_detail_keyboard,
    grammar_topic_keyboard,
    main_menu_keyboard,
    my_words_keyboard,
    reminders_settings_keyboard,
    word_detail_keyboard,
)
from lexibot.prompts import (
    GRAMMAR_CURRICULUM_PROMPT,
    GRAMMAR_EXTRACTION_PROMPT,
    MERGE_PROMPT,
    WORDS_EXTRACTION_PROMPT,
)
from lexibot.services.learning import (
    format_grammar_overview,
    format_grammar_page,
    format_grammar_topic_detail,
    format_stats,
    format_user_words_page,
    format_word_detail,
)
from lexibot.states import ReminderStates


router = Router()

TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def is_valid_time(value: str) -> bool:
    if not TIME_RE.match(value):
        return False
    hour, minute = value.split(":")
    return 0 <= int(hour) <= 23 and 0 <= int(minute) <= 59


def format_reminder_settings(enabled: bool, slots: list[str]) -> str:
    lines = [
        "<b>Напоминания</b>",
        "",
        f"Статус: <b>{'включены' if enabled else 'выключены'}</b>",
        "Максимум слотов: <b>3</b>",
        "",
    ]
    for index, slot in enumerate(slots, start=1):
        lines.append(f"{index}. {slot or 'не задано'}")
    lines.extend(
        [
            "",
            "Нажмите на слот, чтобы ввести время в формате HH:MM.",
            "Можно очистить отдельный слот или полностью выключить напоминания.",
        ]
    )
    return "\n".join(lines)


def split_text(value: str, max_length: int = 3500) -> list[str]:
    parts: list[str] = []
    current = ""
    for line in value.splitlines(keepends=True):
        if current and len(current) + len(line) > max_length:
            parts.append(current)
            current = line
        else:
            current += line
    if current:
        parts.append(current)
    return parts


HELP_TEXT_USER = """
<b>Команды бота</b>

/start - запуск и регистрация
/learn - показать следующую карточку
/mywords - ваши слова
/learned - сразу открыть выученные слова
/grammar - грамматика по уровням A1-A2-B1-B2
/stats - ваша статистика
/reminders - настроить напоминания
/help - краткая помощь
""".strip()


HELP_TEXT_ADMIN = """
<b>Команды админа</b>

/prompt - промты для наполнения базы
/template - шаблон JSON
/export - выгрузка текущей базы
/admin - список админ-команд
/grammar_ids - список правил с ID, уровнем и порядком
/grammar_delete ID - удалить отдельное правило
/grammar_move ID POSITION - переставить правило внутри уровня
/grammar_clear YES - удалить всю грамматику
/grammar_clear A1 - удалить только уровень A1
/grammar_clear OTHER - удалить раздел OTHER
/word ID - полная карточка слова по ID
/word_edit ID field value - изменить поле слова

JSON-файлы на загрузку принимает только админ.
""".strip()


async def register_user(message: Message, db: Database, config: Config) -> bool:
    user = message.from_user
    await db.upsert_user(user.id, user.username, user.first_name)

    if config.admin_ids:
        return False

    owner_user_id = await db.get_setting("owner_user_id")
    if owner_user_id is None:
        await db.set_setting("owner_user_id", str(user.id))
        return True
    return False


async def is_admin(user_id: int, db: Database, config: Config) -> bool:
    if config.admin_ids and user_id in config.admin_ids:
        return True
    owner_user_id = await db.get_setting("owner_user_id")
    return owner_user_id == str(user_id)


async def build_help_text(user_id: int, db: Database, config: Config) -> tuple[str, bool]:
    admin_mode = await is_admin(user_id, db, config)
    text = HELP_TEXT_USER
    if admin_mode:
        text += "\n\n" + HELP_TEXT_ADMIN
    return text, admin_mode


async def render_mywords_page(
    user_id: int,
    db: Database,
    filter_name: str,
    page: int,
) -> tuple[str, object]:
    items, total_pages = await db.get_user_words_page(user_id, filter_name=filter_name, page=page)
    safe_page = min(max(page, 1), total_pages)
    text = format_user_words_page(items, filter_name, safe_page, total_pages)
    keyboard = my_words_keyboard(filter_name, safe_page, total_pages, items)
    return text, keyboard


async def render_grammar_page(db: Database, level: str, page: int) -> tuple[str, object]:
    items, total_pages = await db.get_grammar_page(page=page, level=level)
    safe_page = min(max(page, 1), total_pages)
    if level == "ALL" and safe_page == 1:
        counts = await db.get_grammar_level_counts()
        text = format_grammar_overview(counts) + "\n\n" + format_grammar_page(items, safe_page, total_pages, level)
    else:
        text = format_grammar_page(items, safe_page, total_pages, level)
    keyboard = grammar_topic_keyboard(level, safe_page, total_pages, items)
    return text, keyboard


@router.message(CommandStart())
async def cmd_start(message: Message, db: Database, config: Config) -> None:
    became_owner = await register_user(message, db, config)
    admin_mode = await is_admin(message.from_user.id, db, config)
    text = (
        "Бот готов к работе.\n\n"
        "1. Нажмите <b>Учить слова</b> или введите /learn.\n"
        "2. Для наполнения базы админ открывает /prompt и /template.\n"
        "3. Если вы загружаете JSON впервые и админы не указаны в .env, "
        "первый пользователь становится админом автоматически."
    )
    if became_owner:
        text += "\n\n<b>Вы автоматически назначены админом этого бота.</b>"

    await message.answer(text, reply_markup=main_menu_keyboard(admin_mode))


@router.message(Command("help"))
async def cmd_help(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    text, admin_mode = await build_help_text(message.from_user.id, db, config)
    await message.answer(text, reply_markup=main_menu_keyboard(admin_mode))


@router.message(Command("prompt", "promt"))
async def cmd_prompt(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    if not await is_admin(message.from_user.id, db, config):
        await message.answer("Промты доступны только админу.")
        return

    await message.answer(
        "<b>Промты для наполнения базы</b>\n\n"
        "Ниже идут 4 отдельных сообщения: для слов, для грамматики, для большого курса грамматики и для удаления дублей."
    )
    await message.answer(f"Промт для слов:\n\n{WORDS_EXTRACTION_PROMPT}", parse_mode=None)
    await message.answer(f"Промт для грамматики:\n\n{GRAMMAR_EXTRACTION_PROMPT}", parse_mode=None)
    await message.answer(
        f"Промт для большого курса грамматики:\n\n{GRAMMAR_CURRICULUM_PROMPT}",
        parse_mode=None,
    )
    await message.answer(f"Промт для удаления дублей:\n\n{MERGE_PROMPT}", parse_mode=None)


@router.message(Command("template"))
async def cmd_template(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    if not await is_admin(message.from_user.id, db, config):
        await message.answer("Шаблон для загрузки доступен только админу.")
        return

    await message.answer_document(
        FSInputFile(config.template_path),
        caption="Шаблон JSON для загрузки в бота.",
    )


@router.message(Command("stats"))
async def cmd_stats(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    stats = await db.get_stats(message.from_user.id)
    await message.answer(format_stats(stats))


@router.message(Command("mywords"))
@router.message(Command("words"))
async def cmd_mywords(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    text, keyboard = await render_mywords_page(message.from_user.id, db, "all", 1)
    await message.answer(text, reply_markup=keyboard)


@router.message(Command("learned"))
async def cmd_learned(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    text, keyboard = await render_mywords_page(message.from_user.id, db, "learned", 1)
    await message.answer(text, reply_markup=keyboard)


@router.message(Command("grammar"))
async def cmd_grammar(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    counts = await db.get_grammar_level_counts()
    if not any(counts.values()):
        await message.answer("В базе пока нет тем по грамматике.")
        return

    text, keyboard = await render_grammar_page(db, "ALL", 1)
    await message.answer(text, reply_markup=keyboard)


@router.message(Command("reminders"))
async def cmd_reminders(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    settings = await db.get_user_reminder_settings(message.from_user.id)
    await message.answer(
        format_reminder_settings(settings["enabled"], settings["slots"]),
        reply_markup=reminders_settings_keyboard(settings["enabled"], settings["slots"]),
    )


@router.callback_query(F.data.startswith("mywords:"))
async def cb_mywords(query: CallbackQuery, db: Database) -> None:
    _prefix, filter_name, page_raw = query.data.split(":")
    page = int(page_raw)
    text, keyboard = await render_mywords_page(query.from_user.id, db, filter_name, page)
    await query.message.edit_text(text, reply_markup=keyboard)
    await query.answer()


@router.callback_query(F.data.startswith("wordinfo:"))
async def cb_wordinfo(query: CallbackQuery, db: Database, config: Config) -> None:
    _prefix, filter_name, page_raw, word_id_raw = query.data.split(":")
    word_id = int(word_id_raw)
    word = await db.get_word_for_user(query.from_user.id, word_id)
    if word is None:
        await query.answer("Слово не найдено", show_alert=True)
        return

    admin_mode = await is_admin(query.from_user.id, db, config)
    await query.message.edit_text(
        format_word_detail(word, is_admin=admin_mode),
        reply_markup=word_detail_keyboard(filter_name, int(page_raw)),
    )
    await query.answer()


@router.callback_query(F.data.startswith("grammar:"))
async def cb_grammar(query: CallbackQuery, db: Database) -> None:
    _prefix, level, page_raw = query.data.split(":")
    page = int(page_raw)
    text, keyboard = await render_grammar_page(db, level, page)
    await query.message.edit_text(text, reply_markup=keyboard)
    await query.answer()


@router.callback_query(F.data.startswith("grammardetail:"))
async def cb_grammar_detail(query: CallbackQuery, db: Database) -> None:
    _prefix, level, page_raw, grammar_id_raw = query.data.split(":")
    topic = await db.get_grammar_topic(int(grammar_id_raw))
    if topic is None:
        await query.answer("Тема не найдена", show_alert=True)
        return

    await query.message.edit_text(
        format_grammar_topic_detail(topic),
        reply_markup=grammar_detail_keyboard(level, int(page_raw)),
    )
    await query.answer()


async def refresh_reminder_message(query: CallbackQuery, db: Database) -> None:
    settings = await db.get_user_reminder_settings(query.from_user.id)
    text = format_reminder_settings(settings["enabled"], settings["slots"])
    markup = reminders_settings_keyboard(settings["enabled"], settings["slots"])
    try:
        await query.message.edit_text(text, reply_markup=markup)
    except Exception:  # noqa: BLE001
        await query.message.answer(text, reply_markup=markup)


@router.callback_query(F.data == "reminders:on")
async def cb_reminders_on(query: CallbackQuery, db: Database) -> None:
    await db.set_reminders_enabled(query.from_user.id, True)
    await refresh_reminder_message(query, db)
    await query.answer("Напоминания включены")


@router.callback_query(F.data == "reminders:off")
async def cb_reminders_off(query: CallbackQuery, db: Database) -> None:
    await db.set_reminders_enabled(query.from_user.id, False)
    await refresh_reminder_message(query, db)
    await query.answer("Напоминания выключены")


@router.callback_query(F.data == "reminders:reset")
async def cb_reminders_reset(query: CallbackQuery, db: Database) -> None:
    await db.reset_user_reminder_slots(query.from_user.id)
    await refresh_reminder_message(query, db)
    await query.answer("Слоты сброшены")


@router.callback_query(F.data.startswith("reminders:clear:"))
async def cb_reminders_clear(query: CallbackQuery, db: Database) -> None:
    slot_index = int(query.data.split(":")[-1]) - 1
    await db.clear_user_reminder_slot(query.from_user.id, slot_index)
    await refresh_reminder_message(query, db)
    await query.answer("Слот очищен")


@router.callback_query(F.data.startswith("reminders:edit:"))
async def cb_reminders_edit(query: CallbackQuery, db: Database, state: FSMContext) -> None:
    slot_index = int(query.data.split(":")[-1]) - 1
    await state.set_state(ReminderStates.waiting_for_time)
    await state.update_data(slot_index=slot_index)
    await query.answer()
    await query.message.answer(
        "Введите новое время в формате HH:MM.\n"
        "Например: <b>09:30</b>\n"
        "Для отмены напишите <b>отмена</b>."
    )


@router.message(ReminderStates.waiting_for_time)
async def process_reminder_time(message: Message, db: Database, state: FSMContext) -> None:
    text = (message.text or "").strip()
    if text.lower() in {"отмена", "/cancel", "cancel"}:
        await state.clear()
        await message.answer("Настройка времени отменена.")
        return

    if not is_valid_time(text):
        await message.answer("Некорректное время. Используйте формат HH:MM, например 08:45.")
        return

    data = await state.get_data()
    slot_index = int(data.get("slot_index", 0))
    slots = await db.set_user_reminder_slot(message.from_user.id, slot_index, text)
    settings = await db.get_user_reminder_settings(message.from_user.id)
    await state.clear()
    await message.answer(
        format_reminder_settings(settings["enabled"], slots),
        reply_markup=reminders_settings_keyboard(settings["enabled"], slots),
    )


@router.message(F.text == "Мои слова")
async def menu_mywords(message: Message, db: Database, config: Config) -> None:
    await cmd_mywords(message, db, config)


@router.message(F.text == "Список слов")
async def legacy_menu_words(message: Message, db: Database, config: Config) -> None:
    await cmd_mywords(message, db, config)


@router.message(F.text == "Грамматика")
async def menu_grammar(message: Message, db: Database, config: Config) -> None:
    await cmd_grammar(message, db, config)


@router.message(F.text == "Выученные")
async def menu_learned(message: Message, db: Database, config: Config) -> None:
    await cmd_learned(message, db, config)


@router.message(F.text == "Статистика")
async def menu_stats(message: Message, db: Database, config: Config) -> None:
    await cmd_stats(message, db, config)


@router.message(F.text == "Промты")
async def menu_prompts(message: Message, db: Database, config: Config) -> None:
    await cmd_prompt(message, db, config)


@router.message(F.text == "Напоминания")
async def menu_reminders(message: Message, db: Database, config: Config) -> None:
    await cmd_reminders(message, db, config)


@router.message(F.text == "Админ")
async def menu_admin(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    if not await is_admin(message.from_user.id, db, config):
        return
    await message.answer(HELP_TEXT_ADMIN)
