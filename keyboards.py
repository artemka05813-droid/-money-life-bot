from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu():
    kb = InlineKeyboardBuilder()
    buttons = [
        ("👤 Профиль", "profile"),
        ("💼 Работа", "work"),
        ("🏦 Банк", "bank"),
        ("🎁 Бонус", "daily"),
        ("🏢 Бизнес", "business"),
        ("🏠 Недвижимость", "realty"),
        ("🚘 Автосалон", "cars"),
        ("🚗 Мой гараж", "garage"),
        ("🛍️ Магазин", "shop"),
        ("🎒 Инвентарь", "inventory"),
        ("💼 Мои активы", "assets"),
        ("⚔️ Битвы", "battles"),
        ("🥷 Ограбления", "robbery"),
        ("🎰 Казино", "casino"),
        ("🏎️ Гонки", "races"),
        ("👥 Кланы", "clans"),
        ("🏆 Рейтинг", "top"),
        ("🎯 Задания", "quests"),
        ("💸 Перевод игроку", "transfer"),
        ("⚙️ Настройки", "settings"),
    ]
    for label, callback in buttons:
        kb.button(text=label, callback_data=callback)
    kb.adjust(2, 2, 2, 2, 2, 2, 2, 2, 2, 2)
    return kb.as_markup()


def back_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Главное меню", callback_data="main_menu")
    return kb.as_markup()
