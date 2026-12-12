from aiogram.fsm.state import State, StatesGroup


class BroadcastStates(StatesGroup):
    """Состояния FSM для рассылки"""

    waiting_for_message = State()
    confirm = State()
    sending = State()


class UserTicketStates(StatesGroup):
    """Состояния пользовательского сценария создания обращения"""

    waiting_for_message = State()
