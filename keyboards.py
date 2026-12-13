from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu():
    kb = InlineKeyboardBuilder()
    sections = [
        ("👤 Профиль", "profile"),
        ("💼 Карьера и работа", "work"),
        ("🕹️ Мини-игры", "games"),
        ("🎁 Ежедневный бонус", "daily"),
        ("📦 Сундук удачи", "chest"),
        ("🏦 Банк", "bank"),
        ("🚘 Автосалон", "cars"),
        ("🏠 Недвижимость", "realty"),
        ("🏢 Бизнес-империя", "business"),
        ("🚗 Мой гараж", "garage"),
        ("💼 Мои активы", "assets"),
        ("🛍️ Магазин", "shop"),
        ("🎒 Инвентарь", "inventory"),
        ("🏁 Гонки", "races"),
        ("⚔️ Арена", "battles"),
        ("🥷 Рискованные дела", "robbery"),
        ("🎰 Казино", "casino"),
        ("👥 Кланы", "clans"),
        ("🎯 Задания", "quests"),
        ("🏆 Рейтинг", "top"),
        ("💸 Переводы", "transfer"),
        ("⚙️ Настройки", "settings"),
    ]
    for label, callback in sections:
        kb.button(text=label, callback_data=callback)
    kb.adjust(2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 1)
    return kb.as_markup()


def back_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Главное меню", callback_data="main_menu")
    return kb.as_markup()
