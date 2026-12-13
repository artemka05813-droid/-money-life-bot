from aiogram.utils.keyboard import InlineKeyboardBuilder


MENU_CATEGORIES = {
    "earning": ("💼 Заработок", [("💼 Работа", "work"), ("🕹️ Игры", "games"), ("🎁 Бонус", "daily"), ("📦 Сундук", "chest"), ("🎯 Задания", "quests")]),
    "assets": ("🏡 Имущество", [("🚘 Автосалон", "cars"), ("🏠 Недвижимость", "realty"), ("🏢 Бизнес", "business"), ("🚗 Гараж", "garage"), ("💼 Активы", "assets"), ("🏷 Авторынок", "market"), ("🔨 Аукцион", "auctions"), ("🏛 Торговая площадка", "trade_home")]),
    "shopping": ("🛍️ Покупки", [("🛍️ Магазин", "shop"), ("🎒 Инвентарь", "inventory")]),
    "more": ("✨ Ещё", [("❤️ Здоровье и развитие", "life"), ("🏁 Гонки", "races"), ("⚔️ Дуэли", "battles"), ("🥷 Криминал", "robbery"), ("🎰 Казино", "casino"), ("👥 Кланы", "clans"), ("🏆 Рейтинг", "top"), ("🎖 Достижения", "achievements"), ("💎 VIP-клуб", "vip"), ("💸 Переводы", "transfer"), ("⚙️ Настройки", "settings"), ("🏦 Банк", "bank")]),
}


def main_menu():
    kb = InlineKeyboardBuilder()
    for label, callback in [
        ("👤 Профиль", "profile"),
        ("💼 Заработок", "menu:earning"),
        ("🏡 Имущество", "menu:assets"),
        ("🛍️ Покупки", "menu:shopping"),
        ("🏦 Банк", "bank"),
        ("✨ Ещё", "menu:more"),
    ]:
        kb.button(text=label, callback_data=callback)
    kb.adjust(2, 2, 2)
    return kb.as_markup()


def category_menu(category):
    kb = InlineKeyboardBuilder()
    title, items = MENU_CATEGORIES[category]
    for label, callback in items:
        kb.button(text=label, callback_data=callback)
    kb.adjust(2)
    kb.button(text="⬅️ Главное меню", callback_data="main_menu")
    return kb.as_markup()


def back_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ В меню", callback_data="main_menu")
    return kb.as_markup()
