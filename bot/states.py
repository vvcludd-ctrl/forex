from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class Scan(StatesGroup):
    typing = State()


class Alert(StatesGroup):
    price = State()


class AI(StatesGroup):
    asking = State()


class Tool(StatesGroup):
    possize = State()
    pip = State()
    corr = State()
