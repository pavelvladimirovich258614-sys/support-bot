from aiogram.fsm.state import State, StatesGroup


class BroadcastStates(StatesGroup):
    """Состояния FSM для рассылки"""
    waiting_for_message = State()  # Ожидание сообщения от админа
    confirm = State()  # Подтверждение рассылки
