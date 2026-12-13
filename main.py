import asyncio
import time
import random
from datetime import date
from html import escape

import aiosqlite
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, CallbackQuery
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.utils.keyboard import InlineKeyboardBuilder

from config import BOT_TOKEN, GAME_NAME, CURRENCY, WORK_COOLDOWN, MIN_WORK_REWARD, MAX_WORK_REWARD
from database import Database
from keyboards import main_menu

db = Database()
dp = Dispatcher(storage=MemoryStorage())

BUSINESSES = [
    ("shop", "🛒 Продуктовый магазин", 5000, 500),
    ("cafe", "☕ Кофейня", 15000, 1500),
    ("gas", "⛽ Заправка", 50000, 5000),
]
CARS = [
    ("lada", "🚗 Lada Granta", 25000),
    ("bmw", "🏎 BMW M3", 180000),
    ("lambo", "🏁 Lamborghini", 1500000),
]
PROPERTIES = [
    ("room", "🏠 Комната", 40000, 500),
    ("flat", "🏢 Квартира", 150000, 2000),
    ("house", "🏡 Дом", 600000, 8000),
]
SHOP_ITEMS = [
    ("phone", "📱 Смартфон", 3000),
    ("watch", "⌚ Часы", 7000),
    ("laptop", "💻 Ноутбук", 20000),
]

class AmountState(StatesGroup):
    waiting = State()

def menu_kb():
    return main_menu()

def simple_kb(rows):
    kb = InlineKeyboardBuilder()
    for label, data in rows:
        kb.button(text=label, callback_data=data)
    kb.adjust(1)
    kb.button(text="⬅️ Главное меню", callback_data="main_menu")
    return kb.as_markup()

def money(value):
    return f"{int(value):,}".replace(",", " ") + f" {CURRENCY}"

async def show(callback: CallbackQuery, text: str, rows=None):
    await callback.message.edit_text(text, reply_markup=simple_kb(rows or []))
    await callback.answer()

@dp.message(CommandStart())
async def start(message: Message, state: FSMContext):
    await state.clear()
    user = message.from_user
    await db.register(user.id, user.username, user.first_name or "Игрок")
    await message.answer(
        f"🌆 <b>{GAME_NAME}</b>\n\nДобро пожаловать в мир больших денег!\n"
        "💰 Работай, развивай бизнес, покупай транспорт и недвижимость.\n\nВыбирай действие:",
        reply_markup=menu_kb()
    )

