from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)


def main_menu_keyboard(is_admin: bool = False) -> ReplyKeyboardMarkup:
    keyboard = [
        [
            KeyboardButton(text="Учить слова"),
            KeyboardButton(text="Мои слова"),
        ],
        [
            KeyboardButton(text="Выученные"),
            KeyboardButton(text="Грамматика"),
        ],
        [
            KeyboardButton(text="Статистика"),
            KeyboardButton(text="Напоминания"),
        ],
    ]

    if is_admin:
        keyboard.append(
            [
                KeyboardButton(text="Промты"),
                KeyboardButton(text="Админ"),
            ]
        )

    return ReplyKeyboardMarkup(keyboard=keyboard, resize_keyboard=True)


def word_actions_keyboard(word_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✍️ Проверить написание",
                    callback_data=f"word:write:{word_id}",
                ),
                InlineKeyboardButton(
                    text="📝 Перевод примера",
                    callback_data=f"word:example:{word_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="📚 Грамматика",
                    callback_data=f"word:grammar:{word_id}",
                ),
                InlineKeyboardButton(
                    text="✅ Уже знаю",
                    callback_data=f"word:known:{word_id}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🕒 Повторить позже",
                    callback_data=f"word:later:{word_id}",
                ),
                InlineKeyboardButton(
                    text="➡️ Следующее слово",
                    callback_data=f"word:next:{word_id}",
                ),
            ],
        ]
    )


def spelling_keyboard(word_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🙈 Показать ответ",
                    callback_data=f"spell:reveal:{word_id}",
                ),
                InlineKeyboardButton(
                    text="⏭️ Пропустить",
                    callback_data=f"spell:skip:{word_id}",
                ),
            ]
        ]
    )


def word_grammar_keyboard(word_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ Назад к карточке",
                    callback_data=f"word:card:{word_id}",
                )
            ]
        ]
    )


def reminders_settings_keyboard(enabled: bool, slots: list[str]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                text="Выключить все" if enabled else "Включить напоминания",
                callback_data="reminders:off" if enabled else "reminders:on",
            )
        ]
    ]

    for index, slot in enumerate(slots, start=1):
        label = slot or "не задано"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"⏰ {index}: {label}",
                    callback_data=f"reminders:edit:{index}",
                ),
                InlineKeyboardButton(
                    text="🗑 Очистить",
                    callback_data=f"reminders:clear:{index}",
                ),
            ]
        )

    rows.append(
        [
            InlineKeyboardButton(
                text="↺ Сбросить на стандартные",
                callback_data="reminders:reset",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def grammar_keyboard(level: str, page: int, total_pages: int) -> InlineKeyboardMarkup:
    level_row = [
        InlineKeyboardButton(text="Все", callback_data="grammar:ALL:1"),
        InlineKeyboardButton(text="A1", callback_data="grammar:A1:1"),
        InlineKeyboardButton(text="A2", callback_data="grammar:A2:1"),
        InlineKeyboardButton(text="B1", callback_data="grammar:B1:1"),
        InlineKeyboardButton(text="B2", callback_data="grammar:B2:1"),
    ]
    rows = [level_row]

    nav_row: list[InlineKeyboardButton] = []
    if page > 1:
        nav_row.append(
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data=f"grammar:{level}:{page - 1}",
            )
        )
    if page < total_pages:
        nav_row.append(
            InlineKeyboardButton(
                text="Вперед ➡️",
                callback_data=f"grammar:{level}:{page + 1}",
            )
        )
    if nav_row:
        rows.append(nav_row)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def grammar_topic_keyboard(
    level: str,
    page: int,
    total_pages: int,
    items: list[dict],
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="Все", callback_data="grammar:ALL:1"),
            InlineKeyboardButton(text="A1", callback_data="grammar:A1:1"),
            InlineKeyboardButton(text="A2", callback_data="grammar:A2:1"),
            InlineKeyboardButton(text="B1", callback_data="grammar:B1:1"),
            InlineKeyboardButton(text="B2", callback_data="grammar:B2:1"),
        ]
    ]

    for item in items:
        title = str(item.get("title") or "Тема")
        if len(title) > 28:
            title = title[:25] + "..."
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"#{item['order_index']} {title}",
                    callback_data=f"grammardetail:{level}:{page}:{item['id']}",
                )
            ]
        )

    nav_row: list[InlineKeyboardButton] = []
    if page > 1:
        nav_row.append(
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data=f"grammar:{level}:{page - 1}",
            )
        )
    if page < total_pages:
        nav_row.append(
            InlineKeyboardButton(
                text="Вперед ➡️",
                callback_data=f"grammar:{level}:{page + 1}",
            )
        )
    if nav_row:
        rows.append(nav_row)

    return InlineKeyboardMarkup(inline_keyboard=rows)


def my_words_keyboard(
    filter_name: str,
    page: int,
    total_pages: int,
    items: list[dict],
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(text="Все", callback_data="mywords:all:1"),
            InlineKeyboardButton(text="Новые", callback_data="mywords:new:1"),
            InlineKeyboardButton(text="В процессе", callback_data="mywords:progress:1"),
            InlineKeyboardButton(text="Выученные", callback_data="mywords:learned:1"),
        ]
    ]

    for item in items:
        label = str(item["word"])
        if len(label) > 22:
            label = label[:19] + "..."
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"#{item['id']} {label}",
                    callback_data=f"wordinfo:{filter_name}:{page}:{item['id']}",
                )
            ]
        )

    nav_row: list[InlineKeyboardButton] = []
    if page > 1:
        nav_row.append(
            InlineKeyboardButton(
                text="⬅️ Назад",
                callback_data=f"mywords:{filter_name}:{page - 1}",
            )
        )
    if page < total_pages:
        nav_row.append(
            InlineKeyboardButton(
                text="Вперед ➡️",
                callback_data=f"mywords:{filter_name}:{page + 1}",
            )
        )
    if nav_row:
        rows.append(nav_row)

    return InlineKeyboardMarkup(inline_keyboard=rows)


def word_detail_keyboard(filter_name: str, page: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ К списку",
                    callback_data=f"mywords:{filter_name}:{page}",
                )
            ]
        ]
    )


def grammar_detail_keyboard(level: str, page: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="⬅️ К списку",
                    callback_data=f"grammar:{level}:{page}",
                )
            ]
        ]
    )
