"""Custom-emoji IDs supplied by the owner and their confirmed button mapping."""

from aiogram.enums import ButtonStyle
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

# Keep this tuple in the exact order the owner provided. The owner approved
# the semantic mapping below: new ticket, FAQ, ticket history, back, stats,
# broadcast, destructive/cancel, confirm.
CUSTOM_EMOJI_IDS: tuple[str, ...] = (
    "5372917041193828849",
    "5382026293166489702",
    "5289650686319929628",
    "5355051922862653659",
    "5206318837489743801",
    "5289722755871162900",
    "5337037846475720165",
    "5382224089295365367",
)

CUSTOM_EMOJI_BY_ACTION: dict[str, str] = {
    "new_ticket": CUSTOM_EMOJI_IDS[0],
    "faq": CUSTOM_EMOJI_IDS[1],
    "my_tickets": CUSTOM_EMOJI_IDS[2],
    "back": CUSTOM_EMOJI_IDS[3],
    "statistics": CUSTOM_EMOJI_IDS[4],
    "broadcast": CUSTOM_EMOJI_IDS[5],
    "danger": CUSTOM_EMOJI_IDS[6],
    "confirm": CUSTOM_EMOJI_IDS[7],
}


def action_button(
    *,
    text: str,
    callback_data: str,
    style: ButtonStyle | None = None,
    emoji: str | None = None,
) -> InlineKeyboardButton:
    """Build an action button with its mapped custom icon and optional style."""
    values: dict[str, object] = {
        "text": text,
        "callback_data": callback_data,
    }
    if style is not None:
        values["style"] = style
    if emoji is not None:
        values["icon_custom_emoji_id"] = CUSTOM_EMOJI_BY_ACTION[emoji]
    return InlineKeyboardButton(**values)


def get_emoji_preview_markup() -> InlineKeyboardMarkup:
    """Display all eight icons in supplied order for a real Telegram review."""
    buttons = [
        InlineKeyboardButton(
            text=f"{index}",
            callback_data=f"emoji_preview:{index}",
            icon_custom_emoji_id=emoji_id,
        )
        for index, emoji_id in enumerate(CUSTOM_EMOJI_IDS, start=1)
    ]
    return InlineKeyboardMarkup(
        inline_keyboard=[buttons[index : index + 2] for index in range(0, len(buttons), 2)]
    )
