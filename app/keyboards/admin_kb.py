from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def get_admin_menu() -> InlineKeyboardMarkup:
    """Главное меню админ-панели"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="admin_stats")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="🗑 Закрыть ВСЕ тикеты", callback_data="admin_close_all_tickets")],
        [InlineKeyboardButton(text="↩️ Закрыть", callback_data="admin_close")],
    ])
    return keyboard


def get_broadcast_confirm_menu() -> InlineKeyboardMarkup:
    """Меню подтверждения рассылки"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Подтвердить", callback_data="broadcast_confirm"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="broadcast_cancel"),
        ],
    ])
    return keyboard


def get_close_all_tickets_confirm_menu() -> InlineKeyboardMarkup:
    """Меню подтверждения массового закрытия тикетов"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Да, закрыть", callback_data="close_all_tickets_confirm"),
            InlineKeyboardButton(text="❌ Отмена", callback_data="close_all_tickets_cancel"),
        ],
    ])
    return keyboard


def get_back_to_admin_menu() -> InlineKeyboardMarkup:
    """Кнопка возврата в админ-меню"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="↩️ Назад в меню", callback_data="admin_menu")],
    ])
    return keyboard


def get_close_ticket_button(ticket_id: int) -> InlineKeyboardMarkup:
    """Кнопка для закрытия тикета"""
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"🔒 Закрыть тикет #{ticket_id}", callback_data=f"close_ticket_{ticket_id}")],
    ])
    return keyboard
