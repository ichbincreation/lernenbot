from __future__ import annotations

import html
from typing import Mapping


STATUS_LABELS = {
    -1: "🆕 не начато",
    1: "🟡 в процессе",
    2: "🟢 выучено",
}


FILTER_LABELS = {
    "all": "все слова",
    "new": "новые",
    "progress": "в процессе",
    "learned": "выученные",
}


def collapse_spaces(value: str) -> str:
    return " ".join(value.strip().split())


def spelling_matches(expected: str, actual: str) -> bool:
    return collapse_spaces(expected) == collapse_spaces(actual)


def article_badge(article: object, word: object) -> str:
    article_value = str(article or "").strip().lower()
    if not article_value:
        normalized_word = str(word or "").strip().lower()
        if normalized_word.startswith("die "):
            article_value = "die"
        elif normalized_word.startswith("der "):
            article_value = "der"
        elif normalized_word.startswith("das "):
            article_value = "das"

    mapping = {
        "der": "🔵 der",
        "die": "🔴 die",
        "das": "🟢 das",
        "plural": "🟡 plural",
    }
    return mapping.get(article_value, "")


def status_label(status: object) -> str:
    try:
        value = int(status)
    except (TypeError, ValueError):
        value = -1
    return STATUS_LABELS.get(value, "🆕 не начато")


def format_example_translation(word: Mapping[str, object], is_admin: bool = False) -> str:
    example = html.escape(str(word.get("example") or "Пример отсутствует."))
    example_translation_raw = str(word.get("example_translation") or "").strip()
    example_translation = html.escape(
        example_translation_raw or "Перевод примера пока не добавлен."
    )
    text = (
        "<b>Пример</b>\n"
        f"{example}\n\n"
        "<b>Перевод примера</b>\n"
        f"{example_translation}"
    )
    if is_admin and not example_translation_raw and word.get("id"):
        text += (
            "\n\n<b>Подсказка для админа:</b>\n"
            f"/word_edit {word['id']} example_translation ваш перевод"
        )
    return text


def format_word_card(word: Mapping[str, object], reminder: bool = False) -> str:
    mode_label = "Повторение" if word.get("delivery_mode") == "review" else "Новое слово"
    header = "🔔 Напоминание" if reminder else "📘 Карточка"
    grammar = html.escape(str(word.get("grammar") or "Нет данных"))
    grammar_preview = grammar[:350] + ("..." if len(grammar) > 350 else "")
    example = html.escape(str(word.get("example") or "Нет примера"))
    transcription = html.escape(str(word.get("transcription") or "—"))
    word_text = html.escape(str(word.get("word") or ""))
    translation = html.escape(str(word.get("translation") or ""))
    article = article_badge(word.get("article"), word.get("word"))

    lines = [
        f"<b>{header}</b>",
        f"<b>Режим:</b> {mode_label}",
        "",
        f"<b>Слово:</b> {word_text}",
    ]
    if article:
        lines.append(f"<b>Артикль:</b> {article}")
    lines.extend(
        [
            f"<b>Транскрипция:</b> {transcription}",
            f"<b>Перевод:</b> {translation}",
            "",
            "<b>Пример:</b>",
            example,
            "",
            "<b>Грамматика:</b>",
            grammar_preview,
        ]
    )
    return "\n".join(lines)


def format_full_grammar(
    word: Mapping[str, object],
    related_topics: list[Mapping[str, object]] | None = None,
) -> str:
    word_text = html.escape(str(word.get("word") or ""))
    grammar = html.escape(str(word.get("grammar") or "Нет отдельной грамматики для этого слова."))
    notes = html.escape(str(word.get("notes") or ""))

    text = f"<b>Грамматика для:</b> {word_text}\n\n{grammar}"
    if notes:
        text += f"\n\n<b>Заметка:</b>\n{notes}"
    if related_topics:
        text += "\n\n<b>Связанные темы</b>"
        for topic in related_topics:
            title = html.escape(str(topic.get("title") or ""))
            level = html.escape(str(topic.get("level") or "OTHER"))
            content = html.escape(str(topic.get("content") or ""))
            examples = [part for part in str(topic.get("examples") or "").splitlines() if part.strip()]
            tags = [part.strip() for part in str(topic.get("tags") or "").split(",") if part.strip()]
            text += f"\n\n<b>[{level}] {title}</b>\n{content}"
            if examples:
                text += "\n<b>Примеры:</b>\n" + "\n".join(html.escape(item) for item in examples)
            if tags:
                text += "\n<b>Теги:</b> " + ", ".join(html.escape(item) for item in tags)
    return text


