
import asyncio
import time
from datetime import date
from html import escape

import aiosqlite

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import (
    BOT_TOKEN,
    GAME_NAME,
    CURRENCY,
    WORK_COOLDOWN,
    MIN_WORK_REWARD,
    MAX_WORK_REWARD,
)

from database import Database
from keyboards import main_menu


db = Database()
dp = Dispatcher()


@dp.message(CommandStart())
async def start(message: Message):
    user = message.from_user

    await db.register(
        user.id,
        user.username,
        user.first_name
    )

    await message.answer(
        f"🌆 <b>{GAME_NAME}</b>\n\n"
        f"Добро пожаловать в мир больших денег!\n\n"
        f"💰 Твоя карьера начинается прямо сейчас.\n"
        f"🏙️ Покупай бизнесы, машины и недвижимость.\n"
        f"⚔️ Сражайся с другими игроками!\n\n"
        f"Выбирай действие:",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "main_menu")
async def menu(callback: CallbackQuery):
    await callback.message.edit_text(
        f"🌆 <b>{GAME_NAME}</b>\n\n"
        f"Главное игровое меню:",
        reply_markup=main_menu()
    )
    await callback.answer()


@dp.callback_query(F.data == "profile")
async def profile(callback: CallbackQuery):
    player = await db.get_player(callback.from_user.id)

    if not player:
        await callback.answer("Сначала нажми /start", show_alert=True)
        return

    name = escape(player["name"])

    text = (
        f"👤 <b>ПРОФИЛЬ ИГРОКА</b>\n\n"
        f"Имя: {name}\n"
        f"🆔 ID: <code>{player['user_id']}</code>\n\n"
        f"💵 Наличные: {player['cash']:,} {CURRENCY}\n"
        f"🏦 В банке: {player['bank']:,} {CURRENCY}\n"
        f"⭐ Уровень: {player['level']}\n"
        f"✨ Опыт: {player['xp']}\n"
        f"❤️ Здоровье: {player['health']}/100\n"
        f"⚡ Энергия: {player['energy']}/100\n"
        f"💪 Сила: {player['strength']}\n"
        f"🛡 Защита: {player['defense']}\n"
        f"🏅 Репутация: {player['reputation']}"
    )

    await callback.message.edit_text(
        text,
        reply_markup=main_menu()
    )
    await callback.answer()


@dp.callback_query(F.data == "work")
async def work(callback: CallbackQuery):
    user_id = callback.from_user.id
    now = time.time()

    async with aiosqlite.connect(db.path) as conn:
        cursor = await conn.execute(
            "SELECT last_work FROM players WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

        if not row:
            await callback.answer("Сначала нажми /start", show_alert=True)
            return

        last_work = row[0] or 0
        remaining = int(WORK_COOLDOWN - (now - last_work))

        if remaining > 0:
            await callback.answer(
                f"⏳ Подожди ещё {remaining} сек.",
                show_alert=True
            )
            return

        import random

        reward = random.randint(
            MIN_WORK_REWARD,
            MAX_WORK_REWARD
        )

        await conn.execute("""
            UPDATE players
            SET cash = cash + ?, last_work = ?
            WHERE user_id = ?
        """, (reward, now, user_id))

        await conn.commit()

    await db.add_xp(user_id, 10)

    await callback.message.edit_text(
        f"💼 <b>РАБОЧАЯ СМЕНА ЗАВЕРШЕНА!</b>\n\n"
        f"Ты хорошо поработал!\n\n"
        f"💰 Заработок: +{reward:,} {CURRENCY}\n"
        f"✨ Опыт: +10 XP\n\n"
        f"Возвращайся через минуту!",
        reply_markup=main_menu()
    )

    await callback.answer("Деньги заработаны!")


@dp.callback_query(F.data == "daily")
async def daily(callback: CallbackQuery):
    user_id = callback.from_user.id
    today = date.today().isoformat()
    reward = 500

    async with aiosqlite.connect(db.path) as conn:
        cursor = await conn.execute(
            "SELECT last_daily FROM players WHERE user_id = ?",
            (user_id,)
        )
        row = await cursor.fetchone()

        if not row:
            await callback.answer("Сначала нажми /start", show_alert=True)
            return

        if row[0] == today:
            await callback.answer(
                "🎁 Ты уже забрал сегодняшний бонус!",
                show_alert=True
            )
            return

        await conn.execute("""
            UPDATE players
            SET cash = cash + ?, last_daily = ?
            WHERE user_id = ?
        """, (reward, today, user_id))

        await conn.commit()

    await callback.message.edit_text(
        f"🎁 <b>ЕЖЕДНЕВНЫЙ БОНУС!</b>\n\n"
        f"Ты получил:\n"
        f"💰 +{reward:,} {CURRENCY}\n\n"
        f"Возвращайся завтра за новым подарком!",
        reply_markup=main_menu()
    )

    await callback.answer("Бонус получен!")


@dp.callback_query()
async def other_sections(callback: CallbackQuery):
    sections = {
        "bank": "🏦 Банк",
        "business": "🏢 Бизнес",
        "cars": "🚘 Автомобили",
        "realty": "🏠 Недвижимость",
        "shop": "🛍️ Магазин",
        "inventory": "🎒 Инвентарь",
        "battles": "⚔️ Битвы",
        "robbery": "🥷 Ограбления",
        "casino": "🎰 Казино",
        "races": "🏎️ Гонки",
        "clans": "👥 Кланы",
        "top": "🏆 Рейтинг",
        "quests": "🎯 Задания",
        "settings": "⚙️ Настройки",
    }

    name = sections.get(callback.data)

    if name:
        await callback.answer(
            f"{name}: система готовится к запуску!",
            show_alert=True
        )
    else:
        await callback.answer("Неизвестная команда.")


async def main():
    if not BOT_TOKEN:
        raise RuntimeError(
            "Не указан BOT_TOKEN. Добавь его в переменные окружения."
        )

    await db.init()

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(
            parse_mode=ParseMode.HTML
        )
    )

    print(f"{GAME_NAME} запускается...")

    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
