import asyncio
import random
import time
from datetime import date, datetime, timedelta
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

# Цены намеренно увеличены: прогресс в игре рассчитан на долгую экономику.
CARS = [
    ("granta", "🚗 Lada Granta", 180_000, 900),
    ("solaris", "🚙 Hyundai Solaris", 420_000, 1_800),
    ("camry", "🚘 Toyota Camry", 1_400_000, 5_000),
    ("bmw", "🏎 BMW M3", 4_500_000, 12_000),
    ("porsche", "🏎 Porsche 911", 12_000_000, 30_000),
    ("urus", "🚙 Lamborghini Urus", 28_000_000, 65_000),
    ("lambo", "🏁 Lamborghini Aventador", 65_000_000, 150_000),
    ("bugatti", "💎 Bugatti Chiron", 180_000_000, 400_000),
]
BUSINESSES = [
    ("shop", "🛒 Продуктовый магазин", 25_000, 1_000),
    ("cafe", "☕ Кофейня", 90_000, 4_500),
    ("gas", "⛽ Заправка", 350_000, 18_000),
    ("hotel", "🏨 Отель", 2_500_000, 120_000),
    ("factory", "🏭 Завод", 15_000_000, 750_000),
]
PROPERTIES = [
    ("room", "🛏 Комната", 120_000, 1_200),
    ("flat", "🏢 Квартира", 650_000, 7_000),
    ("penthouse", "🌇 Пентхаус", 5_000_000, 65_000),
    ("house", "🏡 Особняк", 25_000_000, 300_000),
    ("villa", "🏰 Вилла", 100_000_000, 1_400_000),
]
SHOP_ITEMS = [
    ("phone", "📱 Смартфон", 25_000),
    ("watch", "⌚ Люксовые часы", 75_000),
    ("laptop", "💻 Игровой ноутбук", 140_000),
    ("chain", "💎 Золотая цепь", 300_000),
    ("suit", "🤵 Дорогой костюм", 500_000),
]
JOBS = [("Курьер", 250, 500), ("Таксист", 400, 800), ("Программист", 700, 1_300)]

class RenameState(StatesGroup):
    waiting = State()

class ClanState(StatesGroup):
    waiting = State()

def money(value):
    return f"{int(value):,}".replace(",", " ") + f" {CURRENCY}"

def kb(rows=(), back=True):
    b = InlineKeyboardBuilder()
    for label, data in rows:
        b.button(text=label, callback_data=data)
    b.adjust(1)
    if back:
        b.button(text="⬅️ Главное меню", callback_data="main_menu")
    return b.as_markup()

async def show(c, text, rows=(), back=True):
    try:
        await c.message.edit_text(text, reply_markup=kb(rows, back))
    except Exception:
        await c.message.answer(text, reply_markup=kb(rows, back))
    await c.answer()

async def ensure_player(uid):
    p = await db.get_player(uid)
    return p

async def init_extra():
    async with aiosqlite.connect(db.path) as con:
        await con.executescript("""
        CREATE TABLE IF NOT EXISTS quest_claims(
          user_id INTEGER NOT NULL, quest_id TEXT NOT NULL, claimed_on TEXT NOT NULL,
          PRIMARY KEY(user_id, quest_id, claimed_on));
        CREATE TABLE IF NOT EXISTS player_settings(
          user_id INTEGER PRIMARY KEY, notifications INTEGER NOT NULL DEFAULT 1,
          FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS race_results(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          result TEXT NOT NULL, reward INTEGER NOT NULL, created_at TEXT NOT NULL);
        """)
        try:
            await con.execute("ALTER TABLE properties ADD COLUMN last_income TEXT DEFAULT ''")
        except Exception:
            pass
        await con.commit()

async def add_xp(uid, amount):
    await db.add_xp(uid, amount)

async def award_daily_income(uid):
    today = date.today()
    total = 0
    async with aiosqlite.connect(db.path) as con:
        for table, field in (("businesses", "income"), ("properties", "rent")):
            cur = await con.execute(f"SELECT id, {field}, last_income FROM {table} WHERE user_id=?", (uid,))
            rows = await cur.fetchall()
            for item_id, income, last in rows:
                if not income:
                    continue
                try:
                    last_day = date.fromisoformat(last) if last else today - timedelta(days=1)
                except ValueError:
                    last_day = today - timedelta(days=1)
                days = min(max((today - last_day).days, 0), 30)
                if days:
                    total += income * days
                    await con.execute(f"UPDATE {table} SET last_income=? WHERE id=?", (today.isoformat(), item_id))
        if total:
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (total, uid))
        await con.commit()
    return total