def format_word_detail(word: Mapping[str, object], is_admin: bool = False) -> str:
    word_id = word.get("id")
    word_text = html.escape(str(word.get("word") or ""))
    article = article_badge(word.get("article"), word.get("word"))
    transcription = html.escape(str(word.get("transcription") or "—"))
    translation = html.escape(str(word.get("translation") or "—"))
    example = html.escape(str(word.get("example") or "Нет примера"))
    example_translation = html.escape(str(word.get("example_translation") or "Нет перевода примера"))
    grammar = html.escape(str(word.get("grammar") or "Нет грамматики"))
    notes = html.escape(str(word.get("notes") or ""))
    source = html.escape(str(word.get("source") or ""))
    status = status_label(word.get("status", -1))
    related_topics = [
        html.escape(str(item))
        for item in (word.get("related_grammar_titles") or [])
        if str(item).strip()
    ]

    lines = ["<b>Карточка слова</b>"]
    if word_id is not None:
        lines.append(f"<b>ID:</b> {word_id}")
    lines.append(f"<b>Статус:</b> {status}")
    lines.append(f"<b>Слово:</b> {word_text}")
    if article:
        lines.append(f"<b>Артикль:</b> {article}")
    lines.extend(
        [
            f"<b>Транскрипция:</b> {transcription}",
            f"<b>Перевод:</b> {translation}",
            "",
            "<b>Пример:</b>",
            example,
            "",
            "<b>Перевод примера:</b>",
            example_translation,
            "",
            "<b>Грамматика:</b>",
            grammar,
        ]
    )
    if notes:
        lines.extend(["", "<b>Заметки:</b>", notes])
    if related_topics:
        lines.extend(["", "<b>Связанные темы:</b>", *related_topics])
    if source:
        lines.extend(["", f"<b>Источник:</b> {source}"])
    if is_admin and word_id is not None:
        lines.extend(
            [
                "",
                "<b>Редактирование</b>",
                f"/word_edit {word_id} example_translation ваш перевод",
                f"/word_edit {word_id} grammar ваш грамматический блок",
            ]
        )
    return "\n".join(lines)


def format_user_words_page(
    items: list[Mapping[str, object]],
    filter_name: str,
    page: int,
    total_pages: int,
) -> str:
    filter_label = FILTER_LABELS.get(filter_name, "все слова")
    lines = [f"<b>Мои слова</b> | {filter_label} | страница {page}/{total_pages}", ""]
    if not items:
        lines.append("Список пока пуст.")
        return "\n".join(lines)

    for item in items:
        item_id = item.get("id")
        word_text = html.escape(str(item["word"]))
        article = article_badge(item.get("article"), item.get("word"))
        translation = html.escape(str(item["translation"]))
        transcription = html.escape(str(item.get("transcription") or "—"))
        lines.append(
            f"#{item_id} <b>{article + ' ' if article else ''}{word_text}</b>\n"
            f"{translation}\n"
            f"Транскрипция: {transcription}\n"
            f"Статус: {status_label(item.get('status'))}\n"
        )
    return "\n".join(lines).strip()


def format_grammar_page(
    items: list[Mapping[str, object]],
    page: int,
    total_pages: int,
    level: str = "ALL",
) -> str:
    level_label = "все уровни" if level == "ALL" else level
    lines = [
        f"<b>Грамматика</b> | {level_label} | страница {page}/{total_pages}",
        "",
    ]
    if not items:
        lines.append("В этом разделе пока нет тем.")
        return "\n".join(lines)

    for item in items:
        title = html.escape(str(item["title"]))
        item_level = html.escape(str(item.get("level") or "OTHER"))
        content = html.escape(str(item["content"]))
        preview = content[:220] + ("..." if len(content) > 220 else "")
        order_index = int(item.get("order_index") or 0)
        lines.append(f"• <b>#{order_index} [{item_level}] {title}</b>\n{preview}\n")
    lines.append("Откройте тему кнопкой ниже, чтобы прочитать ее полностью.")
    return "\n".join(lines).strip()


def format_grammar_overview(counts: Mapping[str, int]) -> str:
    return (
        "<b>Разделы грамматики</b>\n\n"
        f"A1: <b>{counts.get('A1', 0)}</b>\n"
        f"A2: <b>{counts.get('A2', 0)}</b>\n"
        f"B1: <b>{counts.get('B1', 0)}</b>\n"
        f"B2: <b>{counts.get('B2', 0)}</b>\n"
        f"Прочее: <b>{counts.get('OTHER', 0)}</b>\n\n"
        "Выберите уровень кнопками ниже."
    )


def format_grammar_topic_detail(topic: Mapping[str, object]) -> str:
    title = html.escape(str(topic.get("title") or "Без названия"))
    level = html.escape(str(topic.get("level") or "OTHER"))
    content = html.escape(str(topic.get("content") or "Описание пока не добавлено."))
    examples = [item for item in str(topic.get("examples") or "").splitlines() if item.strip()]
    tags = [item.strip() for item in str(topic.get("tags") or "").split(",") if item.strip()]
    order_index = int(topic.get("order_index") or 0)

    lines = [
        f"<b>Грамматика</b> | {level}",
        f"<b>Порядок:</b> {order_index}",
        f"<b>Тема:</b> {title}",
        "",
        content,
    ]
    if examples:
        lines.extend(
            [
                "",
                "<b>Примеры</b>",
                *[html.escape(item) for item in examples],
            ]
        )
    if tags:
        lines.extend(
            [
                "",
                "<b>Теги:</b>",
                ", ".join(html.escape(item) for item in tags),
            ]
        )
    return "\n".join(lines)


def format_stats(stats: Mapping[str, object]) -> str:
    reminders = "включены" if stats["reminders_enabled"] else "выключены"
    reminder_slots = [str(slot) for slot in stats.get("reminder_slots", []) if str(slot).strip()]
    reminder_line = ", ".join(reminder_slots) if reminder_slots else "не заданы"
    return (
        "<b>Статистика</b>\n\n"
        f"Всего слов в базе: <b>{stats['total_words']}</b>\n"
        f"Тем по грамматике: <b>{stats['total_grammar']}</b>\n"
        f"Не начато: <b>{stats['not_started']}</b>\n"
        f"В процессе: <b>{stats['in_progress']}</b>\n"
        f"Выучено: <b>{stats['learned']}</b>\n"
        f"На сегодня выполнено карточек: <b>{stats['daily_actions']}</b>\n"
        f"Напоминания: <b>{reminders}</b>\n"
        f"Время напоминаний: <b>{html.escape(reminder_line)}</b>"
    )
