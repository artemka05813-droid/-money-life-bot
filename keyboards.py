
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu():
    kb = InlineKeyboardBuilder()

    buttons = [
        ("👤 Профиль", "profile"),
        ("💼 Работа", "work"),
        ("🏦 Банк", "bank"),
        ("🏢 Бизнес", "business"),
        ("🚘 Автомобили", "cars"),
        ("🏠 Недвижимость", "realty"),
        ("🛍️ Магазин", "shop"),
        ("🎒 Инвентарь", "inventory"),
        ("⚔️ Битвы", "battles"),
        ("🥷 Ограбления", "robbery"),
        ("🎰 Казино", "casino"),
        ("🏎️ Гонки", "races"),
        ("👥 Кланы", "clans"),
        ("🏆 Рейтинг", "top"),
        ("🎯 Задания", "quests"),
        ("🎁 Бонус", "daily"),
    ]

    for text, callback in buttons:
        kb.button(text=text, callback_data=callback)

    kb.adjust(2, 2, 2, 2, 2, 2, 2, 2)

    kb.button(text="⚙️ Настройки", callback_data="settings")
    kb.adjust(2, 2, 2, 2, 2, 2, 2, 2, 1)

    return kb.as_markup()


def back_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Главное меню", callback_data="main_menu")
    return kb.as_markup()
