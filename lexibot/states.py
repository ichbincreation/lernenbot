from aiogram.fsm.state import State, StatesGroup


class SpellingStates(StatesGroup):
    waiting_for_spelling = State()


class ReminderStates(StatesGroup):
    waiting_for_time = State()
