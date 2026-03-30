from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from lexibot.config import Config
from lexibot.database import Database
from lexibot.handlers.common import is_admin, register_user, split_text
from lexibot.keyboards import spelling_keyboard, word_actions_keyboard, word_grammar_keyboard
from lexibot.services.learning import (
    format_full_grammar,
    format_word_card,
    spelling_matches,
)
from lexibot.states import SpellingStates


router = Router()


async def show_next_word_message(message: Message, db: Database, user_id: int) -> None:
    word = await db.select_next_word(user_id)
    if word is None:
        await message.answer(
            "Сейчас нет новых или запланированных слов. Загрузите контент или вернитесь позже."
        )
        return

    await message.answer(
        format_word_card(word),
        reply_markup=word_actions_keyboard(int(word["id"])),
    )


async def rotate_card(query: CallbackQuery, db: Database, user_id: int, prefix: str | None = None) -> None:
    word = await db.select_next_word(user_id)
    if word is None:
        text = "Сейчас нет новых или запланированных слов. Вернитесь позже."
        if prefix:
            text = prefix + "\n\n" + text
        await query.message.edit_text(text)
        return

    text = format_word_card(word)
    if prefix:
        text = prefix + "\n\n" + text
    await query.message.edit_text(
        text,
        reply_markup=word_actions_keyboard(int(word["id"])),
    )


@router.message(Command("learn"))
async def cmd_learn(message: Message, db: Database, config: Config) -> None:
    await register_user(message, db, config)
    await show_next_word_message(message, db, message.from_user.id)


@router.message(F.text == "Учить слова")
async def menu_learn(message: Message, db: Database, config: Config) -> None:
    await cmd_learn(message, db, config)


@router.callback_query(F.data.startswith("word:next:"))
async def cb_next_word(query: CallbackQuery, db: Database, state: FSMContext) -> None:
    await state.clear()
    await rotate_card(query, db, query.from_user.id)
    await query.answer()


@router.callback_query(F.data.startswith("word:example:"))
async def cb_word_example(query: CallbackQuery, db: Database, config: Config) -> None:
    word_id = int(query.data.split(":")[-1])
    word = await db.get_word(word_id)
    if word is None:
        await query.answer("Слово не найдено", show_alert=True)
        return

    example_translation = str(word["example_translation"] or "").strip()
    if example_translation:
        await query.answer(example_translation[:190], show_alert=True)
        return

    admin_mode = await is_admin(query.from_user.id, db, config)
    text = "Перевод примера пока не добавлен."
    if admin_mode:
        text += f"\nПодсказка: /word_edit {word_id} example_translation ваш перевод"
    await query.answer(text[:190], show_alert=True)


@router.callback_query(F.data.startswith("word:grammar:"))
async def cb_word_grammar(query: CallbackQuery, db: Database) -> None:
    word_id = int(query.data.split(":")[-1])
    word = await db.get_word(word_id)
    if word is None:
        await query.answer("Слово не найдено", show_alert=True)
        return

    related_topics = await db.get_related_grammar_topics_for_word(word_id)
    text = format_full_grammar(word, related_topics)
    if len(text) <= 3900:
        await query.message.edit_text(
            text,
            reply_markup=word_grammar_keyboard(word_id),
        )
        await query.answer()
        return

    for chunk in split_text(text, max_length=3500):
        await query.message.answer(chunk)
    await query.answer()


@router.callback_query(F.data.startswith("word:card:"))
async def cb_word_card(query: CallbackQuery, db: Database) -> None:
    word_id = int(query.data.split(":")[-1])
    word = await db.get_word(word_id)
    if word is None:
        await query.answer("Слово не найдено", show_alert=True)
        return

    await query.message.edit_text(
        format_word_card(word),
        reply_markup=word_actions_keyboard(word_id),
    )
    await query.answer()


@router.callback_query(F.data.startswith("word:known:"))
async def cb_word_known(query: CallbackQuery, db: Database) -> None:
    word_id = int(query.data.split(":")[-1])
    await db.mark_known(query.from_user.id, word_id)
    await rotate_card(query, db, query.from_user.id, prefix="✅ Слово отмечено как знакомое.")
    await query.answer("Отмечено")


@router.callback_query(F.data.startswith("word:later:"))
async def cb_word_later(query: CallbackQuery, db: Database) -> None:
    word_id = int(query.data.split(":")[-1])
    await db.mark_later(query.from_user.id, word_id)
    await rotate_card(query, db, query.from_user.id, prefix="🕒 Карточка отложена.")
    await query.answer("Отложено")


@router.callback_query(F.data.startswith("word:write:"))
async def cb_word_write(query: CallbackQuery, db: Database, state: FSMContext) -> None:
    word_id = int(query.data.split(":")[-1])
    word = await db.get_word(word_id)
    if word is None:
        await query.answer("Слово не найдено", show_alert=True)
        return

    await state.set_state(SpellingStates.waiting_for_spelling)
    await state.update_data(word_id=word_id)
    await query.message.answer(
        "Напишите слово точно как в базе.\n\n"
        f"<b>Перевод:</b> {word['translation']}\n"
        f"<b>Подсказка:</b> {word['example'] or 'Примера пока нет.'}",
        reply_markup=spelling_keyboard(word_id),
    )
    await query.answer()


@router.message(SpellingStates.waiting_for_spelling)
async def spelling_answer(message: Message, db: Database, state: FSMContext) -> None:
    data = await state.get_data()
    word_id = int(data["word_id"])
    word = await db.get_word(word_id)
    if word is None:
        await state.clear()
        await message.answer("Слово не найдено.")
        return

    expected = str(word["word"])
    actual = message.text or ""

    if spelling_matches(expected, actual):
        next_repeat = await db.mark_correct(message.from_user.id, word_id)
        await state.clear()
        await message.answer(
            "Верно.\n"
            f"Следующее повторение после: <b>{next_repeat:%Y-%m-%d %H:%M UTC}</b>"
        )
        await show_next_word_message(message, db, message.from_user.id)
        return

    next_repeat = await db.mark_wrong(message.from_user.id, word_id)
    await message.answer(
        "Пока не совпало.\n"
        f"<b>Правильный ответ:</b> {expected}\n"
        f"Повторение вернется после: <b>{next_repeat:%Y-%m-%d %H:%M UTC}</b>\n\n"
        "Можно попробовать следующее слово или снова вызвать /learn."
    )
    await state.clear()


@router.callback_query(F.data.startswith("spell:reveal:"))
async def cb_spell_reveal(query: CallbackQuery, db: Database, state: FSMContext) -> None:
    word_id = int(query.data.split(":")[-1])
    word = await db.get_word(word_id)
    if word is None:
        await query.answer("Слово не найдено", show_alert=True)
        return
    await db.mark_later(query.from_user.id, word_id)
    await state.clear()
    await query.message.answer(f"<b>Ответ:</b> {word['word']}")
    await query.answer()


@router.callback_query(F.data.startswith("spell:skip:"))
async def cb_spell_skip(query: CallbackQuery, db: Database, state: FSMContext) -> None:
    word_id = int(query.data.split(":")[-1])
    await db.mark_later(query.from_user.id, word_id)
    await state.clear()
    await query.message.answer("Карточка пропущена. Вернется позже.")
    await query.answer("Пропущено")