@dp.callback_query(F.data == "main_menu")
async def main_menu_handler(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(f"🌆 <b>{GAME_NAME}</b>\n\nГлавное игровое меню:", reply_markup=menu_kb())
    await callback.answer()

@dp.callback_query(F.data == "profile")
async def profile(callback: CallbackQuery):
    p = await db.get_player(callback.from_user.id)
    if not p:
        await callback.answer("Сначала нажми /start", show_alert=True); return
    name = escape(p["name"])
    text = (f"👤 <b>ПРОФИЛЬ ИГРОКА</b>\n\nИмя: {name}\n🆔 ID: <code>{p['user_id']}</code>\n\n"
            f"💵 Наличные: {money(p['cash'])}\n🏦 В банке: {money(p['bank'])}\n"
            f"⭐ Уровень: {p['level']}\n✨ Опыт: {p['xp']}\n❤️ Здоровье: {p['health']}/100\n"
            f"⚡ Энергия: {p['energy']}/100\n💪 Сила: {p['strength']}\n🛡 Защита: {p['defense']}\n🏅 Репутация: {p['reputation']}")
    await callback.message.edit_text(text, reply_markup=menu_kb()); await callback.answer()

@dp.callback_query(F.data == "work")
async def work(callback: CallbackQuery):
    uid, now = callback.from_user.id, time.time()
    async with aiosqlite.connect(db.path) as conn:
        cur = await conn.execute("SELECT last_work FROM players WHERE user_id=?", (uid,))
        row = await cur.fetchone()
        if not row:
            await callback.answer("Сначала нажми /start", show_alert=True); return
        remaining = int(WORK_COOLDOWN - (now - (row[0] or 0)))
        if remaining > 0:
            await callback.answer(f"⏳ Подожди ещё {remaining} сек.", show_alert=True); return
        reward = random.randint(MIN_WORK_REWARD, MAX_WORK_REWARD)
        await conn.execute("UPDATE players SET cash=cash+?, last_work=? WHERE user_id=?", (reward, now, uid))
        await conn.commit()
    await db.add_xp(uid, 10)
    await callback.message.edit_text(f"💼 <b>СМЕНА ЗАВЕРШЕНА!</b>\n\n💰 Заработок: +{money(reward)}\n✨ Опыт: +10 XP", reply_markup=menu_kb())
    await callback.answer("Деньги заработаны!")

@dp.callback_query(F.data == "daily")
async def daily(callback: CallbackQuery):
    uid, today, reward = callback.from_user.id, date.today().isoformat(), 500
    async with aiosqlite.connect(db.path) as conn:
        cur = await conn.execute("SELECT last_daily FROM players WHERE user_id=?", (uid,))
        row = await cur.fetchone()
        if not row:
            await callback.answer("Сначала нажми /start", show_alert=True); return
        if row[0] == today:
            await callback.answer("🎁 Ты уже забрал сегодняшний бонус!", show_alert=True); return
        await conn.execute("UPDATE players SET cash=cash+?, last_daily=? WHERE user_id=?", (reward, today, uid))
        await conn.commit()
    await callback.message.edit_text(f"🎁 <b>ЕЖЕДНЕВНЫЙ БОНУС</b>\n\nПолучено: +{money(reward)}", reply_markup=menu_kb())
    await callback.answer("Бонус получен!")

@dp.callback_query(F.data == "bank")
async def bank(callback: CallbackQuery):
    p = await db.get_player(callback.from_user.id)
    if not p:
        await callback.answer("Сначала нажми /start", show_alert=True); return
    await show(callback, f"🏦 <b>БАНК MONEY LIFE</b>\n\n💵 Наличные: {money(p['cash'])}\n🏦 На счёте: {money(p['bank'])}\n\nВыбери операцию:", [
        ("➕ Положить 1 000 ₽", "deposit:1000"), ("➕ Положить 5 000 ₽", "deposit:5000"),
        ("➖ Снять 1 000 ₽", "withdraw:1000"), ("➖ Снять 5 000 ₽", "withdraw:5000")
    ])

@dp.callback_query(F.data.startswith("deposit:"))
@dp.callback_query(F.data.startswith("withdraw:"))
async def bank_operation(callback: CallbackQuery):
    action, raw = callback.data.split(":")
    amount = int(raw)
    source, target = ("cash", "bank") if action == "deposit" else ("bank", "cash")
    if not await db.remove_money(callback.from_user.id, amount, source):
        await callback.answer("Недостаточно средств!", show_alert=True); return
    await db.add_money(callback.from_user.id, amount, target)
    p = await db.get_player(callback.from_user.id)
    await show(callback, f"🏦 Операция выполнена!\n\n💵 Наличные: {money(p['cash'])}\n🏦 В банке: {money(p['bank'])}", [
        ("➕ Положить 1 000 ₽", "deposit:1000"), ("➕ Положить 5 000 ₽", "deposit:5000"),
        ("➖ Снять 1 000 ₽", "withdraw:1000"), ("➖ Снять 5 000 ₽", "withdraw:5000")
    ])

async def catalog(callback: CallbackQuery, title, items, prefix):
    rows = [(f"{label} — {money(price)}", f"{prefix}:{item_id}") for item_id, label, price, *rest in items]
    await show(callback, title + "\n\nВыбери покупку:", rows)

@dp.callback_query(F.data == "business")
async def businesses(callback: CallbackQuery):
    await catalog(callback, "🏢 <b>БИЗНЕС</b>", BUSINESSES, "buybiz")

@dp.callback_query(F.data.startswith("buybiz:"))
async def buy_business(callback: CallbackQuery):
    item = next((x for x in BUSINESSES if x[0] == callback.data.split(":")[1]), None)
    if not item: await callback.answer("Товар не найден", show_alert=True); return
    item_id, name, price, income = item
    if not await db.remove_money(callback.from_user.id, price): await callback.answer("Недостаточно наличных!", show_alert=True); return
    async with aiosqlite.connect(db.path) as conn:
        await conn.execute("INSERT INTO businesses(user_id,business_id,name,income,last_income) VALUES(?,?,?,?,?)",
                           (callback.from_user.id,item_id,name,income,date.today().isoformat()))
        await conn.commit()
    await show(callback, f"🎉 Ты приобрёл бизнес: {name}\n💸 Доход: {money(income)} в сутки")

@dp.callback_query(F.data == "cars")
async def cars(callback: CallbackQuery):
    await catalog(callback, "🚘 <b>АВТОСАЛОН</b>", CARS, "buycar")

@dp.callback_query(F.data.startswith("buycar:"))
async def buy_car(callback: CallbackQuery):
    item = next((x for x in CARS if x[0] == callback.data.split(":")[1]), None)
    if not item: await callback.answer("Автомобиль не найден", show_alert=True); return
    item_id,name,price=item
    if not await db.remove_money(callback.from_user.id,price): await callback.answer("Недостаточно наличных!",show_alert=True); return
    async with aiosqlite.connect(db.path) as conn:
        await conn.execute("INSERT INTO cars(user_id,car_id,name,price,created_at) VALUES(?,?,?,?,?)",(callback.from_user.id,item_id,name,price,date.today().isoformat()))
        await conn.commit()
    await show(callback,f"🚘 Поздравляем! Ты купил: {name}")

@dp.callback_query(F.data == "realty")
async def realty(callback: CallbackQuery):
    await catalog(callback, "🏠 <b>АГЕНТСТВО НЕДВИЖИМОСТИ</b>", PROPERTIES, "buyprop")

@dp.callback_query(F.data.startswith("buyprop:"))
async def buy_property(callback: CallbackQuery):
    item=next((x for x in PROPERTIES if x[0]==callback.data.split(":")[1]),None)
    if not item: await callback.answer("Объект не найден",show_alert=True); return
    item_id,name,price,rent=item
    if not await db.remove_money(callback.from_user.id,price): await callback.answer("Недостаточно наличных!",show_alert=True); return
    async with aiosqlite.connect(db.path) as conn:
        await conn.execute("INSERT INTO properties(user_id,property_id,name,price,rent) VALUES(?,?,?,?,?)",(callback.from_user.id,item_id,name,price,rent))
        await conn.commit()
    await show(callback,f"🏠 Недвижимость приобретена: {name}\nАренда: {money(rent)} в сутки")

@dp.callback_query(F.data == "shop")
async def shop(callback: CallbackQuery):
    await catalog(callback, "🛍️ <b>МАГАЗИН</b>", SHOP_ITEMS, "buyitem")

@dp.callback_query(F.data.startswith("buyitem:"))
async def buy_item(callback: CallbackQuery):
    item=next((x for x in SHOP_ITEMS if x[0]==callback.data.split(":")[1]),None)
    if not item: await callback.answer("Товар не найден",show_alert=True); return
    item_id,name,price=item
    if not await db.remove_money(callback.from_user.id,price): await callback.answer("Недостаточно наличных!",show_alert=True); return
    async with aiosqlite.connect(db.path) as conn:
        await conn.execute("INSERT INTO inventory(user_id,item_id,item_name,item_type,purchased_at) VALUES(?,?,?,?,?)",(callback.from_user.id,item_id,name,"item",date.today().isoformat()))
        await conn.commit()
    await show(callback,f"✅ Куплено: {name}")

@dp.callback_query(F.data == "inventory")
async def inventory(callback: CallbackQuery):
    async with aiosqlite.connect(db.path) as conn:
        cur=await conn.execute("SELECT item_name,quantity FROM inventory WHERE user_id=?",(callback.from_user.id,))
        items=await cur.fetchall()
        cur=await conn.execute("SELECT name FROM cars WHERE user_id=?",(callback.from_user.id,))
        cars_owned=await cur.fetchall()
        cur=await conn.execute("SELECT name FROM businesses WHERE user_id=?",(callback.from_user.id,))
        biz=await cur.fetchall()
        cur=await conn.execute("SELECT name FROM properties WHERE user_id=?",(callback.from_user.id,))
        props=await cur.fetchall()
    lines=["🎒 <b>ИНВЕНТАРЬ</b>"]
    lines += [f"• {escape(n)} ×{q}" for n,q in items] or ["Предметов пока нет."]
    lines += ["\n🚘 <b>Автомобили</b>"] + ([f"• {escape(x[0])}" for x in cars_owned] or ["Нет автомобилей."])
    lines += ["\n🏢 <b>Бизнес</b>"] + ([f"• {escape(x[0])}" for x in biz] or ["Нет бизнеса."])
    lines += ["\n🏠 <b>Недвижимость</b>"] + ([f"• {escape(x[0])}" for x in props] or ["Нет недвижимости."])
    await callback.message.edit_text("\n".join(lines),reply_markup=menu_kb()); await callback.answer()

@dp.callback_query(F.data == "top")
async def top(callback: CallbackQuery):
    players=await db.get_top_players(10)
    lines=["🏆 <b>ТОП-10 MONEY LIFE</b>"]
    for i,p in enumerate(players,1):
        lines.append(f"{i}. {escape(p['name'])} — {money(p['total'])}")
    await callback.message.edit_text("\n".join(lines),reply_markup=menu_kb()); await callback.answer()

@dp.callback_query()
async def other_sections(callback: CallbackQuery):
    labels={"battles":"⚔️ Битвы","robbery":"🥷 Ограбления","casino":"🎰 Казино","races":"🏎️ Гонки","clans":"👥 Кланы","quests":"🎯 Задания","settings":"⚙️ Настройки"}
    label=labels.get(callback.data)
    if label:
        await callback.answer(f"{label}: этот игровой режим будет добавлен следующим обновлением.",show_alert=True)
    else:
        await callback.answer("Неизвестная команда.")

@dp.message(AmountState.waiting)
async def receive_amount(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Для банковских операций используй кнопки с готовыми суммами.",reply_markup=menu_kb())

async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Не указан BOT_TOKEN. Добавь его в переменные окружения.")
    await db.init()
    bot=Bot(token=BOT_TOKEN,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    print(f"{GAME_NAME} запускается...")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
