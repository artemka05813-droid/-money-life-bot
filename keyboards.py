from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu():
    kb = InlineKeyboardBuilder()
    sections = [
        ("👤 Профиль", "profile"),
        ("💼 Работа", "work"),
        ("🕹️ Игры", "games"),
        ("🎁 Бонус", "daily"),
        ("📦 Сундук", "chest"),
        ("🏦 Банк", "bank"),
        ("🚘 Авто", "cars"),
        ("🏠 Дома", "realty"),
        ("🏢 Бизнес", "business"),
        ("🚗 Гараж", "garage"),
        ("💼 Активы", "assets"),
        ("🛍️ Магазин", "shop"),
        ("🎒 Вещи", "inventory"),
        ("🏁 Гонки", "races"),
        ("⚔️ Арена", "battles"),
        ("🥷 Криминал", "robbery"),
        ("🎰 Казино", "casino"),
        ("👥 Кланы", "clans"),
        ("🎯 Задания", "quests"),
        ("🏆 Рейтинг", "top"),
        ("💸 Перевод", "transfer"),
        ("⚙️ Настройки", "settings"),
    ]
    for label, callback in sections:
        kb.button(text=label, callback_data=callback)
    kb.adjust(3, 3, 3, 3, 3, 3, 3, 1)
    return kb.as_markup()


def back_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ В меню", callback_data="main_menu")
    return kb.as_markup()