@dp.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    u = m.from_user
    await db.register(u.id, u.username, u.first_name or "Игрок")
    await m.answer(
        f"🌆 <b>{GAME_NAME} — ULTIMATE</b>\n\n"
        "Добро пожаловать в большой город! Работай, строй империю, покупай дорогие машины, "
        "соревнуйся с игроками и поднимайся в рейтинге.\n\nВыбирай раздел:",
        reply_markup=main_menu())

@dp.callback_query(F.data == "main_menu")
async def main_menu_handler(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.edit_text(f"🌆 <b>{GAME_NAME}</b>\nГлавное игровое меню:", reply_markup=main_menu())
    await c.answer()

@dp.callback_query(F.data == "profile")
async def profile(c: CallbackQuery):
    p = await ensure_player(c.from_user.id)
    if not p:
        await c.answer("Сначала нажми /start", show_alert=True); return
    await award_daily_income(c.from_user.id)
    p = await db.get_player(c.from_user.id)
    txt = (f"👤 <b>ПРОФИЛЬ</b>\nИмя: {escape(p['name'])}\nID: <code>{p['user_id']}</code>\n\n"
           f"💵 Наличные: {money(p['cash'])}\n🏦 Банк: {money(p['bank'])}\n"
           f"⭐ Уровень: {p['level']} ({p['xp']} XP)\n❤️ Здоровье: {p['health']}/100\n"
           f"⚡ Энергия: {p['energy']}/100\n💪 Сила: {p['strength']}\n"
           f"🛡 Защита: {p['defense']}\n🏅 Репутация: {p['reputation']}\n"
           f"🚨 Розыск: {p['wanted']}")
    await show(c, txt, [("⚙️ Настройки профиля", "settings")])

@dp.callback_query(F.data == "work")
async def work(c: CallbackQuery):
    uid, now = c.from_user.id, time.time()
    async with aiosqlite.connect(db.path) as con:
        cur = await con.execute("SELECT last_work, energy FROM players WHERE user_id=?", (uid,))
        row = await cur.fetchone()
        if not row:
            await c.answer("Сначала нажми /start", show_alert=True); return
        remaining = int(WORK_COOLDOWN - (now - (row[0] or 0)))
        if remaining > 0:
            await c.answer(f"⏳ Следующая смена через {remaining} сек.", show_alert=True); return
        if row[1] < 10:
            await c.answer("Недостаточно энергии. Восстанови её в настройках.", show_alert=True); return
        reward = random.randint(MIN_WORK_REWARD, MAX_WORK_REWARD)
        await con.execute("UPDATE players SET cash=cash+?, last_work=?, energy=energy-10 WHERE user_id=?", (reward, now, uid))
        await con.commit()
    await add_xp(uid, 15)
    await show(c, f"💼 <b>СМЕНА ЗАВЕРШЕНА</b>\nЗаработок: +{money(reward)}\nОпыт: +15 XP\nЭнергия: −10")

@dp.callback_query(F.data == "daily")
async def daily(c: CallbackQuery):
    uid, today = c.from_user.id, date.today().isoformat()
    async with aiosqlite.connect(db.path) as con:
        cur = await con.execute("SELECT last_daily FROM players WHERE user_id=?", (uid,))
        row = await cur.fetchone()
        if not row:
            await c.answer("Сначала нажми /start", show_alert=True); return
        if row[0] == today:
            await c.answer("🎁 Бонус уже получен. Возвращайся завтра!", show_alert=True); return
        reward = 2_500
        await con.execute("UPDATE players SET cash=cash+?, last_daily=? WHERE user_id=?", (reward, today, uid))
        await con.commit()
    await show(c, f"🎁 <b>ЕЖЕДНЕВНЫЙ БОНУС</b>\nТы получил {money(reward)}!")

@dp.callback_query(F.data == "bank")
async def bank(c: CallbackQuery):
    p = await db.get_player(c.from_user.id)
    if not p: await c.answer("Сначала /start", show_alert=True); return
    rows = [(f"➕ Внести {money(n)}", f"deposit:{n}") for n in (1000, 5000, 25000, 100000)]
    rows += [(f"➖ Снять {money(n)}", f"withdraw:{n}") for n in (1000, 5000, 25000, 100000)]
    await show(c, f"🏦 <b>БАНК</b>\nНаличные: {money(p['cash'])}\nНа счёте: {money(p['bank'])}\nВыбери операцию:", rows)

@dp.callback_query(F.data.startswith(("deposit:", "withdraw:")))
async def bank_operation(c: CallbackQuery):
    action, raw = c.data.split(":")
    amount = int(raw)
    src, dst = ("cash", "bank") if action == "deposit" else ("bank", "cash")
    if not await db.remove_money(c.from_user.id, amount, src):
        await c.answer("Недостаточно средств!", show_alert=True); return
    await db.add_money(c.from_user.id, amount, dst)
    p = await db.get_player(c.from_user.id)
    await show(c, f"✅ Перевод выполнен\nНаличные: {money(p['cash'])}\nБанк: {money(p['bank'])}",
               [(f"➕ Внести {money(n)}", f"deposit:{n}") for n in (1000, 5000, 25000)] +
               [(f"➖ Снять {money(n)}", f"withdraw:{n}") for n in (1000, 5000, 25000)])

async def catalog(c, title, items, prefix):
    rows = [(f"{label} · {money(price)}", f"{prefix}:{item_id}") for item_id, label, price, *rest in items]
    await show(c, title + "\n\nВыбери вариант:", rows)

@dp.callback_query(F.data == "cars")
async def cars(c): await catalog(c, "🚘 <b>ПРЕМИАЛЬНЫЙ АВТОСАЛОН</b>", CARS, "buycar")

@dp.callback_query(F.data.startswith("buycar:"))
async def buy_car(c):
    item = next((x for x in CARS if x[0] == c.data.split(":")[1]), None)
    if not item: await c.answer("Модель не найдена", show_alert=True); return
    cid, name, price, rating = item
    if not await db.remove_money(c.from_user.id, price): await c.answer("Не хватает денег!", show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("INSERT INTO cars(user_id,car_id,name,price,created_at) VALUES(?,?,?,?,?)",
                          (c.from_user.id, cid, name, price, date.today().isoformat()))
        await con.commit()
    await show(c, f"🎉 Ты приобрёл {name}!\nСтоимость: {money(price)}\nРейтинг авто: {rating}")

@dp.callback_query(F.data == "garage")
async def garage(c):
    async with aiosqlite.connect(db.path) as con:
        cur = await con.execute("SELECT id,name,condition,tuning FROM cars WHERE user_id=?", (c.from_user.id,))
        rows = await cur.fetchall()
    if not rows: await show(c, "🚗 Гараж пуст. Загляни в автосалон.", [("Автосалон", "cars")]); return
    buttons = [(f"{n} · состояние {cond}% · тюнинг {t}", f"car:{i}") for i,n,cond,t in rows]
    await show(c, "🚗 <b>ТВОЙ ГАРАЖ</b>", buttons)

@dp.callback_query(F.data.startswith("car:"))
async def car_detail(c):
    car_id = int(c.data.split(":")[1])
    async with aiosqlite.connect(db.path) as con:
        cur = await con.execute("SELECT name,condition,tuning FROM cars WHERE id=? AND user_id=?", (car_id,c.from_user.id))
        car = await cur.fetchone()
    if not car: await c.answer("Автомобиль не найден", show_alert=True); return
    await show(c, f"🚘 <b>{escape(car[0])}</b>\nСостояние: {car[1]}%\nТюнинг: {car[2]} ур.",
               [("🔧 Ремонт · 5 000 ₽", f"repair:{car_id}"), ("⚙️ Тюнинг · 25 000 ₽", f"tune:{car_id}")])

@dp.callback_query(F.data.startswith(("repair:", "tune:")))
async def car_upgrade(c):
    action, raw = c.data.split(":"); cid=int(raw)
    cost = 5000 if action=="repair" else 25000
    if not await db.remove_money(c.from_user.id,cost): await c.answer("Недостаточно наличных!",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        if action=="repair":
            await con.execute("UPDATE cars SET condition=100 WHERE id=? AND user_id=?",(cid,c.from_user.id))
        else:
            await con.execute("UPDATE cars SET tuning=tuning+1 WHERE id=? AND user_id=?",(cid,c.from_user.id))
        await con.commit()
    await show(c, "✅ Автомобиль улучшен!", [("🚗 В гараж", "garage")])

@dp.callback_query(F.data == "business")
async def businesses(c): await catalog(c, "🏢 <b>БИЗНЕС-ИМПЕРИЯ</b> · Доход начисляется раз в день", BUSINESSES, "buybiz")

@dp.callback_query(F.data.startswith("buybiz:"))
async def buy_business(c):
    item=next((x for x in BUSINESSES if x[0]==c.data.split(":")[1]),None)
    if not item: await c.answer("Бизнес не найден",show_alert=True); return
    iid,name,price,income=item
    if not await db.remove_money(c.from_user.id,price): await c.answer("Не хватает денег!",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("INSERT INTO businesses(user_id,business_id,name,income,last_income) VALUES(?,?,?,?,?)",
                          (c.from_user.id,iid,name,income,date.today().isoformat()))
        await con.commit()
    await show(c,f"🏢 Куплено: {name}\nПассивный доход: {money(income)} в сутки", [("Мои активы", "assets")])

@dp.callback_query(F.data == "realty")
async def realty(c): await catalog(c, "🏠 <b>НЕДВИЖИМОСТЬ</b> · Ежедневная аренда", PROPERTIES, "buyprop")

@dp.callback_query(F.data.startswith("buyprop:"))
async def buy_property(c):
    item=next((x for x in PROPERTIES if x[0]==c.data.split(":")[1]),None)
    if not item: await c.answer("Объект не найден",show_alert=True); return
    iid,name,price,rent=item
    if not await db.remove_money(c.from_user.id,price): await c.answer("Не хватает денег!",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("INSERT INTO properties(user_id,property_id,name,price,rent,last_income) VALUES(?,?,?,?,?,?)",
                          (c.from_user.id,iid,name,price,rent,date.today().isoformat()))
        await con.commit()
    await show(c,f"🏠 Куплено: {name}\nАренда: {money(rent)} в сутки", [("Мои активы", "assets")])

@dp.callback_query(F.data == "assets")
async def assets(c):
    await award_daily_income(c.from_user.id)
    async with aiosqlite.connect(db.path) as con:
        b=await (await con.execute("SELECT name,income FROM businesses WHERE user_id=?",(c.from_user.id,))).fetchall()
        p=await (await con.execute("SELECT name,rent FROM properties WHERE user_id=?",(c.from_user.id,))).fetchall()
    lines=["🏦 <b>МОИ АКТИВЫ</b>","\n🏢 Бизнесы:"]+[f"• {escape(n)} — {money(v)}/день" for n,v in b]
    lines += ["\n🏠 Недвижимость:"]+[f"• {escape(n)} — {money(v)}/день" for n,v in p]
    await show(c,"\n".join(lines),[("🏢 Купить бизнес","business"),("🏠 Купить недвижимость","realty")])

@dp.callback_query(F.data == "shop")
async def shop(c): await catalog(c,"🛍️ <b>ПРЕМИУМ-МАГАЗИН</b>",SHOP_ITEMS,"buyitem")

@dp.callback_query(F.data.startswith("buyitem:"))
async def buy_item(c):
    item=next((x for x in SHOP_ITEMS if x[0]==c.data.split(":")[1]),None)
    if not item: await c.answer("Предмет не найден",show_alert=True); return
    iid,name,price=item
    if not await db.remove_money(c.from_user.id,price): await c.answer("Недостаточно денег!",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        cur=await con.execute("SELECT id FROM inventory WHERE user_id=? AND item_id=?",(c.from_user.id,iid))
        found=await cur.fetchone()
        if found: await con.execute("UPDATE inventory SET quantity=quantity+1 WHERE id=?",(found[0],))
        else: await con.execute("INSERT INTO inventory(user_id,item_id,item_name,item_type,purchased_at) VALUES(?,?,?,?,?)",
                                (c.from_user.id,iid,name,"item",date.today().isoformat()))
        await con.commit()
    await show(c,f"✅ Куплено: {name}\nЦена: {money(price)}")

@dp.callback_query(F.data == "inventory")
async def inventory(c):
    async with aiosqlite.connect(db.path) as con:
        items=await (await con.execute("SELECT item_name,quantity FROM inventory WHERE user_id=?",(c.from_user.id,))).fetchall()
        cars_owned=await (await con.execute("SELECT name FROM cars WHERE user_id=?",(c.from_user.id,))).fetchall()
    lines=["🎒 <b>ИНВЕНТАРЬ</b>","\nПредметы:"]+[f"• {escape(n)} ×{q}" for n,q in items]
    if not items: lines.append("Пока пусто.")
    lines += ["\nАвтомобили:"]+[f"• {escape(x[0])}" for x in cars_owned]
    if not cars_owned: lines.append("Нет автомобилей.")
    await show(c,"\n".join(lines),[("🚗 Гараж","garage")])

@dp.callback_query(F.data == "top")
async def top(c):
    players=await db.get_top_players(10)
    lines=["🏆 <b>ТОП-10 ИГРОКОВ</b>"]
    for i,p in enumerate(players,1): lines.append(f"{i}. {escape(p['name'])} — {money(p['total'])}")
    await show(c,"\n".join(lines))

@dp.callback_query(F.data == "settings")
async def settings(c):
    p=await db.get_player(c.from_user.id)
    if not p: await c.answer("Сначала /start",show_alert=True); return
    await show(c,f"⚙️ <b>НАСТРОЙКИ</b>\nИгрок: {escape(p['name'])}\nЭнергия: {p['energy']}/100\nЗдоровье: {p['health']}/100",
               [("✏️ Изменить имя","rename"),("⚡ Восстановить энергию · 2 000 ₽","energy"),
                ("❤️ Восстановить здоровье · 3 000 ₽","heal"),("🔔 Уведомления: переключить","notifications"),
                ("📊 Моя статистика","profile")])

@dp.callback_query(F.data == "rename")
async def rename(c,state):
    await state.set_state(RenameState.waiting)
    await c.message.answer("Напиши новое имя (2–20 символов). Для отмены нажми /start.")
    await c.answer()

@dp.message(RenameState.waiting)
async def rename_receive(m,state):
    name=(m.text or "").strip()
    if not 2 <= len(name) <= 20:
        await m.answer("Имя должно содержать от 2 до 20 символов. Попробуй ещё раз."); return
    await db.register(m.from_user.id,m.from_user.username,name)
    await state.clear()
    await m.answer(f"✅ Имя изменено на <b>{escape(name)}</b>",reply_markup=main_menu())

@dp.callback_query(F.data.in_({"energy","heal"}))
async def restore(c):
    field="energy" if c.data=="energy" else "health"
    cost=2000 if field=="energy" else 3000
    if not await db.remove_money(c.from_user.id,cost): await c.answer("Недостаточно денег!",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        await con.execute(f"UPDATE players SET {field}=100 WHERE user_id=?",(c.from_user.id,))
        await con.commit()
    await show(c,f"✅ {('Энергия' if field=='energy' else 'Здоровье')} полностью восстановлено!")

@dp.callback_query(F.data == "notifications")
async def notifications(c):
    async with aiosqlite.connect(db.path) as con:
        await con.execute("INSERT OR IGNORE INTO player_settings(user_id) VALUES(?)",(c.from_user.id,))
        await con.execute("UPDATE player_settings SET notifications=1-notifications WHERE user_id=?",(c.from_user.id,))
        v=await (await con.execute("SELECT notifications FROM player_settings WHERE user_id=?",(c.from_user.id,))).fetchone()
        await con.commit()
    await show(c,"🔔 Уведомления: "+("включены" if v[0] else "выключены"))

@dp.callback_query(F.data == "quests")
async def quests(c):
    uid=c.from_user.id
    async with aiosqlite.connect(db.path) as con:
        p=await (await con.execute("SELECT cash,level FROM players WHERE user_id=?",(uid,))).fetchone()
        claimed=await (await con.execute("SELECT quest_id FROM quest_claims WHERE user_id=? AND claimed_on=?",(uid,date.today().isoformat()))).fetchall()
    done={x[0] for x in claimed}
    rows=[]
    for qid,label,reward,goal,progress in [
        ("work","Отработать смену",1000,1,1 if (await db.get_player(uid))["last_work"] and datetime.fromtimestamp((await db.get_player(uid))["last_work"]).date()==date.today() else 0),
        ("level","Достичь 2 уровня",5000,2,p[1])]:
        status="✅ Забрано" if qid in done else ("🎁 Забрать" if progress>=goal else "🔒 Не выполнено")
        rows.append((f"{label} · {money(reward)} · {status}",f"quest:{qid}"))
    await show(c,"🎯 <b>ЕЖЕДНЕВНЫЕ ЗАДАНИЯ</b>\nВыполняй цели и забирай награды.",rows)

@dp.callback_query(F.data.startswith("quest:"))
async def quest_claim(c):
    qid=c.data.split(":")[1]; uid=c.from_user.id
    p=await db.get_player(uid)
    ready=(qid=="work" and p["last_work"] and datetime.fromtimestamp(p["last_work"]).date()==date.today()) or (qid=="level" and p["level"]>=2)
    reward=1000 if qid=="work" else 5000
    if not ready: await c.answer("Задание ещё не выполнено!",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        try:
            await con.execute("INSERT INTO quest_claims VALUES(?,?,?)",(uid,qid,date.today().isoformat()))
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?",(reward,uid))
            await con.commit()
        except aiosqlite.IntegrityError:
            await c.answer("Награда уже получена сегодня!",show_alert=True); return
    await show(c,f"🎁 Награда получена: {money(reward)}")

@dp.callback_query(F.data == "casino")
async def casino(c):
    await show(c,"🎰 <b>КАЗИНО</b>\nВыбери ставку. Угадай цвет и получи x2. Игра на виртуальную валюту.",
               [(f"Поставить {money(n)}","bet:"+str(n)) for n in (500,1000,5000,10000)])

@dp.callback_query(F.data.startswith("bet:"))
async def casino_bet(c):
    bet=int(c.data.split(":")[1])
    if not await db.remove_money(c.from_user.id,bet): await c.answer("Недостаточно наличных!",show_alert=True); return
    win=random.choice([True,False,False])
    prize=bet*2 if win else 0
    if prize: await db.add_money(c.from_user.id,prize)
    async with aiosqlite.connect(db.path) as con:
        await con.execute("INSERT INTO casino_history(user_id,game,bet,result,created_at) VALUES(?,?,?,?,?)",
                          (c.from_user.id,"luck",bet,prize,datetime.now().isoformat()))
        await con.commit()
    await show(c,("🎉 <b>ПОБЕДА!</b>" if win else "😔 <b>НЕ ПОВЕЗЛО</b>")+f"\nСтавка: {money(bet)}\n"+(f"Выигрыш: {money(prize)}" if win else "Попробуй ещё раз."),
               [("🎰 Ещё раунд","casino")])

@dp.callback_query(F.data == "robbery")
async def robbery(c):
    await show(c,"🥷 <b>РИСКОВАННОЕ ДЕЛО</b>\nПопытка может принести деньги, но при провале ты заплатишь штраф. Розыск растёт.",
               [("Попытать удачу · 1 000 ₽","robbery:small"),("Крупное дело · 10 000 ₽","robbery:big")])

@dp.callback_query(F.data.startswith("robbery:"))
async def robbery_run(c):
    kind=c.data.split(":")[1]; cost=1000 if kind=="small" else 10000
    if not await db.remove_money(c.from_user.id,cost): await c.answer("Не хватает денег на подготовку!",show_alert=True); return
    success=random.random() < (0.65 if kind=="small" else 0.4)
    reward=random.randint(cost*2,cost*4) if success else 0
    async with aiosqlite.connect(db.path) as con:
        if success:
            await con.execute("UPDATE players SET cash=cash+?,reputation=reputation+2,wanted=MIN(wanted+5,100) WHERE user_id=?",(reward,c.from_user.id))
        else:
            await con.execute("UPDATE players SET health=MAX(health-15,0),wanted=MIN(wanted+15,100) WHERE user_id=?",(c.from_user.id,))
        await con.execute("INSERT INTO robberies(user_id,robbery_type,reward,success,created_at) VALUES(?,?,?,?,?)",
                          (c.from_user.id,kind,reward,int(success),datetime.now().isoformat()))
        await con.commit()
    await show(c,(f"💰 Успех! Добыча: {money(reward)}" if success else "🚔 Провал! Потеряно время и 15 здоровья. Розыск вырос."))

@dp.callback_query(F.data == "battles")
async def battles(c):
    players=await db.get_top_players(20)
    rows=[(f"⚔️ {p['name']} · ID {p['user_id']}",f"fight:{p['user_id']}") for p in players if p["user_id"]!=c.from_user.id]
    await show(c,"⚔️ <b>АРЕНА</b>\nВыбери соперника из рейтинга. Победитель получает награду.",rows or [("Пока нет соперников","main_menu")])

@dp.callback_query(F.data.startswith("fight:"))
async def fight(c):
    opponent=int(c.data.split(":")[1]); uid=c.from_user.id
    if opponent==uid: await c.answer("Нельзя сражаться с собой",show_alert=True); return
    p=await db.get_player(uid); enemy=await db.get_player(opponent)
    if not enemy: await c.answer("Игрок не найден",show_alert=True); return
    if p["energy"]<15: await c.answer("Нужно 15 энергии",show_alert=True); return
    my_power=p["strength"]+p["defense"]+random.randint(1,30)
    enemy_power=enemy["strength"]+enemy["defense"]+random.randint(1,30)
    won=my_power>=enemy_power; reward=5000 if won else 500
    async with aiosqlite.connect(db.path) as con:
        await con.execute("UPDATE players SET energy=energy-15,cash=cash+?,reputation=reputation+? WHERE user_id=?",(reward,3 if won else 0,uid))
        await con.execute("INSERT INTO battles(attacker_id,defender_id,winner_id,reward,created_at) VALUES(?,?,?,?,?)",
                          (uid,opponent,uid if won else opponent,reward,datetime.now().isoformat()))
        await con.commit()
    await show(c,("🏆 Победа!" if won else "🥊 Поражение, но ты получил утешительную награду.")+f"\nНаграда: {money(reward)}")

@dp.callback_query(F.data == "races")
async def races(c):
    async with aiosqlite.connect(db.path) as con:
        n=await (await con.execute("SELECT COUNT(*) FROM cars WHERE user_id=?",(c.from_user.id,))).fetchone()
    if not n[0]: await show(c,"🏎️ Для гонок сначала купи автомобиль.",[("Открыть автосалон","cars")]); return
    await show(c,"🏁 <b>УЛИЧНЫЕ ГОНКИ</b>\nСтартовый взнос 2 000 ₽. Победа приносит 8 000 ₽.",
               [("Выйти на старт · 2 000 ₽","race:run")])

@dp.callback_query(F.data == "race:run")
async def race_run(c):
    if not await db.remove_money(c.from_user.id,2000): await c.answer("Нужны 2 000 ₽",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        cur=await con.execute("SELECT tuning,condition FROM cars WHERE user_id=? ORDER BY tuning DESC,condition DESC LIMIT 1",(c.from_user.id,))
        car=await cur.fetchone()
    chance=min(0.85,0.45+car[0]*0.05+car[1]*0.002)
    won=random.random()<chance; reward=8000 if won else 0
    if reward: await db.add_money(c.from_user.id,reward)
    async with aiosqlite.connect(db.path) as con:
        await con.execute("INSERT INTO race_results(user_id,result,reward,created_at) VALUES(?,?,?,?)",
                          (c.from_user.id,"win" if won else "loss",reward,datetime.now().isoformat()))
        await con.commit()
    await show(c,("🏆 Ты выиграл гонку!" if won else "💨 В этот раз соперник оказался быстрее.")+f"\nПриз: {money(reward)}")

@dp.callback_query(F.data == "clans")
async def clans(c):
    async with aiosqlite.connect(db.path) as con:
        member=await (await con.execute("SELECT c.name,cm.role,c.balance,c.level FROM clan_members cm JOIN clans c ON c.id=cm.clan_id WHERE cm.user_id=?",(c.from_user.id,))).fetchone()
        allc=await (await con.execute("SELECT id,name,level FROM clans ORDER BY level DESC,balance DESC LIMIT 10")).fetchall()
    if member:
        await show(c,f"👥 <b>КЛАН {escape(member[0])}</b>\nРоль: {member[1]}\nКазна: {money(member[2])}\nУровень: {member[3]}",
                   [("Внести 5 000 ₽ в казну","clan:donate"),("Покинуть клан","clan:leave")]); return
    rows=[(f"Вступить: {n} · ур. {lv}",f"clan:join:{i}") for i,n,lv in allc]
    rows.append(("➕ Создать клан · 50 000 ₽","clan:create"))
    await show(c,"👥 <b>КЛАНЫ</b>\nОбъединяйся с игроками и развивай общую казну.",rows)

@dp.callback_query(F.data == "clan:create")
async def clan_create(c,state):
    await state.set_state(ClanState.waiting)
    await c.message.answer("Отправь название клана (3–20 символов). Создание стоит 50 000 ₽.")
    await c.answer()

@dp.message(ClanState.waiting)
async def clan_create_receive(m,state):
    name=(m.text or "").strip()
    if not 3<=len(name)<=20:
        await m.answer("Название должно быть от 3 до 20 символов."); return
    if not await db.remove_money(m.from_user.id,50000):
        await state.clear(); await m.answer("Недостаточно денег для создания клана."); return
    try:
        async with aiosqlite.connect(db.path) as con:
            cur=await con.execute("INSERT INTO clans(name,leader_id,created_at) VALUES(?,?,?)",(name,m.from_user.id,datetime.now().isoformat()))
            await con.execute("INSERT INTO clan_members(user_id,clan_id,role) VALUES(?,?,'leader')",(m.from_user.id,cur.lastrowid))
            await con.commit()
        await m.answer(f"🎉 Клан <b>{escape(name)}</b> создан!",reply_markup=main_menu())
    except aiosqlite.IntegrityError:
        await db.add_money(m.from_user.id,50000)
        await m.answer("Такое название уже занято. Деньги возвращены.",reply_markup=main_menu())
    await state.clear()

@dp.callback_query(F.data.startswith("clan:join:"))
async def clan_join(c):
    cid=int(c.data.split(":")[2])
    async with aiosqlite.connect(db.path) as con:
        try:
            await con.execute("INSERT INTO clan_members(user_id,clan_id) VALUES(?,?)",(c.from_user.id,cid)); await con.commit()
        except aiosqlite.IntegrityError:
            await c.answer("Ты уже состоишь в клане или клан не найден",show_alert=True); return
    await show(c,"🤝 Ты вступил в клан!")

@dp.callback_query(F.data == "clan:donate")
async def clan_donate(c):
    if not await db.remove_money(c.from_user.id,5000): await c.answer("Недостаточно денег",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("UPDATE clans SET balance=balance+5000 WHERE id=(SELECT clan_id FROM clan_members WHERE user_id=?)",(c.from_user.id,)); await con.commit()
    await show(c,"💰 В казну внесено 5 000 ₽!")

@dp.callback_query(F.data == "clan:leave")
async def clan_leave(c):
    async with aiosqlite.connect(db.path) as con:
        await con.execute("DELETE FROM clan_members WHERE user_id=?",(c.from_user.id,)); await con.commit()
    await show(c,"Ты покинул клан.")

@dp.callback_query(F.data == "transfer")
async def transfer_info(c):
    await show(c,"💸 <b>ПЕРЕВОДЫ ИГРОКАМ</b>\nПереводы доступны через команду:\n<code>/pay ID сумма</code>\nНапример: <code>/pay 123456789 5000</code>")

@dp.message(F.text.startswith("/pay"))
async def pay(m):
    try:
        _, target, amount=m.text.split()
        target,amount=int(target),int(amount)
        if amount<=0 or amount>100_000_000: raise ValueError()
    except Exception:
        await m.answer("Формат: /pay ID сумма"); return
    if not await db.transfer(m.from_user.id,target,amount):
        await m.answer("Перевод не выполнен: проверь ID игрока и баланс."); return
    await m.answer(f"✅ Переведено {money(amount)} игроку <code>{target}</code>.")

@dp.callback_query()
async def unknown(c):
    await c.answer("Раздел пока недоступен. Обнови меню командой /start.",show_alert=True)

@dp.message()
async def fallback(m):
    await m.answer("Используй кнопки игрового меню или команду /start.",reply_markup=main_menu())

async def main():
    if not BOT_TOKEN: raise RuntimeError("Не указан BOT_TOKEN в переменных окружения.")
    await db.init()
    await init_extra()
    bot=Bot(token=BOT_TOKEN,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    print(f"{GAME_NAME} ULTIMATE запущен")
    try: await dp.start_polling(bot)
    finally: await bot.session.close()

if __name__=="__main__":
    asyncio.run(main())
