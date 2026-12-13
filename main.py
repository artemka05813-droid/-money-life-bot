import asyncio
import random
import time
from datetime import date, datetime, timedelta
from html import escape

import aiosqlite
from aiogram import Bot, Dispatcher, F
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Message, CallbackQuery, ForceReply
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.exceptions import TelegramNetworkError, TelegramServerError

from config import BOT_TOKEN, GAME_NAME, CURRENCY, WORK_COOLDOWN, MIN_WORK_REWARD, MAX_WORK_REWARD
from database import Database
from keyboards import main_menu, MENU_CATEGORIES, category_menu
from trading import register_trading

db = Database()
dp = Dispatcher(storage=MemoryStorage())

class GroupMenuOwnershipMiddleware(BaseMiddleware):
    async def __call__(self, handler, event, data):
        # Кнопки общего меню в группе могут нажимать разные участники.
        # Все игровые обработчики получают event.from_user.id и работают
        # с данными нажавшего; проверка адресата дуэли остаётся в её обработчике.
        return await handler(event, data)

dp.callback_query.outer_middleware(GroupMenuOwnershipMiddleware())

# Ожидаемые пользовательские ставки: не зависят от FSM и переживают переходы между сообщениями.
CUSTOM_CASINO_PENDING = {}

# Keep long-lived background tasks strongly referenced until shutdown.
_BACKGROUND_TASKS = set()

# Главный администратор проекта MONEY LIFE
ADMIN_IDS = {8638568946}

# Сбалансированная экономика: бизнес выплачивает 70% базового дохода в сутки.
BUSINESS_PAYOUT_PERCENT = 70
BUSINESS_UPKEEP_PERCENT = 10

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS


# Цены намеренно увеличены: прогресс в игре рассчитан на долгую экономику.
CARS = [
    ("granta", "🚗 Lada Granta", 180_000, 900),
    ("vesta", "🚗 Lada Vesta Sport", 350_000, 1_400),
    ("kia", "🚙 Kia K5", 850_000, 3_000),
    ("octavia", "🚘 Skoda Octavia RS", 1_100_000, 4_000),
    ("camry", "🚘 Toyota Camry", 1_800_000, 6_000),
    ("audi", "🏎 Audi RS5", 3_800_000, 11_000),
    ("bmw", "🏎 BMW M3 Competition", 5_500_000, 16_000),
    ("bmw_m5", "🏎 BMW M5 Competition", 7_500_000, 22_000),
    ("mercedes", "⭐ Mercedes-AMG GT", 9_000_000, 26_000),
    ("porsche", "🏎 Porsche 911 Turbo S", 18_000_000, 48_000),
    ("range", "🚙 Range Rover SV", 27_000_000, 70_000),
    ("urus", "🚙 Lamborghini Urus", 38_000_000, 95_000),
    ("ferrari", "🐎 Ferrari 296 GTB", 55_000_000, 135_000),
    ("lambo", "🏁 Lamborghini Aventador", 85_000_000, 190_000),
    ("mclaren", "🏎 McLaren 765LT", 125_000_000, 270_000),
    ("bugatti", "💎 Bugatti Chiron", 220_000_000, 450_000),
    ("rolls", "👑 Rolls-Royce Phantom", 280_000_000, 520_000),
    ("koenig", "💠 Koenigsegg Jesko", 420_000_000, 800_000),
    ("supra", "🏎 Toyota Supra GR", 7_500_000, 22_000), ("g63", "🚙 Mercedes-AMG G 63", 32_000_000, 88_000),
    ("huracan", "🐂 Lamborghini Huracán", 68_000_000, 165_000), ("sf90", "🐎 Ferrari SF90 Stradale", 155_000_000, 330_000),
    ("rimac", "⚡ Rimac Nevera", 360_000_000, 760_000), ("bentley", "👑 Bentley Continental GT", 72_000_000, 175_000),
    ("defender", "🧭 Land Rover Defender", 14_000_000, 39_000), ("tesla", "⚡ Tesla Model S Plaid", 24_000_000, 68_000),
    ("cullinan", "👑 Rolls-Royce Cullinan", 310_000_000, 580),
    ("maybach", "💎 Mercedes-Maybach S 680", 190_000_000, 390),
    ("aventador_sv", "🏁 Lamborghini Aventador SVJ", 175_000_000, 370),
    ("gt3rs", "🏎 Porsche 911 GT3 RS", 145_000_000, 310),
    ("urus_performante", "🐂 Lamborghini Urus Performante", 92_000_000, 220),
    ("dbx", "🚙 Aston Martin DBX707", 88_000_000, 205),
    ("vclass", "🚐 Mercedes-Benz V-Class VIP", 18_000_000, 48),
    ("mustang", "🐎 Ford Mustang Dark Horse", 16_000_000, 44),
    ("nissan_gtr", "🏎 Nissan GT-R Nismo", 42_000_000, 112),
    ("cybertruck", "⚡ Tesla Cybertruck", 48_000_000, 125),
    ("senna", "🏎 McLaren Senna", 260_000_000, 540),
    ("veyron", "💠 Bugatti Veyron", 185_000_000, 410),
    ("phantom", "👑 Rolls-Royce Phantom EWB", 340_000_000, 650),
    ("urus_se", "🐂 Lamborghini Urus SE", 105_000_000, 245),
    ("valkyrie", "🏁 Aston Martin Valkyrie", 520_000_000, 980),
    ("speedtail", "🚀 McLaren Speedtail", 390_000_000, 820),
    ("nevera_r", "⚡ Rimac Nevera R", 610_000_000, 1_050),
    ("spectre", "💎 Rolls-Royce Spectre", 245_000_000, 520),
    ("revuelto", "🐂 Lamborghini Revuelto", 310_000_000, 690),
    ("jesko_abs", "💠 Koenigsegg Jesko Absolut", 780_000_000, 1_250),
    ("911_dakar", "🏜 Porsche 911 Dakar", 125_000_000, 300),
    ("amg_one", "⭐ Mercedes-AMG ONE", 440_000_000, 910),
    ("zenvo", "🔥 Zenvo Aurora", 850_000_000, 1_350),
]
BUSINESSES = [
    ("shop", "🛒 Продуктовый магазин", 25_000, 1_000),
    ("food", "🍔 Фастфуд", 65_000, 3_000),
    ("cafe", "☕ Кофейня", 120_000, 5_500),
    ("barber", "💈 Барбершоп", 240_000, 11_000),
    ("gas", "⛽ Заправка", 550_000, 24_000),
    ("carwash", "🚿 Автомойка", 900_000, 42_000),
    ("gym", "🏋️ Фитнес-клуб", 1_800_000, 85_000),
    ("hotel", "🏨 Отель", 4_500_000, 210_000),
    ("restaurant", "🍽 Ресторан", 8_000_000, 390_000),
    ("factory", "🏭 Завод", 22_000_000, 1_050_000),
    ("mall", "🏬 Торговый центр", 85_000_000, 4_200_000),
    ("bank", "🏦 Частный банк", 250_000_000, 12_000_000),
    ("delivery", "📦 Логистическая компания", 3_500_000, 155_000), ("cinema", "🎬 Кинотеатр", 12_000_000, 520_000),
    ("clinic", "🏥 Частная клиника", 35_000_000, 1_650_000), ("mining", "⛏️ Дата-центр", 65_000_000, 3_100_000),
    ("airline", "✈️ Авиакомпания", 180_000_000, 8_500_000), ("tech", "🧠 IT-корпорация", 420_000_000, 21_000_000),
    ("port", "🚢 Морской порт", 650_000_000, 32_000_000),
    ("farm", "🚜 Агрохолдинг", 95_000_000, 4_600_000),
    ("media", "📺 Медиахолдинг", 135_000_000, 6_400_000),
    ("energy", "⚡ Энергетическая компания", 780_000_000, 38_000_000),
    ("biotech", "🧬 Биотехнологическая лаборатория", 920_000_000, 45_000_000),
    ("arena", "🎮 Киберспортивная арена", 48_000_000, 2_250_000),
    ("shipyard", "⚓ Судостроительная верфь", 1_100_000_000, 54_000_000),
    ("resort", "🏝 Сеть курортных отелей", 1_450_000_000, 70_000_000),
    ("ai_lab", "🤖 Лаборатория искусственного интеллекта", 2_200_000_000, 108_000_000),
]
PROPERTIES = [
    ("room", "🛏 Комната в общежитии", 120_000, 1_200),
    ("studio", "🏙 Студия", 350_000, 3_500),
    ("flat", "🏢 Однокомнатная квартира", 850_000, 8_000),
    ("family", "🏢 Семейная квартира", 2_200_000, 22_000),
    ("townhouse", "🏘 Таунхаус", 6_500_000, 70_000),
    ("penthouse", "🌇 Пентхаус", 12_000_000, 135_000),
    ("cottage", "🏡 Загородный коттедж", 22_000_000, 260_000),
    ("house", "🏡 Особняк", 38_000_000, 420_000),
    ("mansion", "🏰 Элитный особняк", 75_000_000, 900_000),
    ("villa", "🌴 Вилла у моря", 140_000_000, 1_650_000),
    ("island", "🏝 Частный остров с резиденцией", 500_000_000, 6_500_000),
    ("loft", "🏙 Дизайнерский лофт", 4_500_000, 48_000), ("duplex", "🏘 Двухуровневый пентхаус", 28_000_000, 330_000),
    ("chalet", "🏔 Горное шале", 58_000_000, 680_000), ("palace", "🏛 Дворец", 280_000_000, 3_400_000),
    ("skyscraper", "🌆 Жилой небоскрёб", 850_000_000, 11_000_000),
    ("studio_lux", "✨ Люкс-студия в центре", 1_800_000, 18_000),
    ("loft_premium", "🏙 Лофт с панорамными окнами", 8_500_000, 92_000),
    ("flat_lux", "🌃 Двухкомнатная квартира бизнес-класса", 5_500_000, 58_000),
    ("family_lux", "🏢 Просторная квартира с террасой", 16_000_000, 185_000),
    ("sky_residence", "🌇 Резиденция на верхнем этаже", 95_000_000, 1_150_000),
    ("beach_house", "🌊 Дом на первой линии моря", 185_000_000, 2_100_000),
    ("lake_house", "🛶 Дом у горного озера", 72_000_000, 820_000),
    ("modern_villa", "🌴 Современная вилла с бассейном", 230_000_000, 2_700_000),
    ("estate", "🌳 Загородное поместье", 320_000_000, 3_800_000),
    ("private_island", "🏝 Тропический остров с пляжем", 950_000_000, 12_500_000),
    ("resort_island", "🛥 Остров-курорт с мариной", 1_800_000_000, 24_000_000),
    ("royal_island", "👑 Королевский остров-резиденция", 3_500_000_000, 48_000_000),
    ("penthouse_sky", "💎 Суперпентхаус с вертолётной площадкой", 420_000_000, 5_000_000),
    ("palace_coast", "🏛 Прибрежный дворец", 1_200_000_000, 16_000_000),
    ("ski_resort", "🎿 Горнолыжный курорт", 620_000_000, 7_200_000),
    ("vineyard", "🍇 Винодельческое поместье", 380_000_000, 4_400_000),
    ("ranch", "🐎 Конное ранчо", 260_000_000, 3_000_000),
    ("marina", "🛥 Частная яхтенная марина", 1_600_000_000, 19_000_000),
    ("desert_palace", "🌵 Дворец в пустыне", 2_100_000_000, 25_000_000),
    ("forest_estate", "🌲 Лесное поместье", 540_000_000, 6_200_000),
    ("city_tower", "🏙 Башня в деловом центре", 2_800_000_000, 34_000_000),
    ("tropical_resort", "🌺 Тропический курорт", 4_200_000_000, 52_000_000),
]
SHOP_ITEMS = [
    ("phone", "📱 Флагманский смартфон", 25_000), ("watch", "⌚ Люксовые часы", 75_000),
    ("laptop", "💻 Игровой ноутбук", 140_000), ("chain", "💎 Золотая цепь", 300_000),
    ("suit", "🤵 Дорогой костюм", 500_000), ("sunglasses", "🕶 Дизайнерские очки", 45_000),
    ("sneakers", "👟 Коллекционные кроссовки", 65_000), ("backpack", "🎒 Премиальный рюкзак", 38_000),
    ("ring", "💍 Бриллиантовое кольцо", 850_000), ("bracelet", "📿 Золотой браслет", 220_000),
    ("earbuds", "🎧 Беспроводные наушники", 32_000), ("camera", "📷 Профессиональная камера", 190_000),
    ("drone", "🛸 Квадрокоптер", 115_000), ("console", "🎮 Игровая приставка", 90_000),
    ("tablet", "📲 Планшет", 80_000), ("perfume", "🧴 Коллекционный парфюм", 55_000),
    ("helmet", "🪖 Мотошлем премиум", 42_000), ("guitar", "🎸 Электрогитара", 125_000),
    ("medal", "🏅 Золотая медаль", 1_200_000), ("crown", "👑 Королевская корона", 8_000_000),
    ("vip_pass", "🎟️ Золотой VIP-пропуск", 1_500_000),
    ("gaming_chair", "🪑 Игровое кресло премиум", 180_000),
    ("studio_mic", "🎙️ Студийный микрофон", 95_000),
    ("smart_glasses", "🥽 Умные очки", 260_000),
    ("lux_watch", "⌚ Турбийон ограниченной серии", 2_400_000),
    ("diamond_earrings", "💎 Бриллиантовые серьги", 1_800_000),
    ("trophy", "🏆 Чемпионский кубок", 3_500_000),
    ("yacht_model", "⛵ Коллекционная модель яхты", 420_000),
    ("art", "🖼️ Авторская картина", 950_000),
    ("golden_key", "🗝️ Золотой ключ от клуба", 5_000_000),
]
JOBS = [
    ("courier", "🚴 Курьер", 630, 1170, 5, 1), ("cleaner", "🧹 Уборщик", 810, 1350, 5, 1),
    ("cashier", "🛒 Кассир", 990, 1620, 6, 2), ("driver", "🚕 Таксист", 1260, 2160, 7, 3),
    ("cook", "👨‍🍳 Повар", 1530, 2610, 8, 4), ("mechanic", "🔧 Автомеханик", 1980, 3420, 9, 6),
    ("designer", "🎨 Дизайнер", 2700, 4320, 10, 8), ("developer", "💻 Разработчик", 3600, 6300, 12, 10),
    ("manager", "📊 Менеджер", 4500, 7560, 13, 12), ("doctor", "🩺 Врач", 5400, 9000, 15, 15),
    ("pilot", "✈️ Пилот", 8100, 12600, 18, 20), ("director", "👔 Директор", 10800, 18000, 20, 25),
    ("investor", "📈 Инвест-аналитик", 14400, 25200, 22, 30), ("architect", "🏗 Архитектор", 18000, 32400, 24, 35),
    ("ceo", "💼 Генеральный директор", 32400, 54000, 28, 45), ("astronaut", "🚀 Космический инженер", 54000, 90000, 30, 60),
    ("kennel", "🐾 Работник питомника", 1170, 1980, 7, 2),
    ("florist", "💐 Флорист", 1620, 2700, 8, 4),
    ("farmer", "🚜 Фермер", 2160, 3780, 9, 6),
    ("vet", "🩺 Ветеринар", 3240, 5400, 10, 8),
    ("teacher", "📚 Учитель", 3240, 5400, 10, 9),
    ("photographer", "📸 Фотограф", 4320, 7560, 12, 11),
    ("paramedic", "🚑 Фельдшер", 5040, 8100, 14, 12),
    ("streamer", "🎥 Стример", 5400, 16200, 12, 14),
    ("firefighter", "🚒 Пожарный", 6300, 9900, 16, 15),
    ("police", "👮 Полицейский", 7560, 12240, 18, 18),
    ("lawyer", "⚖️ Адвокат", 10800, 17100, 20, 22),
    ("cybersecurity", "🛡 Специалист по кибербезопасности", 18000, 30600, 22, 28),
    ("captain", "🚢 Капитан лайнера", 27000, 43200, 26, 32),
    ("producer", "🎮 Продюсер игр", 36000, 57600, 28, 38),
]

class RenameState(StatesGroup):
    waiting = State()

class ClanState(StatesGroup):
    waiting = State()

class CasinoBetState(StatesGroup):
    waiting = State()


JOB_PHOTOS = {
    "courier":"https://rotterdamstyle.com/images/2023/04/25/Flash-delivery-services-in-Rotterdam.jpg",
    "cleaner":"https://images.unsplash.com/photo-1581578731548-c64695cc6952?w=1000",
    "cashier":"https://images.unsplash.com/photo-1556740758-90de374c12ad?w=1000",
    "driver":"https://images.unsplash.com/photo-1449965408869-eaa3f722e40d?w=1000",
    "cook":"https://images.unsplash.com/photo-1556911220-bff31c812dba?w=1000",
    "mechanic":"https://images.unsplash.com/photo-1486262715619-67b85e0b08d3?w=1000",
    "designer":"https://images.unsplash.com/photo-1499951360447-b19be8fe80f5?w=1000",
    "developer":"https://images.unsplash.com/photo-1519389950473-47ba0277781c?w=1000",
    "manager":"https://images.unsplash.com/photo-1521737711867-e3b97375f902?w=1000",
    "doctor":"https://images.unsplash.com/photo-1576091160399-112ba8d25d1d?w=1000",
    "pilot":"https://images.unsplash.com/photo-1436491865332-7a61a109cc05?w=1000",
    "director":"https://images.unsplash.com/photo-1497366754035-f200968a6e72?w=1000",
    "investor":"https://images.unsplash.com/photo-1460925895917-afdab827c52f?w=1000",
    "architect":"https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=1000",
    "ceo":"https://images.unsplash.com/photo-1497366754035-f200968a6e72?w=1000",
    "astronaut":"https://images.unsplash.com/photo-1451187580459-43490279c0fa?w=1000",
    "kennel":"https://images.unsplash.com/photo-1548199973-03cce0bbc87b?w=1000",
    "florist":"https://images.unsplash.com/photo-1490750967868-88aa4486c946?w=1000",
    "farmer":"https://images.unsplash.com/photo-1500382017468-9049fed747ef?w=1000",
    "vet":"https://images.unsplash.com/photo-1628009368231-7bb7cfcb0def?w=1000",
    "teacher":"https://images.unsplash.com/photo-1509062522246-3755977927d7?w=1000",
    "photographer":"https://images.unsplash.com/photo-1452587925148-ce544e77e70d?w=1000",
    "paramedic":"https://images.unsplash.com/photo-1584515933487-779824d29309?w=1000",
    "streamer":"https://images.unsplash.com/photo-1593305841991-05c297ba4575?w=1000",
    "firefighter":"https://images.unsplash.com/photo-1599708153386-62bf8f03fb9d?w=1000",
    "police":"https://images.unsplash.com/photo-1453873531674-2151bcd01707?w=1000",
    "lawyer":"https://images.unsplash.com/photo-1589829545856-d10d557cf95f?w=1000",
    "cybersecurity":"https://images.unsplash.com/photo-1550751827-4bd374c3f58b?w=1000",
    "captain":"https://images.unsplash.com/photo-1500530855697-b586d89ba3ee?w=1000",
    "producer":"https://images.unsplash.com/photo-1550745165-9bc0b252726f?w=1000",
}
CAR_PHOTOS = {
    "granta": "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=1000",
    "vesta": "https://images.unsplash.com/photo-1552519507-da3b142c6e3d?w=1000",
    "kia": "https://images.unsplash.com/photo-1549317661-bd32c8ce0db2?w=1000",
    "octavia": "https://images.unsplash.com/photo-1542362567-b07e54358753?w=1000",
    "camry": "https://images.unsplash.com/photo-1621007947382-bb3c3994e3fb?w=1000",
    "audi": "https://images.unsplash.com/photo-1606664515524-ed2f786a0bd6?w=1000",
    "bmw": "https://images.unsplash.com/photo-1552519507-da3b142c6e3d?w=1000",
    "bmw_m5": "https://www.pelraslegend.fr/media/data/paragraphes/images/image-945.jpg",
    "mercedes": "https://images.unsplash.com/photo-1618843479313-40f8afb4b4d8?w=1000",
    "porsche": "https://images.unsplash.com/photo-1503376780353-7e6692767b70?w=1000",
    "range": "https://images.unsplash.com/photo-1519641471654-76ce0107ad1b?w=1000",
    "urus": "https://images.unsplash.com/photo-1511919884226-fd3cad34687c?w=1000",
    "ferrari": "https://images.unsplash.com/photo-1592198084033-aades902d1a2?w=1000",
    "lambo": "https://images.unsplash.com/photo-1544829099-b9a0c07fad1a?w=1000",
    "mclaren": "https://images.unsplash.com/photo-1621135802920-133df287f89c?w=1000",
    "bugatti": "https://images.unsplash.com/photo-1614200187524-dc4b892acf16?w=1000",
    "rolls": "https://images.unsplash.com/photo-1631295868223-63265b40d9e4?w=1000",
    "koenig": "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=1000",
    "supra": "https://images.unsplash.com/photo-1552519507-da3b142c6e3d?w=1000",
    "g63": "https://images.unsplash.com/photo-1519641471654-76ce0107ad1b?w=1000",
    "huracan": "https://images.unsplash.com/photo-1544829099-b9a0c07fad1a?w=1000",
    "sf90": "https://images.unsplash.com/photo-1592198084033-aades902d1a2?w=1000",
    "rimac": "https://images.unsplash.com/photo-1503376780353-7e6692767b70?w=1000",
    "bentley": "https://images.unsplash.com/photo-1563720223185-11003d516935?w=1000",
    "defender": "https://images.unsplash.com/photo-1519641471654-76ce0107ad1b?w=1000",
    "tesla": "https://images.unsplash.com/photo-1560958089-b8a1929d7c44?w=1000",
    "cullinan": "https://images.unsplash.com/photo-1631295868223-63265b40d9e4?w=1000",
    "maybach": "https://images.unsplash.com/photo-1618843479313-40f8afb4b4d8?w=1000",
    "aventador_sv": "https://images.unsplash.com/photo-1544829099-b9a0c07fad1a?w=1000",
    "gt3rs": "https://images.unsplash.com/photo-1503376780353-7e6692767b70?w=1000",
    "urus_performante": "https://images.unsplash.com/photo-1511919884226-fd3cad34687c?w=1000",
    "dbx": "https://images.unsplash.com/photo-1563720223185-11003d516935?w=1000",
    "vclass": "https://images.unsplash.com/photo-1519641471654-76ce0107ad1b?w=1000",
    "mustang": "https://images.unsplash.com/photo-1584345604476-8ec5d452d1f2?w=1000",
    "nissan_gtr": "https://images.unsplash.com/photo-1552519507-da3b142c6e3d?w=1000",
    "cybertruck": "https://images.unsplash.com/photo-1560958089-b8a1929d7c44?w=1000",
    "senna": "https://images.unsplash.com/photo-1621135802920-133df287f89c?w=1000",
    "veyron": "https://images.unsplash.com/photo-1614200187524-dc4b892acf16?w=1000",
    "phantom": "https://images.unsplash.com/photo-1631295868223-63265b40d9e4?w=1000",
    "urus_se": "https://images.unsplash.com/photo-1511919884226-fd3cad34687c?w=1000",
    "valkyrie": "https://images.unsplash.com/photo-1503376780353-7e6692767b70?w=1000",
    "speedtail": "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=1000",
    "nevera_r": "https://images.unsplash.com/photo-1503376780353-7e6692767b70?w=1000",
    "spectre": "https://images.unsplash.com/photo-1631295868223-63265b40d9e4?w=1000",
    "revuelto": "https://images.unsplash.com/photo-1544829099-b9a0c07fad1a?w=1000",
    "jesko_abs": "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=1000",
    "911_dakar": "https://images.unsplash.com/photo-1503376780353-7e6692767b70?w=1000",
    "amg_one": "https://images.unsplash.com/photo-1618843479313-40f8afb4b4d8?w=1000",
    "zenvo": "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=1000",
}
PROPERTY_PHOTOS = {
    "room": "https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?w=1000",
    "studio": "https://images.unsplash.com/photo-1493809842364-78817add7ffb?w=1000",
    "flat": "https://images.unsplash.com/photo-1600210492486-724fe5c67fb0?w=1000",
    "family": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=1000",
    "townhouse": "https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?w=1000",
    "penthouse": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=1000",
    "cottage": "https://images.unsplash.com/photo-1449158743715-0a90ebb6d2d8?w=1000",
    "house": "https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?w=1000",
    "mansion": "https://images.unsplash.com/photo-1613490493576-7fde63acd811?w=1000",
    "villa": "https://images.unsplash.com/photo-1580587771525-78b9dba3b914?w=1000",
    "island": "https://images.unsplash.com/photo-1500375592092-40eb2168fd21?w=1000",
    "loft": "https://images.unsplash.com/photo-1600210492486-724fe5c67fb0?w=1000",
    "duplex": "https://images.unsplash.com/photo-1493809842364-78817add7ffb?w=1000",
    "chalet": "https://images.unsplash.com/photo-1519681393784-d120267933ba?w=1000",
    "palace": "https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?w=1000",
    "skyscraper": "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?w=1000",
    "studio_lux": "https://images.unsplash.com/photo-1502672260266-1c1ef2d93688?w=1000",
    "loft_premium": "https://images.unsplash.com/photo-1600210492486-724fe5c67fb0?w=1000",
    "flat_lux": "https://images.unsplash.com/photo-1493809842364-78817add7ffb?w=1000",
    "family_lux": "https://images.unsplash.com/photo-1600210492486-724fe5c67fb0?w=1000",
    "sky_residence": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=1000",
    "beach_house": "https://images.unsplash.com/photo-1613490493576-7fde63acd811?w=1000",
    "lake_house": "https://images.unsplash.com/photo-1449158743715-0a90ebb6d2d8?w=1000",
    "modern_villa": "https://images.unsplash.com/photo-1613490493576-7fde63acd811?w=1000",
    "estate": "https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?w=1000",
    "private_island": "https://images.unsplash.com/photo-1500375592092-40eb2168fd21?w=1000",
    "resort_island": "https://images.unsplash.com/photo-1510414842594-a61c69b5ae57?w=1000",
    "royal_island": "https://images.unsplash.com/photo-1500375592092-40eb2168fd21?w=1000",
    "penthouse_sky": "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?w=1000",
    "palace_coast": "https://images.unsplash.com/photo-1600047509807-ba8f99d2cdde?w=1000",
    "ski_resort": "https://images.unsplash.com/photo-1519681393784-d120267933ba?w=1000",
    "vineyard": "https://images.unsplash.com/photo-1510812431401-41d2bd2722f3?w=1000",
    "ranch": "https://images.unsplash.com/photo-1500382017468-9049fed747ef?w=1000",
    "marina": "https://images.unsplash.com/photo-1500375592092-40eb2168fd21?w=1000",
    "desert_palace": "https://images.unsplash.com/photo-1512453979798-5ea266f8880c?w=1000",
    "forest_estate": "https://images.unsplash.com/photo-1448375240586-882707db888b?w=1000",
    "city_tower": "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?w=1000",
    "tropical_resort": "https://images.unsplash.com/photo-1510414842594-a61c69b5ae57?w=1000",
}
ITEM_PHOTOS = {
    "phone":"https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=1000",
    "watch":"https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=1000",
    "laptop":"https://images.unsplash.com/photo-1496181133206-80ce9b88a853?w=1000",
    "chain":"https://images.unsplash.com/photo-1611652022419-a9419f74343d?w=1000",
    "suit":"https://images.unsplash.com/photo-1593032465175-481ac7f401a0?w=1000",
    "sunglasses":"https://images.unsplash.com/photo-1511499767150-a48a237f0083?w=1000",
    "sneakers":"https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=1000",
    "backpack":"https://images.unsplash.com/photo-1553062407-98eeb64c6a62?w=1000",
    "ring":"https://images.unsplash.com/photo-1605100804763-247f67b3557e?w=1000",
    "bracelet":"https://images.unsplash.com/photo-1611591437281-460bfbe1220a?w=1000",
    "earbuds":"https://images.unsplash.com/photo-1606220945770-b5b6c2c55bf1?w=1000",
    "camera":"https://images.unsplash.com/photo-1516035069371-29a1b244cc32?w=1000",
    "drone":"https://images.unsplash.com/photo-1473968512647-3e447244af8f?w=1000",
    "console":"https://images.unsplash.com/photo-1486572788966-cfd3df1f5b42?w=1000",
    "tablet":"https://images.unsplash.com/photo-1544244015-0df4b3ffc6b0?w=1000",
    "perfume":"https://images.unsplash.com/photo-1594035910387-fea47794261f?w=1000",
    "helmet":"https://images.unsplash.com/photo-1558981806-ec527fa84c39?w=1000",
    "guitar":"https://images.unsplash.com/photo-1510915361894-db8b60106cb1?w=1000",
    "medal":"https://images.unsplash.com/photo-1531058020387-3be344556be6?w=1000",
    "crown":"https://images.unsplash.com/photo-1515562141207-7a88fb7ce338?w=1000",
    "vip_pass":"https://images.unsplash.com/photo-1511795409834-ef04bbd61622?w=1000",
    "gaming_chair":"https://images.unsplash.com/photo-1598550476439-6847785fcea6?w=1000",
    "studio_mic":"https://images.unsplash.com/photo-1590602847861-f357a9332bbc?w=1000",
    "smart_glasses":"https://images.unsplash.com/photo-1511499767150-a48a237f0083?w=1000",
    "lux_watch":"https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=1000",
    "diamond_earrings":"https://images.unsplash.com/photo-1611652022419-a9419f74343d?w=1000",
    "trophy":"https://images.unsplash.com/photo-1531058020387-3be344556be6?w=1000",
    "yacht_model":"https://images.unsplash.com/photo-1500375592092-40eb2168fd21?w=1000",
    "art":"https://images.unsplash.com/photo-1579783902614-a3fb3927b6a5?w=1000",
    "golden_key":"https://images.unsplash.com/photo-1515562141207-7a88fb7ce338?w=1000",
}

async def send_illustration(message, url, caption):
    try:
        await message.answer_photo(url, caption=caption)
    except Exception:
        await message.answer(caption)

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
    sent = None
    is_group = c.message.chat.type in ("group", "supergroup")
    if is_group:
        # В группе нельзя редактировать общее сообщение другого участника:
        # иначе меню одного игрока становится меню последнего нажавшего.
        async with aiosqlite.connect(db.path) as con:
            owner = await (await con.execute(
                "SELECT user_id FROM group_menu_messages WHERE chat_id=? AND message_id=?",
                (c.message.chat.id, c.message.message_id)
            )).fetchone()
        if owner and int(owner[0]) == c.from_user.id:
            try:
                await c.message.edit_text(text, reply_markup=kb(rows, back))
                sent = c.message
            except Exception:
                sent = await c.message.answer(text, reply_markup=kb(rows, back))
        else:
            sent = await c.message.answer(text, reply_markup=kb(rows, back))
    else:
        try:
            await c.message.edit_text(text, reply_markup=kb(rows, back))
            sent = c.message
        except Exception:
            sent = await c.message.answer(text, reply_markup=kb(rows, back))
    if sent and sent.chat.type in ("group", "supergroup"):
        async with aiosqlite.connect(db.path) as con:
            await con.execute(
                "INSERT OR REPLACE INTO group_menu_messages(chat_id,message_id,user_id) VALUES(?,?,?)",
                (sent.chat.id, sent.message_id, c.from_user.id)
            )
            await con.commit()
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
        CREATE TABLE IF NOT EXISTS player_jobs(
          user_id INTEGER PRIMARY KEY, job_id TEXT NOT NULL, last_shift REAL NOT NULL DEFAULT 0,
          FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS daily_chests(
          user_id INTEGER NOT NULL, opened_on TEXT NOT NULL,
          PRIMARY KEY(user_id, opened_on),
          FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS game_daily(
          user_id INTEGER NOT NULL, game_id TEXT NOT NULL, played_on TEXT NOT NULL,
          PRIMARY KEY(user_id, game_id, played_on));
        CREATE TABLE IF NOT EXISTS car_auctions(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          seller_id INTEGER NOT NULL,
          car_id INTEGER NOT NULL,
          start_price INTEGER NOT NULL,
          current_bid INTEGER NOT NULL DEFAULT 0,
          bidder_id INTEGER,
          ends_at TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'active'
        );
        CREATE TABLE IF NOT EXISTS race_results(
          id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
          result TEXT NOT NULL, reward INTEGER NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS group_members(
          chat_id INTEGER NOT NULL, user_id INTEGER NOT NULL, joined_at TEXT NOT NULL,
          PRIMARY KEY(chat_id, user_id),
          FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS group_menu_messages(
          chat_id INTEGER NOT NULL, message_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
          PRIMARY KEY(chat_id, message_id),
          FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS duel_requests(
          id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER NOT NULL,
          challenger_id INTEGER NOT NULL, defender_id INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending', created_at TEXT NOT NULL,
          resolved_at TEXT DEFAULT '');
        CREATE INDEX IF NOT EXISTS idx_duel_requests_status ON duel_requests(status, created_at);
        CREATE TABLE IF NOT EXISTS casino_daily_claims(
          user_id INTEGER PRIMARY KEY, claimed_on TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS casino_jackpot(
          id INTEGER PRIMARY KEY CHECK(id=1), balance INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS life_action_cooldowns(
          user_id INTEGER NOT NULL, action TEXT NOT NULL, used_at REAL NOT NULL,
          PRIMARY KEY(user_id, action),
          FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS asset_billing(
          user_id INTEGER PRIMARY KEY, last_billed_at TEXT NOT NULL,
          FOREIGN KEY(user_id) REFERENCES players(user_id) ON DELETE CASCADE);
        """)
        for migration in (
            "ALTER TABLE properties ADD COLUMN last_income TEXT DEFAULT ''",
            "ALTER TABLE players ADD COLUMN daily_streak INTEGER NOT NULL DEFAULT 0",
        ):
            try:
                await con.execute(migration)
            except aiosqlite.OperationalError as exc:
                if "duplicate column name" not in str(exc).lower():
                    raise
        await con.execute("INSERT OR IGNORE INTO casino_jackpot(id,balance) VALUES(1,0)")
        await con.commit()

async def add_xp(uid, amount):
    await db.add_xp(uid, amount)

async def award_daily_income(uid):
    """Начисляет пассивный доход и раз в 24 часа списывает содержание активов."""
    today = date.today()
    now = datetime.now()
    total = 0
    expenses_paid = 0
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")

        # Доход бизнеса распределяется на четыре выплаты за сутки; множитель задан одной константой.
        cur = await con.execute("SELECT id, income, last_income FROM businesses WHERE user_id=?", (uid,))
        for item_id, income, last in await cur.fetchall():
            if not income:
                continue
            try:
                last_paid = datetime.fromisoformat(last) if last and len(last) > 10 else now
            except (ValueError, TypeError):
                last_paid = now
            elapsed_periods = max(int((now - last_paid).total_seconds() // 21600), 0)
            periods = min(elapsed_periods, 4)
            if periods:
                boosted_payout = max(1, int(income) * BUSINESS_PAYOUT_PERCENT // 4)
                total += boosted_payout * periods
                next_paid = now if elapsed_periods > 4 else last_paid + timedelta(hours=6 * periods)
                await con.execute("UPDATE businesses SET last_income=? WHERE id=? AND user_id=?", (next_paid.isoformat(timespec="seconds"), item_id, uid))
            elif not last or len(last) == 10:
                await con.execute("UPDATE businesses SET last_income=? WHERE id=? AND user_id=?", (now.isoformat(timespec="seconds"), item_id, uid))

        # Аренда недвижимости начисляется ежедневно.
        cur = await con.execute("SELECT id, rent, last_income FROM properties WHERE user_id=?", (uid,))
        for item_id, rent, last in await cur.fetchall():
            if not rent:
                continue
            try:
                last_day = date.fromisoformat(last) if last else today - timedelta(days=1)
            except (ValueError, TypeError):
                last_day = today - timedelta(days=1)
            days = min(max((today - last_day).days, 0), 30)
            if days:
                total += int(rent) * days
                await con.execute("UPDATE properties SET last_income=? WHERE id=? AND user_id=?", (today.isoformat(), item_id, uid))

        # Первый запуск только фиксирует старт расчёта — старые игроки не получают
        # неожиданный счёт сразу после обновления. Далее списание раз в 24 часа.
        billing = await (await con.execute("SELECT last_billed_at FROM asset_billing WHERE user_id=?", (uid,))).fetchone()
        if not billing:
            await con.execute("INSERT INTO asset_billing(user_id,last_billed_at) VALUES(?,?)", (uid, now.isoformat(timespec="seconds")))
        else:
            try:
                last_bill = datetime.fromisoformat(billing[0])
            except (ValueError, TypeError):
                last_bill = now
            days_due = min(max(int((now - last_bill).total_seconds() // 86400), 0), 7)
            if days_due:
                car_cost = await (await con.execute(
                    "SELECT COALESCE(SUM(MAX(100, CAST(price * 0.0005 AS INTEGER))),0) FROM cars WHERE user_id=?", (uid,)
                )).fetchone()
                property_cost = await (await con.execute(
                    "SELECT COALESCE(SUM(MAX(100, CAST(price * 0.0008 AS INTEGER))),0) FROM properties WHERE user_id=?", (uid,)
                )).fetchone()
                business_cost = await (await con.execute(
                    "SELECT COALESCE(SUM(CAST(income * 0.70 * 0.10 AS INTEGER)),0) FROM businesses WHERE user_id=?", (uid,)
                )).fetchone()
                daily_bill = int(car_cost[0] or 0) + int(property_cost[0] or 0) + int(business_cost[0] or 0)
                requested = daily_bill * days_due
                balance = await (await con.execute("SELECT cash FROM players WHERE user_id=?", (uid,))).fetchone()
                available = int(balance[0]) if balance else 0
                expenses_paid = min(requested, available)
                if expenses_paid:
                    await con.execute("UPDATE players SET cash=cash-? WHERE user_id=?", (expenses_paid, uid))
                next_bill = now if days_due >= 7 else last_bill + timedelta(days=days_due)
                await con.execute("UPDATE asset_billing SET last_billed_at=? WHERE user_id=?", (next_bill.isoformat(timespec="seconds"), uid))

        if total:
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (total, uid))
        await con.commit()
    return total, expenses_paid

@dp.message(CommandStart())
async def start(m: Message, state: FSMContext):
    await state.clear()
    CUSTOM_CASINO_PENDING.pop(m.from_user.id, None)
    u = m.from_user
    await db.register(u.id, u.username, u.first_name or "Игрок")
    if m.chat.type in ("group", "supergroup"):
        async with aiosqlite.connect(db.path) as con:
            await con.execute(
                "INSERT OR IGNORE INTO group_members(chat_id,user_id,joined_at) VALUES(?,?,?)",
                (m.chat.id, u.id, datetime.now().isoformat())
            )
            await con.commit()
    sent = await m.answer(
        f"🌆 <b>{GAME_NAME} — ТВОЯ НОВАЯ ЖИЗНЬ</b>\n"
        f"👋 Привет, {escape(u.first_name or 'Игрок')}! Добро пожаловать в город возможностей.\n\n"
        "💼 Построй карьеру, открой бизнес и стань миллионером.\n"
        "🚘 Собирай коллекцию авто, покупай квартиры, особняки и целые острова.\n"
        "🎰 Играй в казино, проходи мини-игры и соревнуйся с друзьями.\n\n"
        "💎 Твоя история начинается здесь — каким будет твой MONEY LIFE?\n\n"
        "👇 Выбирай, с чего начнётся твоя новая жизнь:",
        reply_markup=main_menu())
    if m.chat.type in ("group", "supergroup"):
        async with aiosqlite.connect(db.path) as con:
            await con.execute(
                "INSERT OR REPLACE INTO group_menu_messages(chat_id,message_id,user_id) VALUES(?,?,?)",
                (m.chat.id, sent.message_id, u.id)
            )
            await con.commit()

@dp.callback_query(F.data.startswith("menu:"))
async def category_handler(c: CallbackQuery):
    category = c.data.split(":", 1)[1]
    if category not in MENU_CATEGORIES:
        await c.answer("Раздел не найден", show_alert=True)
        return
    title, _ = MENU_CATEGORIES[category]
    markup = category_menu(category)
    if c.message.chat.type in ("group", "supergroup"):
        async with aiosqlite.connect(db.path) as con:
            owner = await (await con.execute(
                "SELECT user_id FROM group_menu_messages WHERE chat_id=? AND message_id=?",
                (c.message.chat.id, c.message.message_id)
            )).fetchone()
        if not owner or int(owner[0]) != c.from_user.id:
            sent = await c.message.answer(f"🌆 <b>{GAME_NAME}</b>\n\n{title} — выбери нужный раздел:", reply_markup=markup)
        else:
            try:
                await c.message.edit_text(f"🌆 <b>{GAME_NAME}</b>\n\n{title} — выбери нужный раздел:", reply_markup=markup)
                sent = c.message
            except Exception:
                sent = await c.message.answer(f"🌆 <b>{GAME_NAME}</b>\n\n{title} — выбери нужный раздел:", reply_markup=markup)
        async with aiosqlite.connect(db.path) as con:
            await con.execute("INSERT OR REPLACE INTO group_menu_messages(chat_id,message_id,user_id) VALUES(?,?,?)",
                              (sent.chat.id, sent.message_id, c.from_user.id))
            await con.commit()
    else:
        await c.message.edit_text(f"🌆 <b>{GAME_NAME}</b>\n\n{title} — выбери нужный раздел:", reply_markup=markup)
    await c.answer()


@dp.callback_query(F.data == "main_menu")
async def main_menu_handler(c: CallbackQuery, state: FSMContext):
    await state.clear()
    text = f"🌆 <b>{GAME_NAME}</b>\nГлавное игровое меню:"
    markup = main_menu()
    if c.message.chat.type in ("group", "supergroup"):
        async with aiosqlite.connect(db.path) as con:
            owner = await (await con.execute(
                "SELECT user_id FROM group_menu_messages WHERE chat_id=? AND message_id=?",
                (c.message.chat.id, c.message.message_id)
            )).fetchone()
        if not owner or int(owner[0]) != c.from_user.id:
            sent = await c.message.answer(text, reply_markup=markup)
        else:
            try:
                await c.message.edit_text(text, reply_markup=markup)
                sent = c.message
            except Exception:
                sent = await c.message.answer(text, reply_markup=markup)
        async with aiosqlite.connect(db.path) as con:
            await con.execute("INSERT OR REPLACE INTO group_menu_messages(chat_id,message_id,user_id) VALUES(?,?,?)",
                              (sent.chat.id, sent.message_id, c.from_user.id))
            await con.commit()
    else:
        await c.message.edit_text(text, reply_markup=markup)
    await c.answer()

@dp.callback_query(F.data == "profile")
async def profile(c: CallbackQuery):
    p = await ensure_player(c.from_user.id)
    if not p:
        await c.answer("Сначала нажми /start", show_alert=True); return
    await award_daily_income(c.from_user.id)
    p = await db.get_player(c.from_user.id)
    async with aiosqlite.connect(db.path) as con:
        cars_count=(await (await con.execute("SELECT COUNT(*) FROM cars WHERE user_id=?",(c.from_user.id,))).fetchone())[0]
        homes_count=(await (await con.execute("SELECT COUNT(*) FROM properties WHERE user_id=?",(c.from_user.id,))).fetchone())[0]
        businesses_count=(await (await con.execute("SELECT COUNT(*) FROM businesses WHERE user_id=?",(c.from_user.id,))).fetchone())[0]
        duel_wins=(await (await con.execute("SELECT COUNT(*) FROM battles WHERE winner_id=?",(c.from_user.id,))).fetchone())[0]
    txt = (f"👤 <b>ПРОФИЛЬ ИГРОКА</b>\nИмя: {escape(p['name'])}\nID: <code>{p['user_id']}</code>\n\n"
           f"💵 Наличные: {money(p['cash'])}\n🏦 Банк: {money(p['bank'])}\n"
           f"⭐ Уровень: {p['level']} ({p['xp']} XP)\n❤️ Здоровье: {p['health']}/100\n"
           f"⚡ Энергия: {p['energy']}/100\n💪 Сила: {p['strength']}\n"
           f"🛡 Защита: {p['defense']}\n🏅 Репутация: {p['reputation']}\n"
           f"🔥 Серия входов: {p.get('daily_streak', 0)} дн.\n\n"
           f"📊 <b>МОИ ДОСТИЖЕНИЯ</b>\n🚘 Автомобили: {cars_count}\n"
           f"🏠 Недвижимость: {homes_count}\n🏢 Бизнесы: {businesses_count}\n"
           f"⚔️ Победы в дуэлях: {duel_wins}\n🚨 Розыск: {p['wanted']}")
    await show(c, txt, [("⚙️ Настройки профиля", "settings")])

async def render_job_page(c: CallbackQuery, page: int = 0):
    player = await db.get_player(c.from_user.id)
    if not player:
        await c.answer("Сначала нажми /start", show_alert=True)
        return
    async with aiosqlite.connect(db.path) as con:
        cur = await con.execute("SELECT job_id FROM player_jobs WHERE user_id=?", (c.from_user.id,))
        selected = await cur.fetchone()
    per_page = 5
    total_pages = max(1, (len(JOBS) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    level = player["level"]
    rows = [("🧑‍💼 Моя текущая профессия", "job:current")]
    start_index = page * per_page
    for jid, label, low, high, energy, req in JOBS[start_index:start_index + per_page]:
        lock = "🔓" if level >= req else "🔒"
        rows.append((f"{lock} {label} · {money(low)}–{money(high)} · ур. {req}", f"job:{jid}"))
    if page > 0:
        rows.append(("⬅️ Предыдущие 5 профессий", f"jobpage:{page - 1}"))
    if page < total_pages - 1:
        rows.append(("Следующие 5 профессий ➡️", f"jobpage:{page + 1}"))
    text = (f"💼 <b>ЦЕНТР КАРЬЕРЫ</b> · Страница {page + 1}/{total_pages}\n"
            f"Твой уровень: <b>{level}</b> · Опыт: {player['xp']} XP\n"
            "На каждой странице не больше 5 профессий. Закрытые работы откроются с нужным уровнем.\n"
            + (f"\nТекущая работа: {selected[0]}" if selected else "\nТы пока без профессии."))
    await show(c, text, rows)


@dp.callback_query(F.data == "work")
async def work(c: CallbackQuery):
    await render_job_page(c, 0)


@dp.callback_query(F.data.startswith("jobpage:"))
async def job_page(c: CallbackQuery):
    try:
        page = int(c.data.split(":", 1)[1])
    except (ValueError, IndexError):
        await c.answer("Страница не найдена.", show_alert=True)
        return
    await render_job_page(c, page)

@dp.callback_query(F.data == "job:current")
async def job_current(c):
    async with aiosqlite.connect(db.path) as con:
        row=await (await con.execute("SELECT job_id,last_shift FROM player_jobs WHERE user_id=?",(c.from_user.id,))).fetchone()
    if not row:
        await c.answer("Сначала выбери профессию.",show_alert=True); return
    job=next((x for x in JOBS if x[0]==row[0]),None)
    if not job:
        await c.answer("Эта профессия больше недоступна. Выбери новую в центре карьеры.",show_alert=True)
        return
    await show(c, f"💼 Твоя профессия: {job[1]}\nЗарплата: {money(job[2])}–{money(job[3])}\n\nНажми «Выйти на смену», чтобы заработать.",
               [("🕒 Выйти на смену","job:shift"),("🔄 Сменить профессию","work")])

@dp.callback_query(F.data.startswith("job:") & (F.data != "job:shift") & (F.data != "job:current"))
async def job_action(c):
    action=c.data.split(":")[1]
    if action in ("current","shift"): return
    job=next((x for x in JOBS if x[0]==action),None)
    player = await db.get_player(c.from_user.id)
    if job and player["level"] < job[5]:
        await c.answer("Для этой работы нужен уровень "+str(job[5]),show_alert=True); return
    if not job: await c.answer("Профессия не найдена",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("INSERT INTO player_jobs(user_id,job_id,last_shift) VALUES(?,?,0) "
                          "ON CONFLICT(user_id) DO UPDATE SET job_id=excluded.job_id",(c.from_user.id,action))
        await con.commit()
    await show(c,f"✅ Ты устроился на работу: {job[1]}\nЗарплата за смену: {money(job[2])}–{money(job[3])}",
               [("🕒 Выйти на смену","job:shift"),("🔄 Сменить профессию","work")])

@dp.callback_query(F.data == "job:shift")
async def job_shift(c):
    uid,now=c.from_user.id,time.time()
    await db.get_player(uid)
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        row=await (await con.execute("SELECT job_id,last_shift FROM player_jobs WHERE user_id=?",(uid,))).fetchone()
        player=await (await con.execute("SELECT energy,level FROM players WHERE user_id=?",(uid,))).fetchone()
        if not row or not player:
            await con.rollback()
            await c.answer("Сначала выбери профессию.",show_alert=True)
            return
        job=next((x for x in JOBS if x[0]==row[0]),None)
        if not job:
            await con.rollback()
            await c.answer("Профессия не найдена. Выбери новую в центре карьеры.",show_alert=True)
            return
        if player[1] < job[5]:
            await con.rollback()
            await c.answer("Работа закрыта: нужен уровень "+str(job[5]),show_alert=True)
            return
        cooldown=WORK_COOLDOWN*2
        remaining=int(cooldown-(now-row[1]))
        if remaining>0:
            await con.rollback()
            await c.answer(f"⏳ Следующая смена через {remaining} сек.",show_alert=True)
            return
        if player[0]<job[4]:
            await con.rollback()
            await c.answer(f"Нужно {job[4]} энергии. Восстанови её в настройках.",show_alert=True)
            return
        reward=random.randint(job[2],job[3])
        cur=await con.execute(
            "UPDATE players SET cash=cash+?,energy=energy-?,last_work=? WHERE user_id=? AND energy>=?",
            (reward,job[4],now,uid,job[4])
        )
        if cur.rowcount != 1:
            await con.rollback()
            await c.answer("Не удалось начать смену. Проверь энергию и попробуй снова.",show_alert=True)
            return
        await con.execute("UPDATE player_jobs SET last_shift=? WHERE user_id=?",(now,uid))
        await con.commit()
    await add_xp(uid,25)
    await send_illustration(c.message, JOB_PHOTOS.get(job[0], "https://images.unsplash.com/photo-1521737711867-e3b97375f902?w=1000"),
        f"💼 <b>СМЕНА ЗАВЕРШЕНА</b>\nПрофессия: {job[1]}\nЗарплата: +{money(reward)}\n⭐ Опыт: +25 XP\n⚡ Энергия: −{job[4]}")
    await show(c,f"💰 <b>СМЕНА ЗАВЕРШЕНА</b>\nПрофессия: {job[1]}\nЗарплата: +{money(reward)}\n⭐ Опыт: +25 XP\n⚡ Энергия: −{job[4]}",
               [("💼 Центр карьеры","work"),("🕹️ Мини-игры","games")])

@dp.callback_query(F.data == "daily")
async def daily(c: CallbackQuery):
    uid, today = c.from_user.id, date.today()
    today_text = today.isoformat()
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        row = await (await con.execute(
            "SELECT last_daily, daily_streak, vip FROM players WHERE user_id=?", (uid,)
        )).fetchone()
        if not row:
            await con.rollback()
            await c.answer("Сначала нажми /start", show_alert=True)
            return
        last_daily, streak, vip = row
        if last_daily == today_text:
            await con.rollback()
            await c.answer("🎁 Бонус уже получен. Возвращайся завтра!", show_alert=True)
            return
        try:
            previous_day = date.fromisoformat(last_daily) if last_daily else None
        except ValueError:
            previous_day = None
        streak = streak + 1 if previous_day == today - timedelta(days=1) else 1
        reward = 2_500 + min(streak - 1, 6) * 1_000
        reward = reward * (100 + VIP_BONUS.get(vip or 'none', 0)) // 100
        weekly_bonus = 10_000 if streak % 7 == 0 else 0
        monthly_bonus = 25_000 if streak % 30 == 0 else 0
        reward += weekly_bonus + monthly_bonus
        await con.execute(
            "UPDATE players SET cash=cash+?, last_daily=?, daily_streak=? WHERE user_id=?",
            (reward, today_text, streak, uid)
        )
        await con.commit()
    bonus = ""
    if weekly_bonus:
        bonus += "\n🏆 Недельный бонус +10 000 ₽!"
    if monthly_bonus:
        bonus += "\n👑 МЕСЯЦ БЕЗ ПРОПУСКОВ! Дополнительно +25 000 ₽!"
    await show(
        c,
        f"🎁 <b>ЕЖЕДНЕВНЫЙ БОНУС</b>\n"
        f"🔥 Серия входов: <b>{streak} дн.</b>\n"
        f"💰 Получено: <b>{money(reward)}</b>{bonus}\n"
        "Чем дольше серия, тем выше награда!"
    )


@dp.callback_query(F.data == "chest")
async def daily_chest(c: CallbackQuery):
    uid = c.from_user.id
    if not await db.get_player(uid):
        await c.answer("Сначала нажми /start.", show_alert=True)
        return
    today = date.today().isoformat()
    roll = random.random()
    if roll < 0.55:
        rarity, prize, xp = "⚪ Обычный", random.randint(2_000, 5_000), 10
    elif roll < 0.82:
        rarity, prize, xp = "🔵 Редкий", random.randint(7_000, 15_000), 25
    elif roll < 0.96:
        rarity, prize, xp = "🟣 Эпический", random.randint(20_000, 45_000), 60
    else:
        rarity, prize, xp = "🟡 ЛЕГЕНДАРНЫЙ", random.randint(100_000, 200_000), 150
    # A restart cannot consume a chest without paying its cash reward.
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        try:
            await con.execute("INSERT INTO daily_chests(user_id, opened_on) VALUES(?, ?)", (uid, today))
        except aiosqlite.IntegrityError:
            await con.rollback()
            await c.answer("🎁 Сундук уже открыт сегодня. Новый появится завтра!", show_alert=True)
            return
        await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (prize, uid))
        await con.commit()
    await add_xp(uid, xp)
    await c.answer("🎁 Открываем сундук!")
    animation = await c.message.answer("📦 Сундук найден...\n🔐 Проверяем замок...")
    for frame in ("📦 Сундук дрожит...", "✨ Изнутри пробивается свет...", "🎉 Сундук открывается!"):
        await animation.edit_text(frame)
        await asyncio.sleep(0.65)
    await animation.edit_text(
        f"🎁 <b>СУНДУК ОТКРЫТ!</b>\nРедкость: {rarity}\n💰 Награда: <b>{money(prize)}</b>\n⭐ Опыт: +{xp} XP\n\nСледующий сундук — завтра."
    )
    await c.message.answer("Возвращайся в город и продолжай развиваться.", reply_markup=main_menu())

@dp.callback_query(F.data == "bank")
async def bank(c: CallbackQuery):
    p = await db.get_player(c.from_user.id)
    if not p: await c.answer("Сначала /start", show_alert=True); return
    rows = [(f"➕ Внести {money(n)}", f"deposit:{n}") for n in (1000, 5000, 25000, 100000)]
    rows += [(f"➖ Снять {money(n)}", f"withdraw:{n}") for n in (1000, 5000, 25000, 100000)]
    await show(c, f"🏦 <b>БАНК</b>\nНаличные: {money(p['cash'])}\nНа счёте: {money(p['bank'])}\nВыбери операцию:", rows)

@dp.callback_query(F.data.startswith(("deposit:", "withdraw:")))
async def bank_operation(c: CallbackQuery):
    try:
        action, raw = c.data.split(":")
        amount = int(raw)
    except (ValueError, TypeError):
        await c.answer("Некорректная операция.", show_alert=True)
        return
    if action not in ("deposit", "withdraw") or amount not in (1000, 5000, 25000, 100000):
        await c.answer("Недопустимая сумма.", show_alert=True)
        return
    src, dst = ("cash", "bank") if action == "deposit" else ("bank", "cash")
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        cur = await con.execute(
            f"UPDATE players SET {src}={src}-?, {dst}={dst}+? WHERE user_id=? AND {src}>=?",
            (amount, amount, c.from_user.id, amount)
        )
        if cur.rowcount == 0:
            await con.rollback()
            await c.answer("Недостаточно средств!", show_alert=True)
            return
        await con.commit()
    p = await db.get_player(c.from_user.id)
    await show(c, f"✅ Перевод выполнен\nНаличные: {money(p['cash'])}\nБанк: {money(p['bank'])}",
               [(f"➕ Внести {money(n)}", f"deposit:{n}") for n in (1000, 5000, 25000, 100000)] +
               [(f"➖ Снять {money(n)}", f"withdraw:{n}") for n in (1000, 5000, 25000, 100000)])


async def catalog(c, title, items, prefix, page=0):
    per_page = 5
    total_pages = max(1, (len(items) + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))
    start = page * per_page
    current = items[start:start + per_page]
    rows = [(f"{label} · {money(price)}", f"{prefix}:{item_id}") for item_id, label, price, *rest in current]
    if page > 0:
        rows.append(("⬅️ Предыдущие 5", f"catalogpage:{prefix}:{page - 1}"))
    if page < total_pages - 1:
        rows.append(("Следующие 5 ➡️", f"catalogpage:{prefix}:{page + 1}"))
    await show(
        c,
        f"{title}\n📄 Страница <b>{page + 1}/{total_pages}</b> · Позиций: {len(items)}\n\nВыбери вариант:",
        rows
    )

@dp.callback_query(F.data.startswith("catalogpage:"))
async def catalog_page(c: CallbackQuery):
    try:
        _, prefix, raw_page = c.data.split(":")
        page = int(raw_page)
    except (ValueError, TypeError):
        await c.answer("Страница не найдена.", show_alert=True)
        return
    catalogs = {
        "buycar": ("🚘 <b>ПРЕМИАЛЬНЫЙ АВТОСАЛОН</b>", CARS),
        "buybiz": ("🏢 <b>БИЗНЕС-ИМПЕРИЯ</b> · Выплаты каждые 6 часов", BUSINESSES),
        "buyprop": ("🏠 <b>НЕДВИЖИМОСТЬ</b> · Ежедневная аренда", PROPERTIES),
        "buyitem": ("🛍️ <b>ПРЕМИУМ-МАГАЗИН</b>", SHOP_ITEMS),
    }
    entry = catalogs.get(prefix)
    if not entry:
        await c.answer("Каталог не найден.", show_alert=True)
        return
    await catalog(c, entry[0], entry[1], prefix, page)

@dp.callback_query(F.data == "cars")
async def cars(c): await catalog(c, "🚘 <b>ПРЕМИАЛЬНЫЙ АВТОСАЛОН</b>", CARS, "buycar")

@dp.callback_query(F.data.startswith("buycar:"))
async def buy_car(c):
    item = next((x for x in CARS if x[0] == c.data.split(":")[1]), None)
    if not item:
        await c.answer("Модель не найдена", show_alert=True)
        return
    cid, name, price, rating = item
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        debit = await con.execute(
            "UPDATE players SET cash=cash-? WHERE user_id=? AND cash>=?",
            (price, c.from_user.id, price)
        )
        if debit.rowcount != 1:
            await con.rollback()
            await c.answer("Не хватает денег!", show_alert=True)
            return
        await con.execute(
            "INSERT INTO cars(user_id,car_id,name,price,created_at) VALUES(?,?,?,?,?)",
            (c.from_user.id, cid, name, price, date.today().isoformat())
        )
        await con.commit()
    await send_illustration(
        c.message,
        CAR_PHOTOS.get(cid, "https://images.unsplash.com/photo-1492144534655-ae79c964c9d7?w=1000"),
        f"🎉 <b>НОВЫЙ АВТОМОБИЛЬ!</b>\n{name}\nСтоимость: {money(price)}\nРейтинг авто: {rating}"
    )
    await c.answer()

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
    try:
        car_id = int(c.data.split(":")[1])
    except ValueError:
        await c.answer("Машина не найдена.", show_alert=True)
        return
    async with aiosqlite.connect(db.path) as con:
        car = await (await con.execute("SELECT name,condition,tuning FROM cars WHERE id=? AND user_id=?", (car_id,c.from_user.id))).fetchone()
        listed = await (await con.execute("SELECT 1 FROM market_listings WHERE item_type='car' AND item_id=?", (car_id,))).fetchone()
        auction = await (await con.execute("SELECT 1 FROM car_auctions WHERE car_id=? AND status='active'", (car_id,))).fetchone()
        trade_listing = await (await con.execute("SELECT 1 FROM trade_listings WHERE asset_type='car' AND asset_id=?", (car_id,))).fetchone()
        trade_auction = await (await con.execute("SELECT 1 FROM trade_auctions WHERE asset_type='car' AND asset_id=? AND status='active'", (car_id,))).fetchone()
        listed = listed or trade_listing
        auction = auction or trade_auction
    if not car:
        await c.answer("Автомобиль не найден.", show_alert=True)
        return
    rows = [("🔧 Ремонт · 5 000 ₽",f"repair:{car_id}"),("⚙️ Тюнинг · 25 000 ₽",f"tune:{car_id}")]
    if listed:
        rows.append(("🏷 Уже выставлен на рынок","market"))
    elif auction:
        rows.append(("🔨 Уже участвует в аукционе","auctions"))
    else:
        rows += [("🏷 Продать за 90%",f"market_list:{car_id}:90"),
                 ("🔨 Аукцион · старт 80%",f"auction_list:{car_id}:80"),("🔨 Аукцион · старт 100%",f"auction_list:{car_id}:100")]
    await show(c, f"🚘 <b>{escape(car[0])}</b>\nСостояние: {car[1]}%\nТюнинг: {car[2]} ур.", rows)

@dp.callback_query(F.data.startswith(("repair:", "tune:")))
async def car_upgrade(c):
    try:
        action, raw = c.data.split(":")
        cid = int(raw)
    except (ValueError, TypeError):
        await c.answer("Автомобиль не найден.",show_alert=True)
        return
    if action not in ("repair", "tune") or cid <= 0:
        await c.answer("Недопустимая операция.",show_alert=True)
        return
    cost = 5000 if action=="repair" else 25000
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        car = await (await con.execute("SELECT id FROM cars WHERE id=? AND user_id=?", (cid,c.from_user.id))).fetchone()
        if not car:
            await con.rollback()
            await c.answer("Эта машина не принадлежит тебе.",show_alert=True)
            return
        debit = await con.execute("UPDATE players SET cash=cash-? WHERE user_id=? AND cash>=?", (cost,c.from_user.id,cost))
        if debit.rowcount != 1:
            await con.rollback()
            await c.answer("Недостаточно наличных!",show_alert=True)
            return
        if action=="repair":
            await con.execute("UPDATE cars SET condition=100 WHERE id=? AND user_id=?",(cid,c.from_user.id))
        else:
            await con.execute("UPDATE cars SET tuning=tuning+1 WHERE id=? AND user_id=?",(cid,c.from_user.id))
        await con.commit()
    await show(c, "✅ Автомобиль улучшен!", [("🚗 В гараж", "garage")])

@dp.callback_query(F.data == "business")
async def businesses(c): await catalog(c, "🏢 <b>БИЗНЕС-ИМПЕРИЯ</b> · Выплаты каждые 6 часов", BUSINESSES, "buybiz")

@dp.callback_query(F.data.startswith("buybiz:"))
async def buy_business(c):
    item = next((x for x in BUSINESSES if x[0] == c.data.split(":")[1]), None)
    if not item:
        await c.answer("Бизнес не найден", show_alert=True)
        return
    iid, name, price, income = item
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        debit = await con.execute(
            "UPDATE players SET cash=cash-? WHERE user_id=? AND cash>=?",
            (price, c.from_user.id, price)
        )
        if debit.rowcount != 1:
            await con.rollback()
            await c.answer("Не хватает денег!", show_alert=True)
            return
        await con.execute(
            "INSERT INTO businesses(user_id,business_id,name,income,last_income) VALUES(?,?,?,?,?)",
            (c.from_user.id, iid, name, income, datetime.now().isoformat(timespec="seconds"))
        )
        await con.commit()
    await c.message.answer_photo(
        "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?w=1000",
        caption=f"🏢 <b>НОВЫЙ БИЗНЕС!</b>\n{name}\nДоход: {money(max(1, income * BUSINESS_PAYOUT_PERCENT // 400))} каждые 6 часов"
    )
    await show(c, "Покупка сохранена!", [("Мои активы", "assets")])

@dp.callback_query(F.data == "realty")
async def realty(c): await catalog(c, "🏠 <b>НЕДВИЖИМОСТЬ</b> · Ежедневная аренда", PROPERTIES, "buyprop")

@dp.callback_query(F.data.startswith("buyprop:"))
async def buy_property(c):
    item = next((x for x in PROPERTIES if x[0] == c.data.split(":")[1]), None)
    if not item:
        await c.answer("Объект не найден", show_alert=True)
        return
    iid, name, price, rent = item
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        debit = await con.execute(
            "UPDATE players SET cash=cash-? WHERE user_id=? AND cash>=?",
            (price, c.from_user.id, price)
        )
        if debit.rowcount != 1:
            await con.rollback()
            await c.answer("Не хватает денег!", show_alert=True)
            return
        await con.execute(
            "INSERT INTO properties(user_id,property_id,name,price,rent,last_income) VALUES(?,?,?,?,?,?)",
            (c.from_user.id, iid, name, price, rent, date.today().isoformat())
        )
        await con.commit()
    await send_illustration(
        c.message,
        PROPERTY_PHOTOS.get(iid, "https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?w=1000"),
        f"🏠 <b>НОВАЯ НЕДВИЖИМОСТЬ!</b>\n{name}\nЦена: {money(price)}\nАренда: {money(rent)} в сутки"
    )
    await show(c, "Покупка сохранена!", [("Мои активы", "assets")])

@dp.callback_query(F.data == "assets")
async def assets(c):
    collected, expenses_paid = await award_daily_income(c.from_user.id)
    async with aiosqlite.connect(db.path) as con:
        b=await (await con.execute("SELECT name,income FROM businesses WHERE user_id=?",(c.from_user.id,))).fetchall()
        p=await (await con.execute("SELECT name,rent,price FROM properties WHERE user_id=?",(c.from_user.id,))).fetchall()
        car_rows=await (await con.execute("SELECT name,price FROM cars WHERE user_id=?",(c.from_user.id,))).fetchall()
    business_gross = sum(int(v or 0) * BUSINESS_PAYOUT_PERCENT // 100 for _,v in b)
    business_cost = sum(int(v or 0) * BUSINESS_PAYOUT_PERCENT * BUSINESS_UPKEEP_PERCENT // 10000 for _,v in b)
    property_cost = sum(max(100, int(price or 0) * 8 // 10000) for _,_,price in p)
    car_cost = sum(max(100, int(price or 0) * 5 // 10000) for _,price in car_rows)
    daily_income = business_gross + sum(int(v or 0) for _,v,_ in p)
    daily_expenses = business_cost + property_cost + car_cost
    daily_net = daily_income - daily_expenses
    lines=[
        "🏙 <b>ТВОЯ ИМПЕРИЯ</b>",
        "━━━━━━━━━━━━━━━━━━",
        f"🚘 Автомобилей в гараже: <b>{len(car_rows)}</b>",
        f"🏢 Бизнесов: <b>{len(b)}</b> · 🏠 Объектов: <b>{len(p)}</b>",
        f"💰 Доход до расходов: <b>{money(daily_income)}</b>/день",
        f"🧾 Содержание активов: <b>{money(daily_expenses)}</b>/день",
        f"💸 Чистый доход: <b>{money(daily_net)}</b>/день",
    ]
    if collected:
        lines.append(f"\n🎉 Начислено пассивного дохода: <b>+{money(collected)}</b>")
    if expenses_paid:
        lines.append(f"🧾 Оплачено расходов: <b>−{money(expenses_paid)}</b>")
    lines += ["\n🏢 <b>БИЗНЕСЫ</b>"] + ([f"• {escape(n)} — {money(int(v)*BUSINESS_PAYOUT_PERCENT//100)}/день · содержание {money(int(v)*BUSINESS_PAYOUT_PERCENT*BUSINESS_UPKEEP_PERCENT//10000)}" for n,v in b] or ["Пока нет бизнесов."])
    lines += ["\n🏠 <b>НЕДВИЖИМОСТЬ</b>"] + ([f"• {escape(n)} — аренда {money(v)}/день · коммуналка {money(max(100,int(price)*8//10000))}" for n,v,price in p] or ["Пока нет недвижимости."])
    lines += ["\n🚘 <b>АВТОМОБИЛИ</b>"] + ([f"• {escape(n)} — обслуживание {money(max(100,int(price)*5//10000))}/день" for n,price in car_rows] or ["Гараж пуст."])
    await show(c,"\n".join(lines),[("🏢 Купить бизнес","business"),("🏠 Купить недвижимость","realty"),("🚗 Мой гараж","garage")])

@dp.callback_query(F.data == "shop")
async def shop(c): await catalog(c,"🛍️ <b>ПРЕМИУМ-МАГАЗИН</b>",SHOP_ITEMS,"buyitem")

@dp.callback_query(F.data.startswith("buyitem:"))
async def buy_item(c):
    item = next((x for x in SHOP_ITEMS if x[0] == c.data.split(":")[1]), None)
    if not item:
        await c.answer("Предмет не найден", show_alert=True)
        return
    iid, name, price = item
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        debit = await con.execute(
            "UPDATE players SET cash=cash-? WHERE user_id=? AND cash>=?",
            (price, c.from_user.id, price)
        )
        if debit.rowcount != 1:
            await con.rollback()
            await c.answer("Недостаточно денег!", show_alert=True)
            return
        found = await (await con.execute(
            "SELECT id FROM inventory WHERE user_id=? AND item_id=?", (c.from_user.id, iid)
        )).fetchone()
        if found:
            await con.execute("UPDATE inventory SET quantity=quantity+1 WHERE id=? AND user_id=?", (found[0], c.from_user.id))
        else:
            await con.execute(
                "INSERT INTO inventory(user_id,item_id,item_name,item_type,purchased_at) VALUES(?,?,?,?,?)",
                (c.from_user.id, iid, name, "item", date.today().isoformat())
            )
        await con.commit()
    await send_illustration(
        c.message,
        ITEM_PHOTOS.get(iid, "https://images.unsplash.com/photo-1523275335684-37898b6baf30?w=1000"),
        f"🛍️ <b>ПОКУПКА УСПЕШНА!</b>\n{name}\nЦена: {money(price)}"
    )
    await show(c, f"✅ Куплено: {name}\nЦена: {money(price)}")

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


VIP_TIERS = [("bronze","🥉 VIP Бронза",250_000,10),("gold","🥇 VIP Золото",2_500_000,20),("platinum","💎 VIP Платина",15_000_000,35),("diamond","👑 VIP Алмаз",75_000_000,50)]
VIP_RANK = {x[0]: i for i,x in enumerate(VIP_TIERS)}
VIP_BONUS = {x[0]: x[3] for x in VIP_TIERS}

@dp.callback_query(F.data == "achievements")
async def achievements(c):
    uid=c.from_user.id
    async with aiosqlite.connect(db.path) as con:
        cars_n=(await (await con.execute("SELECT COUNT(*) FROM cars WHERE user_id=?",(uid,))).fetchone())[0]
        homes_n=(await (await con.execute("SELECT COUNT(*) FROM properties WHERE user_id=?",(uid,))).fetchone())[0]
        biz_n=(await (await con.execute("SELECT COUNT(*) FROM businesses WHERE user_id=?",(uid,))).fetchone())[0]
        p=await (await con.execute("SELECT cash,bank,level FROM players WHERE user_id=?",(uid,))).fetchone()
        if not p:
            await c.answer("Сначала /start",show_alert=True); return
        duels_n=(await (await con.execute(
            "SELECT COUNT(*) FROM battles WHERE attacker_id=? OR defender_id=?", (uid,uid)
        )).fetchone())[0]
        duel_wins=(await (await con.execute(
            "SELECT COUNT(*) FROM battles WHERE winner_id=?", (uid,)
        )).fetchone())[0]
        casino_rounds=(await (await con.execute(
            "SELECT COUNT(*) FROM casino_history WHERE user_id=?", (uid,)
        )).fetchone())[0]
        goals=[
            ("first_car","🚗 Первый автомобиль",cars_n>=1,5000),
            ("first_home","🏠 Своя крыша",homes_n>=1,7500),
            ("first_business","🏢 Первое дело",biz_n>=1,10000),
            ("level_5","⭐ Пятый уровень",p[2]>=5,15000),
            ("millionaire","💰 Первый миллион",p[0]+p[1]>=1_000_000,25000),
            ("collector","🚘 Коллекционер · 5 авто",cars_n>=5,50000),
            ("business_tycoon","🏢 Бизнесмен · 3 бизнеса",biz_n>=3,75000),
            ("property_mogul","🏡 Магнат недвижимости · 5 объектов",homes_n>=5,100000),
            ("first_duel","⚔️ Первый вызов",duels_n>=1,12000),
            ("duel_champion","🏆 Чемпион арены · 5 побед",duel_wins>=5,100000),
            ("casino_regular","🎰 Завсегдатай казино · 25 игр",casino_rounds>=25,30000)]
        for aid,title,ready,reward in goals:
            if ready:
                cur=await con.execute("INSERT OR IGNORE INTO achievements(user_id,achievement_id,unlocked_at) VALUES(?,?,?)",(uid,aid,datetime.now().isoformat()))
                if cur.rowcount: await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?",(reward,uid))
        got=await (await con.execute("SELECT achievement_id FROM achievements WHERE user_id=?",(uid,))).fetchall()
        await con.commit()
    got_ids={x[0] for x in got}
    lines=["🏆 <b>ДОСТИЖЕНИЯ MONEY LIFE</b>","Открывай цели и получай награды:"]
    for aid,title,ready,reward in goals:
        state="✅ Получено" if aid in got_ids else ("🎁 Готово" if ready else "🔒 Не выполнено")
        lines.append(f"{state} · {title} · {money(reward)}")
    await show(c,"\n".join(lines),[("🔄 Проверить","achievements"),("💎 VIP-клуб","vip")])

@dp.callback_query(F.data == "vip")
async def vip_club(c):
    p=await db.get_player(c.from_user.id)
    if not p: await c.answer("Сначала /start",show_alert=True); return
    current=p.get("vip") or "none"; rank=VIP_RANK.get(current,-1)
    lines=["💎 <b>VIP-КЛУБ</b>",f"Текущий статус: <b>{current.upper() if current!='none' else 'ОБЫЧНЫЙ'}</b>",f"Бонус к ежедневному бонусу: +{VIP_BONUS.get(current,0)}%","Статус постоянный, новый уровень заменяет предыдущий."]
    rows=[]
    for i,(tier,label,price,percent) in enumerate(VIP_TIERS):
        lines.append(f"{label} · {money(price)} · +{percent}%")
        if i>rank: rows.append((f"{label} · {money(price)}",f"vip_buy:{tier}"))
    await show(c,"\n".join(lines),rows)

@dp.callback_query(F.data.startswith("vip_buy:"))
async def vip_buy(c):
    tier=c.data.split(":",1)[1]
    item=next((x for x in VIP_TIERS if x[0]==tier),None)
    p=await db.get_player(c.from_user.id)
    if not item or not p or VIP_RANK[tier]<=VIP_RANK.get(p.get("vip") or "none",-1):
        await c.answer("Этот VIP-уровень недоступен.",show_alert=True); return
    _,label,price,percent=item
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        current = await (await con.execute("SELECT cash,vip FROM players WHERE user_id=?", (c.from_user.id,))).fetchone()
        if not current or VIP_RANK[tier] <= VIP_RANK.get(current[1] or "none",-1):
            await con.rollback()
            await c.answer("Этот VIP-уровень уже куплен или недоступен.",show_alert=True)
            return
        cur=await con.execute("UPDATE players SET cash=cash-?,vip=? WHERE user_id=? AND cash>=?",(price,tier,c.from_user.id,price))
        if not cur.rowcount:
            await con.rollback(); await c.answer("Недостаточно наличных.",show_alert=True); return
        await con.commit()
    await show(c,f"🎉 <b>VIP АКТИВИРОВАН!</b>\n{label}\n+{percent}% к ежедневной награде.",[("💎 Мой VIP","vip")])

@dp.callback_query(F.data == "market")
async def car_market(c):
    async with aiosqlite.connect(db.path) as con:
        rows=await (await con.execute("SELECT ml.id,c.name,ml.price,p.name FROM market_listings ml JOIN cars c ON c.id=ml.item_id JOIN players p ON p.user_id=ml.seller_id WHERE ml.item_type='car' ORDER BY ml.created_at DESC LIMIT 20")).fetchall()
    if not rows:
        await show(c,"🏷 <b>АВТОРЫНОК</b>\nПока нет объявлений. Выставь машину из гаража!",[("🚗 Гараж","garage")]); return
    lines=["🏷 <b>АВТОРЫНОК</b>"]; buttons=[]
    for lid,name,price,seller in rows:
        lines.append(f"🚘 {escape(name)} · {money(price)}\nПродавец: {escape(seller)}")
        buttons.append((f"Купить · {name[:16]} · {money(price)}",f"market_buy:{lid}"))
    await show(c,"\n".join(lines),buttons+[("🚗 Гараж","garage")])

@dp.callback_query(F.data.startswith("market_list:"))
async def market_list_car(c):
    try: _,raw_id,raw_percent=c.data.split(":"); car_id,percent=int(raw_id),int(raw_percent)
    except ValueError: await c.answer("Некорректная цена.",show_alert=True); return
    if percent != 90: await c.answer("Обычная продажа доступна только за 90% стоимости.",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        car=await (await con.execute("SELECT name,price FROM cars WHERE id=? AND user_id=?",(car_id,c.from_user.id))).fetchone()
        if not car:
            await con.rollback()
            await c.answer("Машина не найдена.",show_alert=True)
            return
        exists=await (await con.execute("SELECT 1 FROM market_listings WHERE item_type='car' AND item_id=?",(car_id,))).fetchone()
        auction=await (await con.execute("SELECT 1 FROM car_auctions WHERE car_id=? AND status='active'",(car_id,))).fetchone()
        trade_listing=await (await con.execute("SELECT 1 FROM trade_listings WHERE asset_type='car' AND asset_id=?",(car_id,))).fetchone()
        trade_auction=await (await con.execute("SELECT 1 FROM trade_auctions WHERE asset_type='car' AND asset_id=? AND status='active'",(car_id,))).fetchone()
        if exists or auction or trade_listing or trade_auction:
            await con.rollback()
            await c.answer("Машина уже выставлена на торги или рынок.",show_alert=True)
            return
        price=max(1000,car[1]*percent//100)
        await con.execute("INSERT INTO market_listings(seller_id,item_type,item_id,price,created_at) VALUES(?,?,?,?,?)",(c.from_user.id,"car",car_id,price,datetime.now().isoformat()))
        await con.commit()
    await show(c,f"🏷 <b>Объявление опубликовано!</b>\n{escape(car[0])} · {money(price)}",[("🏷 Авторынок","market"),("🚗 Гараж","garage")])

@dp.callback_query(F.data.startswith("market_buy:"))
async def market_buy(c):
    try: listing_id=int(c.data.split(":",1)[1])
    except ValueError: await c.answer("Ошибка объявления.",show_alert=True); return
    uid=c.from_user.id
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        listing=await (await con.execute("SELECT seller_id,item_id,price FROM market_listings WHERE id=? AND item_type='car'",(listing_id,))).fetchone()
        if not listing: await con.rollback(); await c.answer("Объявление уже продано.",show_alert=True); return
        seller_id,car_id,price=listing
        if seller_id==uid: await con.rollback(); await c.answer("Нельзя купить свою машину.",show_alert=True); return
        buyer=await (await con.execute("SELECT cash FROM players WHERE user_id=?",(uid,))).fetchone()
        car=await (await con.execute("SELECT name FROM cars WHERE id=? AND user_id=?",(car_id,seller_id))).fetchone()
        if not buyer or buyer[0]<price or not car:
            await con.rollback(); await c.answer("Недостаточно денег или машина недоступна.",show_alert=True); return
        await con.execute("UPDATE players SET cash=cash-? WHERE user_id=?",(price,uid))
        await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?",(price,seller_id))
        await con.execute("UPDATE cars SET user_id=? WHERE id=? AND user_id=?",(uid,car_id,seller_id))
        await con.execute("DELETE FROM market_listings WHERE id=?",(listing_id,))
        await con.commit()
    await show(c,f"🎉 <b>МАШИНА КУПЛЕНА!</b>\n{escape(car[0])} теперь в твоём гараже.\nЦена: {money(price)}",[("🚗 Гараж","garage"),("🏷 Авторынок","market")])


async def settle_auctions():
    """Закрывает истёкшие автомобильные аукционы, не теряя зарезервированные ставки."""
    now = datetime.now().isoformat()
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        expired = await (await con.execute(
            "SELECT id,seller_id,car_id,current_bid,bidder_id FROM car_auctions WHERE status='active' AND ends_at<=?",
            (now,)
        )).fetchall()
        for aid, seller, car_id, bid, winner in expired:
            if winner and bid > 0:
                seller_exists = await (await con.execute(
                    "SELECT 1 FROM players WHERE user_id=?", (seller,)
                )).fetchone()
                winner_exists = await (await con.execute(
                    "SELECT 1 FROM players WHERE user_id=?", (winner,)
                )).fetchone()
                owned = await (await con.execute(
                    "SELECT 1 FROM cars WHERE id=? AND user_id=?", (car_id, seller)
                )).fetchone()
                if seller_exists and winner_exists and owned:
                    await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (bid, seller))
                    await con.execute("UPDATE cars SET user_id=? WHERE id=? AND user_id=?", (winner, car_id, seller))
                elif winner_exists:
                    # If the car vanished or the seller account is unavailable,
                    # release the reserved bid instead of burning the winner's money.
                    await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (bid, winner))
            await con.execute("UPDATE car_auctions SET status='closed' WHERE id=?", (aid,))
        await con.commit()


@dp.callback_query(F.data == "auctions")
async def auctions(c):
    await settle_auctions()
    async with aiosqlite.connect(db.path) as con:
        rows = await (await con.execute(
            "SELECT a.id,c.name,a.start_price,a.current_bid,a.seller_id,a.bidder_id,a.ends_at,p.name "
            "FROM car_auctions a JOIN cars c ON c.id=a.car_id JOIN players p ON p.user_id=a.seller_id "
            "WHERE a.status='active' ORDER BY a.ends_at LIMIT 15"
        )).fetchall()
    if not rows:
        await show(c, "🔨 <b>АВТОАУКЦИОН</b>\nАктивных торгов нет. Выставь машину из гаража!", [("🚗 Гараж","garage")])
        return
    lines = ["🔨 <b>АВТОАУКЦИОН · 90 МИНУТ</b>"]
    buttons = []
    for aid, name, start, bid, seller, bidder, ends, seller_name in rows:
        current = bid or start
        remaining_minutes = max(0, int((datetime.fromisoformat(ends)-datetime.now()).total_seconds() // 60))
        lines.append(f"🚘 {escape(name)} · {money(current)}\nПродавец: {escape(seller_name)} · Осталось ~{remaining_minutes} мин.")
        if seller != c.from_user.id:
            next_bid = start if not bid else max(start, bid + max(1000, bid * 5 // 100))
            buttons.append((f"Ставка +5% · {money(next_bid)}", f"bid:{aid}"))
    await show(c, "\n".join(lines), buttons + [("🔄 Обновить","auctions"),("🚗 Гараж","garage")])

@dp.callback_query(F.data.startswith("auction_list:"))
async def auction_list(c):
    try:
        _, raw_id, raw_percent = c.data.split(":")
        car_id, percent = int(raw_id), int(raw_percent)
    except ValueError:
        await c.answer("Некорректный лот.", show_alert=True)
        return
    if percent not in (80, 90, 100):
        await c.answer("Недопустимая стартовая цена.", show_alert=True)
        return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        car = await (await con.execute("SELECT name,price FROM cars WHERE id=? AND user_id=?", (car_id,c.from_user.id))).fetchone()
        if not car:
            await con.rollback()
            await c.answer("Автомобиль не найден.", show_alert=True)
            return
        already = await (await con.execute("SELECT 1 FROM car_auctions WHERE car_id=? AND status='active'", (car_id,))).fetchone()
        market = await (await con.execute("SELECT 1 FROM market_listings WHERE item_type='car' AND item_id=?", (car_id,))).fetchone()
        trade_listing = await (await con.execute("SELECT 1 FROM trade_listings WHERE asset_type='car' AND asset_id=?", (car_id,))).fetchone()
        trade_auction = await (await con.execute("SELECT 1 FROM trade_auctions WHERE asset_type='car' AND asset_id=? AND status='active'", (car_id,))).fetchone()
        if already or market or trade_listing or trade_auction:
            await con.rollback()
            await c.answer("Сначала сними машину с другого объявления.", show_alert=True)
            return
        start_price = max(1000, car[1] * percent // 100)
        ends = (datetime.now() + timedelta(minutes=90)).isoformat()
        await con.execute(
            "INSERT INTO car_auctions(seller_id,car_id,start_price,ends_at) VALUES(?,?,?,?)",
            (c.from_user.id,car_id,start_price,ends)
        )
        await con.commit()
    await show(c, f"🔨 <b>АУКЦИОН СОЗДАН!</b>\n{escape(car[0])}\nСтартовая цена: {money(start_price)}\nТорги идут 90 минут.", [("🔨 Аукцион","auctions"),("🚗 Гараж","garage")])

@dp.callback_query(F.data.startswith("bid:"))
async def auction_bid(c):
    await settle_auctions()
    try:
        aid = int(c.data.split(":",1)[1])
    except ValueError:
        await c.answer("Некорректная ставка.", show_alert=True)
        return
    uid = c.from_user.id
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        row = await (await con.execute(
            "SELECT seller_id,start_price,current_bid,bidder_id,ends_at FROM car_auctions WHERE id=? AND status='active'", (aid,)
        )).fetchone()
        if not row:
            await con.rollback()
            await c.answer("Торги завершены.", show_alert=True)
            return
        seller,start,bid,old_bidder,ends = row
        if seller == uid or ends <= datetime.now().isoformat():
            await con.rollback()
            await c.answer("Ставка недоступна: проверь время торгов или выбери чужой лот.", show_alert=True)
            return
        amount = max(start, bid + max(1000, bid * 5 // 100))
        balance = await (await con.execute("SELECT cash FROM players WHERE user_id=?", (uid,))).fetchone()
        if not balance or balance[0] < amount:
            await con.rollback()
            await c.answer(f"Нужно {money(amount)} наличными.", show_alert=True)
            return
        await con.execute("UPDATE players SET cash=cash-? WHERE user_id=?", (amount,uid))
        if old_bidder and bid:
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (bid,old_bidder))
        await con.execute("UPDATE car_auctions SET current_bid=?,bidder_id=? WHERE id=?", (amount,uid,aid))
        await con.commit()
    await show(c, f"🔨 <b>СТАВКА ПРИНЯТА!</b>\nТвоя ставка: {money(amount)}\nДеньги удерживаются до окончания торгов.", [("🔨 Смотреть торги","auctions")])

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
    await show(c,f"⚙️ <b>НАСТРОЙКИ</b>\nИгрок: {escape(p['name'])}\nЭнергия: {p['energy']}/100 · +1 каждые 5 мин.\nЗдоровье: {p['health']}/100 · +1 каждые 15 мин.",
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
    await db.get_player(c.from_user.id)
    field = "energy" if c.data == "energy" else "health"
    cost = 2000 if field == "energy" else 3000
    label = "Энергия" if field == "energy" else "Здоровье"
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        cur = await con.execute(
            f"UPDATE players SET cash=cash-?, {field}=100 "
            f"WHERE user_id=? AND cash>=? AND {field}<100",
            (cost, c.from_user.id, cost)
        )
        if cur.rowcount == 0:
            row = await (await con.execute(
                f"SELECT cash, {field} FROM players WHERE user_id=?", (c.from_user.id,)
            )).fetchone()
            await con.rollback()
            if not row:
                await c.answer("Сначала нажми /start.", show_alert=True)
            elif row[1] >= 100:
                await c.answer(f"{label} уже полностью восстановлено.", show_alert=True)
            else:
                await c.answer("Недостаточно денег!", show_alert=True)
            return
        await con.commit()
    await show(c, f"✅ {label} полностью восстановлено за {money(cost)}!")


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
    today=date.today().isoformat()
    p=await db.get_player(uid)
    if not p:
        await c.answer("Сначала /start",show_alert=True); return
    async with aiosqlite.connect(db.path) as con:
        claimed=await (await con.execute(
            "SELECT quest_id FROM quest_claims WHERE user_id=? AND claimed_on=?", (uid,today)
        )).fetchall()
        chest=await (await con.execute(
            "SELECT 1 FROM daily_chests WHERE user_id=? AND opened_on=?", (uid,today)
        )).fetchone()
        games=await (await con.execute(
            "SELECT COUNT(*) FROM game_daily WHERE user_id=? AND played_on=?", (uid,today)
        )).fetchone()
        duel=await (await con.execute(
            "SELECT 1 FROM battles WHERE (attacker_id=? OR defender_id=?) AND date(created_at)=?", (uid,uid,today)
        )).fetchone()
    done={x[0] for x in claimed}
    worked=bool(p["last_work"] and datetime.fromtimestamp(p["last_work"]).date()==date.today())
    tasks=[
        ("work","💼 Отработать смену",1000,worked),
        ("level","⭐ Достичь 2 уровня",5000,p["level"]>=2),
        ("chest","🎁 Открыть ежедневный сундук",2000,bool(chest)),
        ("game","🕹️ Сыграть в мини-игру",2500,games[0]>=1),
        ("duel","⚔️ Провести дуэль",4000,bool(duel)),
    ]
    rows=[]
    completed=0
    for qid,label,reward,ready in tasks:
        status="✅ Забрано" if qid in done else ("🎁 Забрать" if ready else "🔒 Не выполнено")
        if qid in done: completed+=1
        rows.append((f"{label} · {money(reward)} · {status}",f"quest:{qid}"))
    await show(c,f"🎯 <b>ЕЖЕДНЕВНЫЕ ЗАДАНИЯ</b>\nВыполняй задания и забирай награды!\n\n📋 Выполнено: {completed}/5",rows)

@dp.callback_query(F.data.startswith("quest:"))
async def quest_claim(c):
    qid=c.data.split(":",1)[1]
    uid=c.from_user.id
    today=date.today().isoformat()
    p=await db.get_player(uid)
    if not p:
        await c.answer("Сначала /start",show_alert=True); return
    worked=bool(p["last_work"] and datetime.fromtimestamp(p["last_work"]).date()==date.today())
    async with aiosqlite.connect(db.path) as con:
        if qid=="chest":
            ready=bool(await (await con.execute(
                "SELECT 1 FROM daily_chests WHERE user_id=? AND opened_on=?", (uid,today)
            )).fetchone())
        elif qid=="game":
            ready=(await (await con.execute(
                "SELECT COUNT(*) FROM game_daily WHERE user_id=? AND played_on=?", (uid,today)
            )).fetchone())[0]>=1
        elif qid=="duel":
            ready=bool(await (await con.execute(
                "SELECT 1 FROM battles WHERE (attacker_id=? OR defender_id=?) AND date(created_at)=?", (uid,uid,today)
            )).fetchone())
        elif qid=="work": ready=worked
        elif qid=="level": ready=p["level"]>=2
        else:
            await c.answer("Задание не найдено.",show_alert=True); return
        rewards={"work":1000,"level":5000,"chest":2000,"game":2500,"duel":4000}
        if not ready:
            await c.answer("Задание ещё не выполнено!",show_alert=True); return
        try:
            await con.execute("BEGIN IMMEDIATE")
            await con.execute("INSERT INTO quest_claims VALUES(?,?,?)",(uid,qid,today))
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?",(rewards[qid],uid))
            await con.commit()
        except aiosqlite.IntegrityError:
            await con.rollback()
            await c.answer("Награда за это задание уже получена сегодня!",show_alert=True); return
    await show(c,f"🎉 <b>ЗАДАНИЕ ВЫПОЛНЕНО!</b>\n💰 Получено: {money(rewards[qid])}",[("🎯 Другие задания","quests")])

@dp.callback_query(F.data == "games")
async def games(c):
    await show(c,
        "🕹️ <b>АРКАДНЫЙ КЛУБ MONEY LIFE</b>\n"
        "Выбирай испытание, проверяй удачу и забирай награды!\n"
        "Каждую мини-игру можно пройти один раз в день. Попытки независимые.",
        [("🎲 Удачный кубик · до 2 500 ₽","game:dice"),
         ("🧠 Викторина дня · 4 000 ₽","game:quiz"),
         ("🍀 Лотерея · джекпот 10 000 ₽","game:lottery"),
         ("✊ Камень, ножницы, бумага","mini:rps"),
         ("🗝️ Охота за сокровищами","mini:treasure"),
         ("🎯 Угадай число","mini:guess"),
         ("🧭 Экспедиция · до 30 000 ₽","expedition")])

@dp.callback_query(F.data.startswith("game:"))
async def play_game(c):
    gid = c.data.split(":", 1)[1]
    uid = c.from_user.id
    today = date.today().isoformat()
    rewards = {"dice": 2500, "quiz": 4000, "lottery": 10000}
    if gid not in rewards:
        await c.answer("Игра не найдена.", show_alert=True)
        return
    if gid == "quiz":
        await show(c, "🧠 <b>ВОПРОС ДНЯ</b>\nСколько будет 12 × 8?",
                   [("86", "gameanswer:wrong"), ("96", "gameanswer:right"), ("108", "gameanswer:wrong")])
        return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        try:
            await con.execute("INSERT INTO game_daily(user_id,game_id,played_on) VALUES(?,?,?)", (uid, gid, today))
        except aiosqlite.IntegrityError:
            await con.rollback()
            await c.answer("Эта игра уже сыграна сегодня. Возвращайся завтра!", show_alert=True)
            return
        won = random.random() < (0.5 if gid == "dice" else 0.12)
        reward = rewards[gid] if won else 0
        if gid == "dice":
            result = "🎉 Кубик на твоей стороне!" if won else "😅 Не повезло. Попробуй завтра."
        else:
            result = "🍀 Джекпот! Ты выиграл лотерею!" if won else "🎟️ Билет не выиграл. Попробуй завтра."
        if reward:
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (reward, uid))
        await con.commit()
    await show(c, result + (f"\nНаграда: {money(reward)}" if reward else ""), [("🕹️ Другие игры", "games")])

@dp.callback_query(F.data.startswith("gameanswer:"))
async def game_answer(c):
    uid=c.from_user.id; today=date.today().isoformat()
    async with aiosqlite.connect(db.path) as con:
        # Claim is unique per player/day; the database key prevents replay.
        try:
            await con.execute("INSERT INTO game_daily(user_id,game_id,played_on) VALUES(?,?,?)",(uid,"quiz",today))
        except aiosqlite.IntegrityError:
            await c.answer("Викторина уже пройдена сегодня.",show_alert=True); return
        won=c.data.endswith("right")
        reward=4000 if won else 0
        if reward: await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?",(reward,uid))
        await con.commit()
    await show(c,("✅ Верно!" if won else "❌ Неверно. Правильный ответ — 96.")+(f"\nНаграда: {money(reward)}" if reward else ""),
               [("🕹️ Другие игры","games")])

@dp.callback_query(F.data == "expedition")
async def expedition_menu(c: CallbackQuery):
    await show(c,
        "🧭 <b>ЭКСПЕДИЦИЯ MONEY LIFE</b>\n\n"
        "Выбери маршрут. Каждый день доступна одна экспедиция.\n"
        "🌲 Лес — безопаснее, награда до 8 000 ₽.\n"
        "🏜 Пустыня — риск выше, награда до 18 000 ₽.\n"
        "🚀 Заброшенная станция — опасно, но можно найти 30 000 ₽.",
        [("🌲 Лесной маршрут", "expedition:forest"),
         ("🏜 Пустынный маршрут", "expedition:desert"),
         ("🚀 Космическая станция", "expedition:space")])

@dp.callback_query(F.data.startswith("expedition:"))
async def expedition_run(c: CallbackQuery):
    route = c.data.split(":")[-1]
    routes = {
        "forest": ("🌲 Лес", [(0.55, 5000), (0.30, 8000), (0.15, 0)]),
        "desert": ("🏜 Пустыня", [(0.45, 8000), (0.25, 18000), (0.30, 0)]),
        "space": ("🚀 Космическая станция", [(0.35, 12000), (0.20, 30000), (0.45, 0)]),
    }
    if route not in routes:
        await c.answer("Маршрут не найден.", show_alert=True)
        return
    uid, today = c.from_user.id, date.today().isoformat()
    title, outcomes = routes[route]
    roll = random.random()
    cumulative = 0.0
    reward = 0
    for probability, amount in outcomes:
        cumulative += probability
        if roll <= cumulative:
            reward = amount
            break
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        try:
            await con.execute(
                "INSERT INTO game_daily(user_id,game_id,played_on) VALUES(?,?,?)",
                (uid, "expedition", today)
            )
        except aiosqlite.IntegrityError:
            await con.rollback()
            await c.answer("🧭 Сегодня ты уже был в экспедиции. Новые маршруты откроются завтра!", show_alert=True)
            return
        if reward:
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (reward, uid))
        await con.commit()
    if reward:
        result = f"🎉 Ты успешно прошёл маршрут!\n💰 Найдено: <b>{money(reward)}</b>"
    else:
        result = "🌪 Экспедиция оказалась опасной. Ты вернулся без добычи, но получил опыт!"
        await add_xp(uid, 15)
    await show(c, f"{title}\n\n{result}",
               [("🧭 Вернуться к экспедициям", "expedition"),
                ("🕹️ Другие игры", "games")])

@dp.callback_query(F.data.startswith("mini:"))
async def mini_games(c: CallbackQuery):
    parts = c.data.split(":")
    if len(parts) < 2:
        await c.answer("Игра не найдена.", show_alert=True)
        return
    game = parts[1]
    uid = c.from_user.id
    today = date.today().isoformat()
    if game == "rps" and len(parts) == 2:
        await show(c, "✊ <b>КАМЕНЬ, НОЖНИЦЫ, БУМАГА</b>\nВыбери свой ход. Победа принесёт 6 500 ₽, ничья — 1 500 ₽.",
                   [("✊ Камень", "mini:rps:rock"), ("✌️ Ножницы", "mini:rps:scissors"), ("📄 Бумага", "mini:rps:paper")])
        return
    if game == "treasure" and len(parts) == 2:
        await show(c, "🗝️ <b>ОХОТА ЗА СОКРОВИЩАМИ</b>\nПеред тобой три сундука. В одном спрятан приз 12 000 ₽. Какой откроешь?",
                   [("📦 Сундук №1", "mini:treasure:1"), ("🎁 Сундук №2", "mini:treasure:2"), ("💎 Сундук №3", "mini:treasure:3")])
        return
    if game == "guess" and len(parts) == 2:
        await show(c, "🎯 <b>УГАДАЙ ЧИСЛО</b>\nКомпьютер загадал число от 1 до 3. Угадай — получишь 9 000 ₽!",
                   [("1️⃣", "mini:guess:1"), ("2️⃣", "mini:guess:2"), ("3️⃣", "mini:guess:3")])
        return
    if game not in {"rps", "treasure", "guess"} or len(parts) != 3:
        await c.answer("Такого испытания нет.", show_alert=True)
        return
    choice = parts[2]
    if game == "rps" and choice not in {"rock", "scissors", "paper"}:
        await c.answer("Неверный ход.", show_alert=True)
        return
    if game in {"treasure", "guess"} and choice not in {"1", "2", "3"}:
        await c.answer("Выбери один из трёх вариантов.", show_alert=True)
        return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        try:
            await con.execute("INSERT INTO game_daily(user_id,game_id,played_on) VALUES(?,?,?)",
                              (uid, "mini_" + game, today))
        except aiosqlite.IntegrityError:
            await con.rollback()
            await c.answer("Эта мини-игра уже пройдена сегодня. Попробуй завтра!", show_alert=True)
            return
        reward = 0
        if game == "rps":
            bot_choice = random.choice(("rock", "scissors", "paper"))
            icons = {"rock": "✊ Камень", "scissors": "✌️ Ножницы", "paper": "📄 Бумага"}
            beats = {"rock": "scissors", "scissors": "paper", "paper": "rock"}
            if choice == bot_choice:
                reward, result = 1500, "🤝 Ничья! Тебе начислен небольшой приз."
            elif beats[choice] == bot_choice:
                reward, result = 6500, "🏆 Ты победил! Отличный ход!"
            else:
                result = "😅 Компьютер оказался хитрее. В следующий раз повезёт!"
            details = f"Твой ход: {icons[choice]}\nХод компьютера: {icons[bot_choice]}\n"
        elif game == "treasure":
            lucky = str(random.randint(1, 3))
            reward = 12000 if choice == lucky else 0
            result = "💎 Ты нашёл сокровище!" if reward else f"📦 В сундуке №{choice} пусто. Сокровище было в другом сундуке."
            details = f"Счастливый сундук: №{lucky}\n"
        else:
            secret = str(random.randint(1, 3))
            reward = 9000 if choice == secret else 0
            result = "🎯 Попадание! Ты угадал число!" if reward else "🙈 Не угадал! Попробуй ещё раз завтра."
            details = f"Загаданное число: {secret}\n"
        if reward:
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (reward, uid))
        await con.commit()
    await show(c, f"🎮 <b>ИСПЫТАНИЕ ЗАВЕРШЕНО</b>\n\n{result}\n{details}💰 Награда: <b>{money(reward)}</b>",
               [("🕹️ Вернуться в аркадный клуб", "games"), ("👤 Мой профиль", "profile")])


@dp.callback_query(F.data == "casino")
async def casino(c):
    async with aiosqlite.connect(db.path) as con:
        pool = (await (await con.execute("SELECT balance FROM casino_jackpot WHERE id=1")).fetchone() or (0,))[0]
    await show(c,
        f"🎰 <b>КАЗИНО MONEY LIFE</b>\nТолько виртуальные деньги. Выбирай игру!\n\n💎 Общий джекпот: <b>{money(pool)}</b>",
        [("🎲 Кости — x2","casino:dice"),("🪙 Монетка — x1.9","casino:coin"),
         ("🎰 Слоты — до x2 + джекпот","casino:slots"),("🔴 Рулетка — x3 / x12","casino:roulette"),
         ("🃏 Блэкджек — x2","casino:blackjack"),
         ("🎁 Ежедневный бонус казино","casino_daily"),
         ("🏆 Рейтинг игроков казино","casino_top"),
         ("💎 VIP-клуб","vip")])

@dp.callback_query(F.data == "casino_daily")
async def casino_daily(c):
    uid, today = c.from_user.id, date.today().isoformat()
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        row = await (await con.execute(
            "SELECT p.vip, d.claimed_on FROM players p LEFT JOIN casino_daily_claims d ON d.user_id=p.user_id WHERE p.user_id=?",
            (uid,)
        )).fetchone()
        if not row:
            await con.rollback()
            await c.answer("Сначала нажми /start", show_alert=True)
            return
        vip, claimed = row
        if claimed == today:
            await con.rollback()
            await c.answer("🎁 Бонус уже забран. Возвращайся завтра!", show_alert=True)
            return
        reward = 5_000 * (100 + VIP_BONUS.get(vip or "none", 0)) // 100
        await con.execute(
            "INSERT INTO casino_daily_claims(user_id,claimed_on) VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET claimed_on=excluded.claimed_on",
            (uid, today)
        )
        await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (reward, uid))
        await con.commit()
    await show(c,
        f"🎁 <b>ЕЖЕДНЕВНЫЙ БОНУС КАЗИНО</b>\nПолучено: <b>{money(reward)}</b>\nVIP-бонус учтён. Забирай награду снова завтра!",
        [("🎰 В казино","casino"),("💎 Улучшить VIP","vip")])

@dp.callback_query(F.data == "casino_top")
async def casino_top(c):
    async with aiosqlite.connect(db.path) as con:
        rows = await (await con.execute("""
            SELECT p.name, COUNT(h.id) AS rounds,
                   COALESCE(SUM(h.result-h.bet),0) AS net,
                   COALESCE(SUM(CASE WHEN h.result>h.bet THEN 1 ELSE 0 END),0) AS wins
            FROM players p JOIN casino_history h ON h.user_id=p.user_id
            GROUP BY p.user_id ORDER BY net DESC, wins DESC LIMIT 10
        """)).fetchall()
        own = await (await con.execute(
            "SELECT COUNT(*), COALESCE(SUM(result-bet),0) FROM casino_history WHERE user_id=?",
            (c.from_user.id,)
        )).fetchone()
    lines = ["🏆 <b>ТОП ИГРОКОВ КАЗИНО</b>", "Рейтинг по чистому результату:"]
    if not rows:
        lines.append("Пока нет сыгранных раундов.")
    for i, (name, rounds, net, wins) in enumerate(rows, 1):
        sign = "+" if net >= 0 else ""
        lines.append(f"{i}. {escape(str(name))} — {sign}{money(net)} · {wins} побед · {rounds} игр")
    lines.append(f"\nТвоя статистика: {own[0]} игр · {'+' if own[1]>=0 else ''}{money(own[1])}")
    await show(c, "\n".join(lines), [("🎰 В казино","casino"),("💎 VIP-клуб","vip")])

@dp.callback_query(F.data.startswith("casino:"))
async def casino_choose(c, state: FSMContext):
    game=c.data.split(":",1)[1]
    if game not in ("dice","coin","slots","roulette","blackjack"):
        await c.answer("Игра не найдена",show_alert=True); return
    rows=[(f"Поставить {money(n)}",f"casino_bet:{game}:{n}") for n in (500,1000,5000,10000,25000)]
    rows.append(("✏️ Ввести свою сумму",f"casino_custom:{game}"))
    await show(c,"💵 <b>ВЫБЕРИ СТАВКУ</b>\nИли введи свою сумму:",rows)

@dp.callback_query(F.data.startswith("casino_custom:"))
async def casino_custom_bet(c, state: FSMContext):
    game=c.data.split(":",1)[1]
    if game not in ("dice","coin","slots","roulette","blackjack"):
        await c.answer("Игра не найдена",show_alert=True); return
    CUSTOM_CASINO_PENDING[c.from_user.id] = game
    await state.clear()
    # ForceReply нужен в группах: Telegram Privacy Mode не передаёт боту
    # обычные сообщения участников, но передаёт ответы на сообщение бота.
    await c.answer("Жду сумму ставки")
    await c.message.answer(
        "✏️ <b>СВОЯ СТАВКА</b>\n"
        "Ответь на это сообщение суммой от 1 до 1 000 000 000 ₽.\n"
        "Например: <code>25000</code>",
        reply_markup=ForceReply(
            selective=False,
            input_field_placeholder="Введи сумму, например 25000"
        )
    )

@dp.message(CasinoBetState.waiting)
async def casino_custom_amount(m: Message, state: FSMContext):
    raw=(m.text or "").replace(" ","").replace("_","")
    if not raw.isdigit() or not (1 <= int(raw) <= 1_000_000_000):
        await m.answer("⛔ Введи целое число от 1 до 1 000 000 000 ₽.")
        return
    data=await state.get_data()
    game=data.get("casino_game")
    await state.clear()
    await run_casino_round(m, m.from_user.id, game, int(raw))

@dp.callback_query(F.data.startswith("casino_bet:"))
async def casino_play(c):
    try:
        _, game, raw = c.data.split(":")
        bet = int(raw)
    except Exception:
        await c.answer("Ошибка ставки", show_alert=True)
        return
    if game not in ("dice","coin","slots","roulette","blackjack") or not (1 <= bet <= 1_000_000_000):
        await c.answer("Недопустимая ставка", show_alert=True)
        return
    await run_casino_round(c.message, c.from_user.id, game, bet, c)

async def run_casino_round(message, uid: int, game: str, bet: int, callback=None):
    if game not in ("dice","coin","slots","roulette","blackjack") or not (1 <= bet <= 1_000_000_000):
        if callback: await callback.answer("Недопустимая ставка",show_alert=True)
        else: await message.answer("⛔ Недопустимая ставка.")
        return
    if not await db.remove_money(uid, bet):
        if callback: await callback.answer("Недостаточно наличных!",show_alert=True)
        else: await message.answer("Недостаточно наличных для такой ставки.")
        return
    if callback: await callback.answer("🎮 Игра начинается!")
    jackpot_contribution = max(1, bet * 2 // 100)
    async with aiosqlite.connect(db.path) as con:
        await con.execute("UPDATE casino_jackpot SET balance=balance+? WHERE id=1", (jackpot_contribution,))
        await con.commit()

    jackpot_eligible = False
    if game == "dice":
        player_roll = await message.answer_dice(emoji="🎲")
        house_roll = await message.answer_dice(emoji="🎲")
        x, y = player_roll.dice.value, house_roll.dice.value
        multiplier = 2 if x > y else (1 if x == y else 0)
        detail = f"🎲 Твой бросок: {x}\n🎲 Казино: {y}"
    elif game == "coin":
        flip = await message.answer("🪙 Монета подбрасывается...")
        for frame in ("🪙  ◉", "◉  🪙", "🪙  ◉"):
            await flip.edit_text(frame)
            await asyncio.sleep(0.45)
        won = random.random() < 0.5
        multiplier = 1.9 if won else 0
        await flip.edit_text("🪙 Орёл!" if won else "🪙 Решка!")
        detail = "🪙 Монетка остановилась."
    elif game == "slots":
        # Нативная анимация Telegram; комбинацию и выплату читаем из одного dice.value.
        slot_spin = await message.answer_dice(emoji="🎰")
        value = slot_spin.dice.value
        # Telegram кодирует три барабана тремя цифрами base-4 (0..3).
        # Порядок символов: BAR, виноград, лимон, семёрка.
        slot_symbols = ("🟦","🍇","🍋","7️⃣")
        reels = [
            slot_symbols[(value - 1) & 3],
            slot_symbols[((value - 1) >> 2) & 3],
            slot_symbols[((value - 1) >> 4) & 3],
        ]
        if value == 64:
            reels = ["7️⃣","7️⃣","7️⃣"]
        if reels[0] == reels[1] == reels[2]:
            multiplier = 2
            jackpot_eligible = True
            slot_result = "🔥 ТРИ ОДИНАКОВЫХ! Выплата x2 + шанс на прогрессивный джекпот!"
        elif len(set(reels)) == 2:
            multiplier = 1.5
            slot_result = "✨ ДВА ОДИНАКОВЫХ! ВЫИГРЫШ x1.5 — ставка возвращена и ещё 50% сверху!"
        else:
            multiplier = 0
            slot_result = "😔 ТРИ РАЗНЫХ! Ставка проиграна."
        detail = f"🎰 Барабаны остановились!\n{' | '.join(reels)}\n{slot_result}"
    elif game == "roulette":
        wheel = await message.answer("🎡 Рулетка вращается...")
        for frame in ("🎡 🔴 ⚫ 🔴","🔴 🎡 ⚫ 🔴","⚫ 🔴 🎡 ⚫","🔴 ⚫ 🔴 🎡"):
            await wheel.edit_text(frame)
            await asyncio.sleep(0.35)
        number = random.randint(0,36)
        multiplier = 12 if number == 7 else (3 if number in (17,27) else 0)
        await wheel.edit_text(f"🎡 Выпало число: {number}")
        detail = f"🎡 Результат рулетки: {number}"
    else:
        cards = await message.answer("🃏 🂠  🂠  🂠")
        await asyncio.sleep(0.8)
        player, dealer = random.randint(16,21), random.randint(17,21)
        await cards.edit_text(f"🃏 Твои карты: {player}\n🂠 Дилер: {dealer}")
        multiplier = 2 if player > dealer else (1 if player == dealer else 0)
        detail = f"🃏 Ты: {player}\nДилер: {dealer}"

    prize = int(bet * multiplier)
    jackpot_win = 0
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        if jackpot_eligible and random.random() < 0.035:
            pool_row = await (await con.execute("SELECT balance FROM casino_jackpot WHERE id=1")).fetchone()
            jackpot_win = int(pool_row[0]) if pool_row else 0
            if jackpot_win:
                await con.execute("UPDATE casino_jackpot SET balance=0 WHERE id=1")
        total_return = prize + jackpot_win
        if total_return:
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (total_return, uid))
        await con.execute("INSERT INTO casino_history(user_id,game,bet,result,created_at) VALUES(?,?,?,?,?)",
                          (uid,game,bet,total_return,datetime.now().isoformat()))
        await con.commit()
    outcome = "🏆 Выигрыш!" if prize > bet else ("🤝 Ничья!" if prize == bet else "😔 Не повезло.")
    jackpot_line = f"\n💎 ПРОГРЕССИВНЫЙ ДЖЕКПОТ: +{money(jackpot_win)}!" if jackpot_win else ""
    if game == "slots":
        net = prize + jackpot_win - bet
        net_line = f"\nЧистый итог: {' +' if net >= 0 else ''}{money(net)}"
        result_text = detail + f"\nСтавка: {money(bet)}\nВыплата: {money(prize)}{jackpot_line}{net_line}\n{outcome}"
    else:
        result_text = detail + f"\nСтавка: {money(bet)}\nВозврат: {money(prize)}{jackpot_line}\n{outcome}"
    rows=[("🔁 Ещё раунд",f"casino:{game}"),("🎰 Все игры","casino")]
    await message.answer(result_text,reply_markup=kb(rows,back=True))

@dp.callback_query(F.data == "robbery")
async def robbery(c):
    await show(c,"🥷 <b>РИСКОВАННОЕ ДЕЛО</b>\nПопытка может принести деньги, но при провале ты заплатишь штраф. Розыск растёт.",
               [("Попытать удачу · 1 000 ₽","robbery:small"),("Крупное дело · 10 000 ₽","robbery:big")])

@dp.callback_query(F.data.startswith("robbery:"))
async def robbery_run(c):
    kind = c.data.split(":", 1)[1]
    if kind not in ("small", "big"):
        await c.answer("Вид задания не найден.", show_alert=True)
        return
    uid = c.from_user.id
    cost = 1000 if kind == "small" else 10000
    today = date.today().isoformat()
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        attempts = (await (await con.execute(
            "SELECT COUNT(*) FROM robberies WHERE user_id=? AND substr(created_at,1,10)=?", (uid, today)
        )).fetchone())[0]
        if attempts >= 5:
            await con.rollback()
            await c.answer("🥷 На сегодня лимит: 5 криминальных дел. Возвращайся завтра.", show_alert=True)
            return
        debit = await con.execute("UPDATE players SET cash=cash-? WHERE user_id=? AND cash>=?", (cost, uid, cost))
        if debit.rowcount != 1:
            await con.rollback()
            await c.answer("Не хватает денег на подготовку!", show_alert=True)
            return
        success = random.random() < (0.65 if kind == "small" else 0.4)
        reward = random.randint(cost * 2, cost * 4) if success else 0
        if success:
            await con.execute("UPDATE players SET cash=cash+?,reputation=reputation+2,wanted=MIN(wanted+5,100) WHERE user_id=?", (reward, uid))
        else:
            await con.execute("UPDATE players SET health=MAX(health-15,0),wanted=MIN(wanted+15,100) WHERE user_id=?", (uid,))
        await con.execute(
            "INSERT INTO robberies(user_id,robbery_type,reward,success,created_at) VALUES(?,?,?,?,?)",
            (uid, kind, reward, int(success), datetime.now().isoformat())
        )
        await con.commit()
    await show(c, (f"💰 Успех! Добыча: {money(reward)}" if success else "🚔 Провал! Потеряно время и 15 здоровья. Розыск вырос."))

@dp.callback_query(F.data == "battles")
async def battles(c):
    if c.message.chat.type not in ("group", "supergroup"):
        await c.answer("⚔️ Дуэли доступны в общей группе с ботом.", show_alert=True)
        return
    async with aiosqlite.connect(db.path) as con:
        players = await (await con.execute(
            "SELECT p.user_id,p.name FROM players p "
            "JOIN group_members gm ON gm.user_id=p.user_id "
            "WHERE gm.chat_id=? AND p.user_id<>? "
            "ORDER BY p.cash+p.bank DESC LIMIT 30",
            (c.message.chat.id, c.from_user.id)
        )).fetchall()
    rows = [(f"⚔️ Вызвать {p[1]}", f"duel:challenge:{p[0]}") for p in players]
    await show(c, "⚔️ <b>АРЕНА ДУЭЛЕЙ</b>\n\nВыбери игрока и отправь вызов в эту группу. Он сможет принять или отклонить дуэль.\n\n🏆 Победитель получит 8 000 ₽, проигравший — 1 000 ₽. Оба потратят 10 энергии.", rows or [("Пока нет соперников", "main_menu")])


@dp.callback_query(F.data.startswith("duel:challenge:"))
async def duel_challenge(c):
    uid = c.from_user.id
    try:
        opponent = int(c.data.rsplit(":", 1)[1])
    except (ValueError, IndexError):
        await c.answer("Игрок не найден.", show_alert=True)
        return
    if c.message.chat.type not in ("group", "supergroup"):
        await c.answer("Вызовы доступны только в общей группе.", show_alert=True)
        return
    if opponent == uid:
        await c.answer("Нельзя вызвать самого себя.", show_alert=True)
        return
    challenger, defender = await db.get_player(uid), await db.get_player(opponent)
    if not challenger or not defender:
        await c.answer("Игрок ещё не зарегистрирован. Нажмите /start.", show_alert=True)
        return
    now = datetime.now()
    today = now.date().isoformat()
    cutoff = (now - timedelta(minutes=10)).isoformat()
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        await con.execute("UPDATE duel_requests SET status='expired' WHERE status='pending' AND created_at<?", (cutoff,))
        members = (await (await con.execute(
            "SELECT COUNT(*) FROM group_members WHERE chat_id=? AND user_id IN (?,?)",
            (c.message.chat.id, uid, opponent)
        )).fetchone())[0]
        if members != 2:
            await con.rollback()
            await c.answer("Оба игрока должны вступить в игру этого чата через /join.", show_alert=True)
            return
        current = await (await con.execute(
            "SELECT user_id,energy FROM players WHERE user_id IN (?,?)", (uid, opponent)
        )).fetchall()
        energy = {row[0]: row[1] for row in current}
        if len(energy) != 2 or energy[uid] < 10 or energy[opponent] < 10:
            await con.rollback()
            await c.answer("Для дуэли обоим нужно минимум 10 энергии.", show_alert=True)
            return
        for player_id in (uid, opponent):
            played = (await (await con.execute(
                "SELECT COUNT(*) FROM battles WHERE date(created_at)=? AND (attacker_id=? OR defender_id=?)",
                (today, player_id, player_id)
            )).fetchone())[0]
            if played >= 3:
                await con.rollback()
                await c.answer("Один игрок может провести не больше 3 дуэлей в день.", show_alert=True)
                return
        active = await (await con.execute(
            "SELECT id FROM duel_requests WHERE status='pending' AND chat_id=? AND challenger_id=? AND defender_id=?",
            (c.message.chat.id, uid, opponent)
        )).fetchone()
        if active:
            await con.rollback()
            await c.answer("Ты уже отправил этому игроку вызов.", show_alert=True)
            return
        cur = await con.execute(
            "INSERT INTO duel_requests(chat_id,challenger_id,defender_id,status,created_at) VALUES(?,?,?,'pending',?)",
            (c.message.chat.id, uid, opponent, now.isoformat())
        )
        duel_id = cur.lastrowid
        await con.commit()
    buttons = InlineKeyboardBuilder()
    buttons.button(text="⚔️ Принять дуэль", callback_data=f"duel:accept:{duel_id}")
    buttons.button(text="❌ Отклонить", callback_data=f"duel:decline:{duel_id}")
    buttons.adjust(2)
    await c.message.answer(
        f"⚔️ <b>НОВЫЙ ВЫЗОВ!</b>\n\n{escape(challenger['name'])} вызывает {escape(defender['name'])} на дуэль!\n\n🏆 Победитель: 8 000 ₽\n🎁 Проигравший: 1 000 ₽\n⚡ Цена участия: 10 энергии каждому.\n⏳ Вызов действует 10 минут. Ответить может только вызванный игрок.",
        reply_markup=buttons.as_markup())
    await c.answer("Вызов отправлен!")

@dp.callback_query(F.data.startswith("duel:decline:"))
async def duel_decline(c):
    try:
        duel_id = int(c.data.rsplit(":", 1)[1])
    except (ValueError, IndexError):
        await c.answer("Вызов не найден.", show_alert=True)
        return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        row = await (await con.execute(
            "SELECT defender_id,status,created_at FROM duel_requests WHERE id=?", (duel_id,)
        )).fetchone()
        if not row or row[0] != c.from_user.id or row[1] != "pending":
            await con.rollback()
            await c.answer("Вызов закрыт или адресован не тебе.", show_alert=True)
            return
        if datetime.now() - datetime.fromisoformat(row[2]) > timedelta(minutes=10):
            await con.execute("UPDATE duel_requests SET status='expired' WHERE id=? AND status='pending'", (duel_id,))
            await con.commit()
            await c.message.edit_text("⌛ Время вызова истекло.")
            await c.answer()
            return
        changed = await con.execute(
            "UPDATE duel_requests SET status='declined',resolved_at=? WHERE id=? AND defender_id=? AND status='pending'",
            (datetime.now().isoformat(), duel_id, c.from_user.id)
        )
        if changed.rowcount != 1:
            await con.rollback()
            await c.answer("Вызов уже обработан.", show_alert=True)
            return
        await con.commit()
    await c.message.edit_text("❌ <b>Вызов отклонён.</b>")
    await c.answer("Вызов отклонён.")

@dp.callback_query(F.data.startswith("duel:accept:"))
async def duel_accept(c):
    try:
        duel_id = int(c.data.rsplit(":", 1)[1])
    except (ValueError, IndexError):
        await c.answer("Вызов не найден.", show_alert=True)
        return
    request = None
    async with aiosqlite.connect(db.path) as con:
        request = await (await con.execute(
            "SELECT challenger_id,defender_id FROM duel_requests WHERE id=?", (duel_id,)
        )).fetchone()
    if request:
        await db.get_player(request[0])
        await db.get_player(request[1])
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        row = await (await con.execute(
            "SELECT challenger_id,defender_id,status,created_at FROM duel_requests WHERE id=?", (duel_id,)
        )).fetchone()
        if not row or row[1] != c.from_user.id or row[2] != "pending":
            await con.rollback()
            await c.answer("Вызов закрыт или адресован не тебе.", show_alert=True)
            return
        attacker, defender, _, created = row
        if datetime.now() - datetime.fromisoformat(created) > timedelta(minutes=10):
            await con.execute("UPDATE duel_requests SET status='expired' WHERE id=? AND status='pending'", (duel_id,))
            await con.commit()
            await c.message.edit_text("⌛ Время вызова истекло.")
            await c.answer()
            return
        players = await (await con.execute(
            "SELECT user_id,name,energy,strength,defense FROM players WHERE user_id IN (?,?)", (attacker, defender)
        )).fetchall()
        data = {p[0]: p for p in players}
        if attacker not in data or defender not in data or data[attacker][2] < 10 or data[defender][2] < 10:
            await con.execute("UPDATE duel_requests SET status='cancelled',resolved_at=? WHERE id=?", (datetime.now().isoformat(), duel_id))
            await con.commit()
            await c.message.edit_text("⚡ Дуэль отменена: одному из игроков не хватает энергии.")
            await c.answer()
            return
        today = date.today().isoformat()
        for player_id in (attacker, defender):
            played = (await (await con.execute(
                "SELECT COUNT(*) FROM battles WHERE date(created_at)=? AND (attacker_id=? OR defender_id=?)",
                (today, player_id, player_id)
            )).fetchone())[0]
            if played >= 3:
                await con.execute(
                    "UPDATE duel_requests SET status='cancelled',resolved_at=? WHERE id=?",
                    (datetime.now().isoformat(), duel_id)
                )
                await con.commit()
                await c.message.edit_text("⚔️ Лимит дуэлей на сегодня достигнут одним из игроков.")
                await c.answer()
                return
        p1, p2 = data[attacker], data[defender]
        power1 = p1[3] + p1[4] + random.randint(1, 30)
        power2 = p2[3] + p2[4] + random.randint(1, 30)
        winner = attacker if power1 >= power2 else defender
        loser = defender if winner == attacker else attacker
        await con.execute("UPDATE players SET energy=energy-10 WHERE user_id IN (?,?) AND energy>=10", (attacker, defender))
        await con.execute("UPDATE players SET cash=cash+8000,reputation=reputation+3 WHERE user_id=?", (winner,))
        await con.execute("UPDATE players SET cash=cash+1000 WHERE user_id=?", (loser,))
        await con.execute(
            "INSERT INTO battles(attacker_id,defender_id,winner_id,reward,created_at) VALUES(?,?,?,?,?)",
            (attacker, defender, winner, 8000, datetime.now().isoformat())
        )
        await con.execute(
            "UPDATE duel_requests SET status='accepted',resolved_at=? WHERE id=? AND status='pending'",
            (datetime.now().isoformat(), duel_id)
        )
        await con.commit()
    winner_name, loser_name = escape(data[winner][1]), escape(data[loser][1])
    result = f"🏆 <b>ДУЭЛЬ ОКОНЧЕНА!</b>\n\n⚔️ {escape(p1[1])} против {escape(p2[1])}\n💥 Сила: {power1} : {power2}\n\n👑 Победитель: <b>{winner_name}</b> · +8 000 ₽\n🥈 Второй игрок: {loser_name} · +1 000 ₽\n⚡ Оба потратили 10 энергии."
    await c.message.edit_text(result)
    await c.answer("Дуэль завершена!")

@dp.callback_query(F.data == "races")
async def races(c):
    async with aiosqlite.connect(db.path) as con:
        n=await (await con.execute("SELECT COUNT(*) FROM cars WHERE user_id=?",(c.from_user.id,))).fetchone()
    if not n[0]: await show(c,"🏎️ Для гонок сначала купи автомобиль.",[("Открыть автосалон","cars")]); return
    await show(c,"🏁 <b>УЛИЧНЫЕ ГОНКИ</b>\nСтартовый взнос 2 000 ₽. Победа приносит 5 000 ₽.",
               [("Выйти на старт · 2 000 ₽","race:run")])

@dp.callback_query(F.data == "race:run")
async def race_run(c):
    uid = c.from_user.id
    today = date.today().isoformat()
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        attempts = (await (await con.execute(
            "SELECT COUNT(*) FROM race_results WHERE user_id=? AND substr(created_at,1,10)=?", (uid, today)
        )).fetchone())[0]
        if attempts >= 5:
            await con.rollback()
            await c.answer("🏁 На сегодня лимит: 5 гонок. Новые заезды завтра.", show_alert=True)
            return
        car = await (await con.execute(
            "SELECT tuning, condition FROM cars WHERE user_id=? ORDER BY tuning DESC, condition DESC LIMIT 1",
            (uid,)
        )).fetchone()
        if not car:
            await con.rollback()
            await c.answer("Сначала купи автомобиль для гонок.", show_alert=True)
            return
        debit = await con.execute("UPDATE players SET cash=cash-2000 WHERE user_id=? AND cash>=2000", (uid,))
        if debit.rowcount != 1:
            await con.rollback()
            await c.answer("Нужны 2 000 ₽ для участия.", show_alert=True)
            return
        chance = min(0.85, 0.45 + int(car[0] or 0) * 0.05 + int(car[1] or 0) * 0.002)
        won = random.random() < chance
        reward = 5000 if won else 0
        if reward:
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (reward, uid))
        await con.execute(
            "INSERT INTO race_results(user_id,result,reward,created_at) VALUES(?,?,?,?)",
            (uid, "win" if won else "loss", reward, datetime.now().isoformat())
        )
        await con.commit()
    await show(c, ("🏆 Ты выиграл гонку!" if won else "💨 В этот раз соперник оказался быстрее.")
               + f"\nПриз: {money(reward)}\nВзнос: {money(2000)}")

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
async def clan_create_receive(m, state):
    name = (m.text or "").strip()
    if not 3 <= len(name) <= 20:
        await m.answer("Название должно быть от 3 до 20 символов.")
        return
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        debit = await con.execute(
            "UPDATE players SET cash=cash-50000 WHERE user_id=? AND cash>=50000",
            (m.from_user.id,)
        )
        if debit.rowcount != 1:
            await con.rollback()
            await state.clear()
            await m.answer("Недостаточно денег для создания клана.")
            return
        try:
            cur = await con.execute(
                "INSERT INTO clans(name,leader_id,created_at) VALUES(?,?,?)",
                (name, m.from_user.id, datetime.now().isoformat())
            )
            await con.execute(
                "INSERT INTO clan_members(user_id,clan_id,role) VALUES(?,?,'leader')",
                (m.from_user.id, cur.lastrowid)
            )
            await con.commit()
        except aiosqlite.IntegrityError:
            await con.rollback()
            await state.clear()
            await m.answer("Такое название занято или ты уже состоишь в клане. Деньги не списаны.", reply_markup=main_menu())
            return
    await state.clear()
    await m.answer(f"🎉 Клан <b>{escape(name)}</b> создан!", reply_markup=main_menu())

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
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        member = await (await con.execute("SELECT clan_id FROM clan_members WHERE user_id=?",(c.from_user.id,))).fetchone()
        if not member:
            await con.rollback()
            await c.answer("Сначала вступи в клан.",show_alert=True)
            return
        debit = await con.execute("UPDATE players SET cash=cash-5000 WHERE user_id=? AND cash>=5000",(c.from_user.id,))
        if debit.rowcount != 1:
            await con.rollback()
            await c.answer("Недостаточно наличных для взноса.",show_alert=True)
            return
        await con.execute("UPDATE clans SET balance=balance+5000 WHERE id=?",(member[0],))
        await con.commit()
    await show(c,"💰 В казну клана внесено 5 000 ₽!")

@dp.callback_query(F.data == "clan:leave")
async def clan_leave(c):
    async with aiosqlite.connect(db.path) as con:
        await con.execute("DELETE FROM clan_members WHERE user_id=?",(c.from_user.id,)); await con.commit()
    await show(c,"Ты покинул клан.")

@dp.callback_query(F.data == "transfer")
async def transfer_info(c):
    await show(c,"💸 <b>ПЕРЕВОДЫ ИГРОКАМ</b>\nПереводы доступны через команду:\n<code>/pay ID сумма</code>\nНапример: <code>/pay 123456789 5000</code>")

# Групповой режим: состав чата, рейтинг друзей и дуэли по ответу на сообщение.
def is_group_chat(m: Message) -> bool:
    return m.chat.type in ("group", "supergroup")


@dp.message(F.text.startswith("/join"))
async def group_join(m: Message):
    if not is_group_chat(m):
        await m.answer("Эта команда работает внутри группового чата.")
        return
    u = m.from_user
    await db.register(u.id, u.username, u.first_name or "Игрок")
    async with aiosqlite.connect(db.path) as con:
        await con.execute(
            "INSERT OR IGNORE INTO group_members(chat_id,user_id,joined_at) VALUES(?,?,?)",
            (m.chat.id, u.id, datetime.now().isoformat())
        )
        await con.commit()
    await m.answer(f"🤝 {escape(u.first_name or 'Игрок')}, ты участвуешь в MONEY LIFE этого чата!\nЛичный прогресс общий с личным ботом и не сбрасывается.")


@dp.message(F.text.regexp(r"^/group(?:@\w+)?$"))
async def group_info(m: Message):
    if not is_group_chat(m):
        await m.answer("Добавь бота в групповой чат, чтобы использовать групповые команды.")
        return
    async with aiosqlite.connect(db.path) as con:
        count = (await (await con.execute(
            "SELECT COUNT(*) FROM group_members WHERE chat_id=?", (m.chat.id,)
        )).fetchone())[0]
        total_cash = (await (await con.execute(
            "SELECT COALESCE(SUM(p.cash+p.bank),0) FROM players p "
            "JOIN group_members g ON g.user_id=p.user_id WHERE g.chat_id=?", (m.chat.id,)
        )).fetchone())[0]
    await m.answer(
        f"👥 <b>MONEY LIFE — {escape(m.chat.title or 'ГРУППА')}</b>\n\n"
        f"🎮 Участников: <b>{count}</b>\n"
        f"💰 Общий капитал участников: <b>{money(total_cash)}</b>\n\n"
        "Команды для игры:\n"
        "/join — вступить в игру чата\n"
        "/grouptop — рейтинг участников\n"
        "/duel (ответом на сообщение) — вызвать игрока на дуэль\n"
        "/pay ID сумма — перевести деньги игроку\n\n"
        "У каждого свой баланс, машины, дома и бизнесы. Прогресс сохраняется между группой и личным ботом."
    )


@dp.message(F.text.startswith("/grouptop"))
async def group_top(m: Message):
    if not is_group_chat(m):
        await m.answer("Команда доступна только в группе.")
        return
    async with aiosqlite.connect(db.path) as con:
        rows = await (await con.execute(
            "SELECT p.user_id,p.name,p.level,p.cash+p.bank AS total "
            "FROM players p JOIN group_members g ON g.user_id=p.user_id "
            "WHERE g.chat_id=? ORDER BY total DESC LIMIT 10", (m.chat.id,)
        )).fetchall()
    if not rows:
        await m.answer("Пока в игре нет участников. Напишите /join, чтобы начать!")
        return
    lines = ["🏆 <b>ТОП ИГРОКОВ ЭТОГО ЧАТА</b>"]
    for i, (uid, name, level, total) in enumerate(rows, 1):
        lines.append(f"{i}. {escape(name)} · ур. {level} · {money(total)}")
    await m.answer("\n".join(lines))


@dp.message(F.text.startswith("/duel"))
async def group_duel(m: Message):
    if not is_group_chat(m):
        await m.answer("Дуэли доступны в групповых чатах.")
        return
    target_message = m.reply_to_message
    if not target_message or not target_message.from_user:
        await m.answer("Чтобы вызвать друга, ответь командой /duel на его сообщение.")
        return
    uid, opponent = m.from_user.id, target_message.from_user.id
    if uid == opponent or target_message.from_user.is_bot:
        await m.answer("Выбери другого участника, не бота.")
        return
    await db.get_player(uid)
    await db.get_player(opponent)
    today = date.today().isoformat()
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        members = await (await con.execute(
            "SELECT user_id FROM group_members WHERE chat_id=? AND user_id IN (?,?)",
            (m.chat.id, uid, opponent)
        )).fetchall()
        if len(members) != 2:
            await con.rollback()
            await m.answer("Оба игрока должны вступить в игру командой /join.")
            return
        players = await (await con.execute(
            "SELECT user_id,name,energy,strength,defense FROM players WHERE user_id IN (?,?)",
            (uid, opponent)
        )).fetchall()
        if len(players) != 2:
            await con.rollback()
            await m.answer("Оба игрока должны сначала написать /join.")
            return
        mine = next(p for p in players if p[0] == uid)
        theirs = next(p for p in players if p[0] == opponent)
        if mine[2] < 15 or theirs[2] < 5:
            await con.rollback()
            await m.answer("Недостаточно энергии: атакующему нужно 15, сопернику — 5.")
            return
        for player_id in (uid, opponent):
            played = (await (await con.execute(
                "SELECT COUNT(*) FROM battles WHERE date(created_at)=? AND (attacker_id=? OR defender_id=?)",
                (today, player_id, player_id)
            )).fetchone())[0]
            if played >= 3:
                await con.rollback()
                await m.answer("Один игрок может провести не больше 3 дуэлей в день.")
                return
        my_power = mine[3] + mine[4] + random.randint(1, 30)
        their_power = theirs[3] + theirs[4] + random.randint(1, 30)
        winner = uid if my_power >= their_power else opponent
        loser = opponent if winner == uid else uid
        reward = 5000
        debit1 = await con.execute("UPDATE players SET energy=energy-15 WHERE user_id=? AND energy>=15", (uid,))
        debit2 = await con.execute("UPDATE players SET energy=energy-5 WHERE user_id=? AND energy>=5", (opponent,))
        if debit1.rowcount != 1 or debit2.rowcount != 1:
            await con.rollback()
            await m.answer("Энергии уже не хватает. Обнови профиль и попробуй позже.")
            return
        await con.execute("UPDATE players SET cash=cash+?,reputation=reputation+2 WHERE user_id=?", (reward, winner))
        await con.execute("UPDATE players SET reputation=MAX(0,reputation-1) WHERE user_id=?", (loser,))
        await con.execute(
            "INSERT INTO battles(attacker_id,defender_id,winner_id,reward,created_at) VALUES(?,?,?,?,?)",
            (uid, opponent, winner, reward, datetime.now().isoformat())
        )
        await con.commit()
    await add_xp(winner, 25)
    winner_name = mine[1] if winner == uid else theirs[1]
    await m.answer(
        f"⚔️ <b>ДУЭЛЬ ЗАВЕРШЕНА!</b>\n"
        f"🏆 Победитель: <b>{escape(winner_name)}</b>\n"
        f"💰 Награда победителю: {money(reward)}\n"
        "⭐ Победитель получил +25 XP. Энергия участников потрачена."
    )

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

def admin_keyboard():
    b = InlineKeyboardBuilder()
    b.button(text="📊 Статистика проекта", callback_data="admin:stats")
    b.button(text="🏆 Топ игроков", callback_data="admin:top")
    b.button(text="🎮 Управление игроками", callback_data="admin:players")
    b.button(text="🧰 Выдать имущество", callback_data="admin:assets")
    b.button(text="📣 Рассылка", callback_data="admin:broadcast")
    b.button(text="📖 Все команды", callback_data="admin:help")
    b.adjust(1)
    return b.as_markup()


@dp.message(F.text == "/admin")
async def admin_panel(m: Message):
    if not is_admin(m.from_user.id):
        await m.answer("⛔ У тебя нет доступа к панели администратора.")
        return
    async with aiosqlite.connect(db.path) as con:
        total = (await (await con.execute("SELECT COUNT(*) FROM players")).fetchone())[0]
        cash = (await (await con.execute("SELECT COALESCE(SUM(cash),0) FROM players")).fetchone())[0]
        bank = (await (await con.execute("SELECT COALESCE(SUM(bank),0) FROM players")).fetchone())[0]
        cars = (await (await con.execute("SELECT COUNT(*) FROM cars")).fetchone())[0]
        properties = (await (await con.execute("SELECT COUNT(*) FROM properties")).fetchone())[0]
        businesses = (await (await con.execute("SELECT COUNT(*) FROM businesses")).fetchone())[0]
    await m.answer(
        "👑 <b>ГЛАВНАЯ АДМИН-ПАНЕЛЬ MONEY LIFE</b>\n\n"
        f"🆔 Администратор: <code>{m.from_user.id}</code>\n"
        f"👥 Игроков: <b>{total}</b>\n"
        f"💵 Наличные в игре: {money(cash)}\n"
        f"🏦 Деньги в банках: {money(bank)}\n"
        f"🚘 Машин: {cars} · 🏠 Недвижимости: {properties} · 🏢 Бизнесов: {businesses}\n\n"
        "Выбери инструмент ниже или используй команды.",
        reply_markup=admin_keyboard()
    )


@dp.callback_query(F.data.startswith("admin:"))
async def admin_actions(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer("⛔ Нет доступа.", show_alert=True)
        return
    action = c.data.split(":", 1)[1]
    if action in ("help", "players", "assets", "broadcast"):
        sections = {
            "help": "🛠 <b>ПОЛНЫЙ СПИСОК КОМАНД</b>\n",
            "players": "🎮 <b>УПРАВЛЕНИЕ ИГРОКАМИ</b>\n",
            "assets": "🧰 <b>ВЫДАЧА ИМУЩЕСТВА</b>\n",
            "broadcast": "📣 <b>РАССЫЛКА</b>\n",
        }
        await c.message.answer(
            sections[action] +
            "/player ID — карточка игрока\n"
            "/give ID сумма — выдать наличные\n"
            "/take ID сумма — забрать наличные\n"
            "/setcash ID сумма — установить наличные\n"
            "/setbank ID сумма — установить баланс банка\n"
            "/setlevel ID уровень — изменить уровень\n"
            "/addxp ID количество — добавить опыт\n"
            "/setenergy ID 0-100 — энергия\n"
            "/sethealth ID 0-100 — здоровье\n"
            "/setrep ID число — репутация\n"
            "/setstrength ID число — сила\n"
            "/setdefense ID число — защита\n"
            "/addcash ID сумма — добавить наличные\n"
            "/addbank ID сумма — добавить в банк\n"
            "/givecar ID car_id — выдать машину\n"
            "/givehome ID property_id — выдать недвижимость\n"
            "/givebiz ID business_id — выдать бизнес\n"
            "/broadcast текст — рассылка всем игрокам\n\n"
            "ID предметов для выдачи смотри в коде каталога: car_id / property_id / business_id."
        )
    elif action == "stats":
        async with aiosqlite.connect(db.path) as con:
            total = (await (await con.execute("SELECT COUNT(*) FROM players")).fetchone())[0]
            today = (await (await con.execute("SELECT COUNT(*) FROM players WHERE substr(created_at,1,10)=?", (date.today().isoformat(),))).fetchone())[0]
            money_total = (await (await con.execute("SELECT COALESCE(SUM(cash+bank),0) FROM players")).fetchone())[0]
            avg_level = (await (await con.execute("SELECT COALESCE(AVG(level),0) FROM players")).fetchone())[0]
            cars = (await (await con.execute("SELECT COUNT(*) FROM cars")).fetchone())[0]
            homes = (await (await con.execute("SELECT COUNT(*) FROM properties")).fetchone())[0]
            firms = (await (await con.execute("SELECT COUNT(*) FROM businesses")).fetchone())[0]
        await c.message.answer(
            "📊 <b>СТАТИСТИКА MONEY LIFE</b>\n"
            f"Игроков всего: {total}\nНовых сегодня: {today}\n"
            f"Средний уровень: {avg_level:.1f}\nДенег в экономике: {money(money_total)}\n"
            f"Машин: {cars}\nОбъектов недвижимости: {homes}\nБизнесов: {firms}"
        )
    elif action == "top":
        async with aiosqlite.connect(db.path) as con:
            rows = await (await con.execute(
                "SELECT user_id,name,cash+bank AS total FROM players ORDER BY total DESC LIMIT 10"
            )).fetchall()
        lines = ["🏆 <b>БОГАТЕЙШИЕ ИГРОКИ</b>"]
        for i, (uid, name, total) in enumerate(rows, 1):
            lines.append(f"{i}. {escape(name)} · <code>{uid}</code> · {money(total)}")
        await c.message.answer("\n".join(lines))
    await c.answer()


def admin_only(m: Message) -> bool:
    return is_admin(m.from_user.id)


@dp.message(F.text.startswith("/player "))
async def admin_player_info(m: Message):
    if not admin_only(m):
        await m.answer("⛔ Нет доступа."); return
    try:
        uid = int(m.text.split(maxsplit=1)[1])
    except (ValueError, IndexError):
        await m.answer("Формат: /player ID"); return
    p = await db.get_player(uid)
    if not p:
        await m.answer("Игрок не найден."); return
    async with aiosqlite.connect(db.path) as con:
        cars = (await (await con.execute("SELECT COUNT(*) FROM cars WHERE user_id=?", (uid,))).fetchone())[0]
        homes = (await (await con.execute("SELECT COUNT(*) FROM properties WHERE user_id=?", (uid,))).fetchone())[0]
        firms = (await (await con.execute("SELECT COUNT(*) FROM businesses WHERE user_id=?", (uid,))).fetchone())[0]
    await m.answer(
        f"👤 <b>{escape(p['name'])}</b>\nID: <code>{uid}</code>\n"
        f"💵 Наличные: {money(p['cash'])}\n🏦 Банк: {money(p['bank'])}\n"
        f"⭐ Уровень: {p['level']} · XP: {p['xp']}\n❤️ Здоровье: {p['health']}\n"
        f"⚡ Энергия: {p['energy']}\n🚘 Машин: {cars} · 🏠 Домов: {homes} · 🏢 Бизнесов: {firms}"
    )


async def admin_change_player(m: Message, field: str, value: int, mode: str = "set"):
    if not admin_only(m):
        await m.answer("⛔ Нет доступа."); return
    try:
        parts = m.text.split()
        uid = int(parts[1])
        amount = int(parts[2])
    except (ValueError, IndexError):
        await m.answer(f"Формат команды: {parts[0]} ID число"); return
    limits = {"cash": 10**12, "bank": 10**12, "level": 1000, "energy": 100, "health": 100,
              "reputation": 10**9, "strength": 10**6, "defense": 10**6}
    if amount < 0 or amount > limits[field] or (field in ("level",) and amount < 1):
        await m.answer("⛔ Значение вне допустимого диапазона."); return
    async with aiosqlite.connect(db.path) as con:
        if mode == "add":
            sql = f"UPDATE players SET {field}={field}+? WHERE user_id=?"
        elif mode == "subtract":
            sql = f"UPDATE players SET {field}=MAX(0,{field}-?) WHERE user_id=?"
        else:
            sql = f"UPDATE players SET {field}=? WHERE user_id=?"
        cur = await con.execute(sql, (amount, uid))
        await con.commit()
    if not cur.rowcount:
        await m.answer("Игрок не найден."); return
    await m.answer(f"✅ Игрок <code>{uid}</code>: поле {field} обновлено.")


@dp.message(F.text.startswith("/give "))
async def admin_give_money(m: Message):
    if not admin_only(m):
        await m.answer("⛔ Нет доступа."); return
    try:
        _, raw_id, raw_amount = m.text.split()
        target_id, amount = int(raw_id), int(raw_amount)
        if amount <= 0 or amount > 1_000_000_000: raise ValueError
    except (ValueError, TypeError):
        await m.answer("Формат: /give ID сумма"); return
    if not await db.add_money(target_id, amount):
        await m.answer("Игрок не найден."); return
    await m.answer(f"✅ Выдано {money(amount)} игроку <code>{target_id}</code>.")


@dp.message(F.text.startswith("/take "))
async def admin_take_money(m: Message):
    if not admin_only(m):
        await m.answer("⛔ Нет доступа."); return
    try:
        _, raw_id, raw_amount = m.text.split()
        uid, amount = int(raw_id), int(raw_amount)
        if amount <= 0 or amount > 1_000_000_000: raise ValueError
    except (ValueError, TypeError):
        await m.answer("Формат: /take ID сумма"); return
    async with aiosqlite.connect(db.path) as con:
        cur = await con.execute("UPDATE players SET cash=MAX(0,cash-?) WHERE user_id=?", (amount, uid))
        await con.commit()
    await m.answer("✅ Деньги списаны." if cur.rowcount else "Игрок не найден.")


@dp.message(F.text.startswith("/setcash "))
async def admin_set_cash(m: Message):
    try:
        _, uid, amount = m.text.split()
        if int(amount) < 0: raise ValueError
    except ValueError:
        await m.answer("Формат: /setcash ID сумма"); return
    await admin_change_player(m, "cash", int(amount))


@dp.message(F.text.startswith("/setbank "))
async def admin_set_bank(m: Message):
    try:
        _, uid, amount = m.text.split()
        if int(amount) < 0: raise ValueError
    except ValueError:
        await m.answer("Формат: /setbank ID сумма"); return
    await admin_change_player(m, "bank", int(amount))


@dp.message(F.text.startswith("/setlevel "))
async def admin_set_level(m: Message):
    await admin_change_player(m, "level", 1)


@dp.message(F.text.startswith("/setenergy "))
async def admin_set_energy(m: Message):
    await admin_change_player(m, "energy", 1)


@dp.message(F.text.startswith("/sethealth "))
async def admin_set_health(m: Message):
    await admin_change_player(m, "health", 1)


@dp.message(F.text.startswith("/addxp "))
async def admin_add_xp(m: Message):
    if not admin_only(m):
        await m.answer("⛔ Нет доступа."); return
    try:
        _, raw_id, raw_amount = m.text.split()
        uid, amount = int(raw_id), int(raw_amount)
        if amount <= 0 or amount > 10_000_000: raise ValueError
    except ValueError:
        await m.answer("Формат: /addxp ID количество"); return
    if not await db.get_player(uid):
        await m.answer("Игрок не найден."); return
    await db.add_xp(uid, amount)
    await m.answer(f"⭐ Игроку <code>{uid}</code> добавлено {amount} XP.")



@dp.message(F.text.startswith("/setrep "))
async def admin_set_rep(m: Message):
    await admin_change_player(m, "reputation", 0)

@dp.message(F.text.startswith("/setstrength "))
async def admin_set_strength(m: Message):
    await admin_change_player(m, "strength", 0)

@dp.message(F.text.startswith("/setdefense "))
async def admin_set_defense(m: Message):
    await admin_change_player(m, "defense", 0)

@dp.message(F.text.startswith("/addcash "))
async def admin_add_cash(m: Message):
    await admin_change_player(m, "cash", 0, "add")

@dp.message(F.text.startswith("/addbank "))
async def admin_add_bank(m: Message):
    await admin_change_player(m, "bank", 0, "add")

async def admin_give_asset(m: Message, kind: str):
    if not admin_only(m):
        await m.answer("⛔ Нет доступа."); return
    try:
        _, raw_uid, item_id = m.text.split()
        uid = int(raw_uid)
    except (ValueError, TypeError):
        await m.answer(f"Формат: /give{kind} ID item_id"); return
    player = await db.get_player(uid)
    if not player:
        await m.answer("Игрок не найден."); return
    if kind == "car":
        item = next((x for x in CARS if x[0] == item_id), None)
        if not item:
            await m.answer("Машина с таким car_id не найдена."); return
        async with aiosqlite.connect(db.path) as con:
            await con.execute("INSERT INTO cars(user_id,car_id,name,price,created_at) VALUES(?,?,?,?,?)",
                              (uid, item[0], item[1], item[2], date.today().isoformat()))
            await con.commit()
    elif kind == "home":
        item = next((x for x in PROPERTIES if x[0] == item_id), None)
        if not item:
            await m.answer("Недвижимость с таким property_id не найдена."); return
        async with aiosqlite.connect(db.path) as con:
            await con.execute("INSERT INTO properties(user_id,property_id,name,price,rent,last_income) VALUES(?,?,?,?,?,?)",
                              (uid, item[0], item[1], item[2], item[3], date.today().isoformat()))
            await con.commit()
    else:
        item = next((x for x in BUSINESSES if x[0] == item_id), None)
        if not item:
            await m.answer("Бизнес с таким business_id не найден."); return
        async with aiosqlite.connect(db.path) as con:
            await con.execute("INSERT INTO businesses(user_id,business_id,name,income,last_income) VALUES(?,?,?,?,?)",
                              (uid, item[0], item[1], item[3], datetime.now().isoformat(timespec="seconds")))
            await con.commit()
    await m.answer(f"✅ Выдано игроку <code>{uid}</code>: {escape(item[1])}.")

@dp.message(F.text.startswith("/givecar "))
async def admin_give_car(m: Message):
    await admin_give_asset(m, "car")

@dp.message(F.text.startswith("/givehome "))
async def admin_give_home(m: Message):
    await admin_give_asset(m, "home")

@dp.message(F.text.startswith("/givebiz "))
async def admin_give_business(m: Message):
    await admin_give_asset(m, "biz")

@dp.message(F.text.startswith("/broadcast "))
async def admin_broadcast(m: Message):
    if not admin_only(m):
        await m.answer("⛔ Нет доступа."); return
    announcement = m.text.split(maxsplit=1)[1].strip()
    if not announcement:
        await m.answer("Напиши текст после /broadcast."); return
    async with aiosqlite.connect(db.path) as con:
        rows = await (await con.execute("SELECT user_id FROM players")).fetchall()
    sent = failed = 0
    for (uid,) in rows:
        try:
            await m.bot.send_message(uid, "📢 <b>ОБЪЯВЛЕНИЕ MONEY LIFE</b>\n\n" + escape(announcement))
            sent += 1
        except Exception:
            failed += 1
    await m.answer(f"✅ Рассылка завершена. Доставлено: {sent}. Не доставлено: {failed}.")



@dp.callback_query(F.data == "life")
async def life_menu(c: CallbackQuery):
    p = await db.get_player(c.from_user.id)
    if not p:
        await c.answer("Сначала нажми /start.", show_alert=True)
        return
    await show(
        c,
        "❤️ <b>ЦЕНТР ЗДОРОВЬЯ И РАЗВИТИЯ</b>\n\n"
        f"❤️ Здоровье: <b>{p['health']}/100</b>\n"
        f"⚡ Энергия: <b>{p['energy']}/100</b>\n"
        f"💪 Сила: <b>{p['strength']}</b>\n"
        f"🛡 Защита: <b>{p['defense']}</b>\n\n"
        "❤️ Лечение — восстановить здоровье в больнице.\n"
        "🛌 Отдых — восстановить энергию и немного здоровья.\n"
        "🍔 Перекус — быстро вернуть часть сил.\n"
        "💊 Аптечка — экстренно восстановить здоровье.\n"
        "🏋️ Тренировка — повысить силу.\n"
        "🛡 Экипировка — повысить защиту.",
        [
            ("🏥 Больница · 5 000 ₽", "life:hospital"),
            ("🛌 Отдохнуть · бесплатно", "life:rest"),
            ("🍔 Перекус · 1 500 ₽", "life:food"),
            ("💊 Аптечка · 2 500 ₽", "life:medkit"),
            ("🏋️ Тренировка · 3 000 ₽", "life:train"),
            ("🛡 Купить броню · 10 000 ₽", "life:armor"),
            ("👤 Мой профиль", "profile"),
        ]
    )


@dp.callback_query(F.data.startswith("life:"))
async def life_action(c: CallbackQuery):
    uid = c.from_user.id
    action = c.data.split(":", 1)[1]
    settings = {
        "hospital": (5000, 0, 100, 0, 0, 0, 0, "Лечение в больнице"),
        "rest": (0, 0, 10, 100, 0, 0, 21600, "Отдых"),
        "food": (1500, 5, 0, 15, 0, 0, 1800, "Перекус"),
        "medkit": (2500, 30, 0, 0, 0, 0, 3600, "Аптечка"),
        "train": (3000, 0, 0, -20, 5, 0, 7200, "Тренировка"),
        "armor": (10000, 0, 0, 0, 0, 5, 0, "Броня"),
    }
    if action not in settings:
        await c.answer("Действие не найдено.", show_alert=True)
        return
    cost, heal, bonus_health, energy_delta, strength_delta, defense_delta, cooldown, label = settings[action]
    now = time.time()
    async with aiosqlite.connect(db.path) as con:
        await con.execute("BEGIN IMMEDIATE")
        row = await (await con.execute(
            "SELECT cash, health, energy, strength, defense FROM players WHERE user_id=?", (uid,)
        )).fetchone()
        if not row:
            await con.rollback()
            await c.answer("Сначала нажми /start.", show_alert=True)
            return
        cash, health, energy, strength, defense = map(int, row)
        if action == "hospital" and health >= 100:
            await con.rollback()
            await c.answer("❤️ Здоровье уже полностью восстановлено.", show_alert=True)
            return
        if action == "rest" and energy >= 100 and health >= 100:
            await con.rollback()
            await c.answer("Ты уже полностью восстановился.", show_alert=True)
            return
        if action == "food" and energy >= 100 and health >= 100:
            await con.rollback()
            await c.answer("Ты пока не нуждаешься в перекусе.", show_alert=True)
            return
        if action == "medkit" and health >= 100:
            await con.rollback()
            await c.answer("❤️ Здоровье уже полностью восстановлено.", show_alert=True)
            return
        if action == "train" and energy < 20:
            await con.rollback()
            await c.answer("⚡ Нужно минимум 20 энергии для тренировки.", show_alert=True)
            return
        if action == "train" and strength >= 1000:
            await con.rollback()
            await c.answer("💪 Достигнут максимальный уровень силы (1000).", show_alert=True)
            return
        if action == "armor" and defense >= 1000:
            await con.rollback()
            await c.answer("🛡 Достигнут максимальный уровень защиты (1000).", show_alert=True)
            return
        if cash < cost:
            await con.rollback()
            await c.answer(f"Не хватает денег. Нужно {money(cost)}.", show_alert=True)
            return
        if cooldown:
            last = await (await con.execute(
                "SELECT used_at FROM life_action_cooldowns WHERE user_id=? AND action=?",
                (uid, action)
            )).fetchone()
            if last and now - float(last[0]) < cooldown:
                remaining = int(cooldown - (now - float(last[0])))
                hours, rem = divmod(remaining, 3600)
                minutes = rem // 60
                await con.rollback()
                await c.answer(f"⏳ Повторить можно через {hours} ч. {minutes} мин.", show_alert=True)
                return
        new_health = min(100, health + heal + bonus_health)
        new_energy = max(0, min(100, energy + energy_delta))
        new_strength = min(1000, strength + strength_delta)
        new_defense = min(1000, defense + defense_delta)
        await con.execute(
            "UPDATE players SET cash=cash-?, health=?, energy=?, strength=?, defense=?, "
            "health_updated_at=?, energy_updated_at=? WHERE user_id=?",
            (cost, new_health, new_energy, new_strength, new_defense, now, now, uid)
        )
        if cooldown:
            await con.execute(
                "INSERT INTO life_action_cooldowns(user_id,action,used_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id,action) DO UPDATE SET used_at=excluded.used_at",
                (uid, action, now)
            )
        await con.commit()
    p = await db.get_player(uid)
    await show(
        c,
        f"✅ <b>{label.upper()} — УСПЕШНО!</b>\n"
        f"💸 Потрачено: {money(cost)}\n"
        f"❤️ Здоровье: {p['health']}/100\n"
        f"⚡ Энергия: {p['energy']}/100\n"
        f"💪 Сила: {p['strength']}\n"
        f"🛡 Защита: {p['defense']}",
        [("❤️ Центр здоровья", "life"), ("👤 Профиль", "profile")]
    )


@dp.callback_query(~F.data.startswith("trade_"))
async def unknown(c):
    await c.answer("Раздел пока недоступен. Обнови меню командой /start.",show_alert=True)

@dp.message()
async def fallback(m: Message, state: FSMContext):
    # Универсально ловим текст ставки независимо от FSM-состояния.
    pending_game = CUSTOM_CASINO_PENDING.get(m.from_user.id)
    if pending_game:
        # В группе принимаем только ответ на ForceReply-подсказку,
        # чтобы случайные сообщения не становились ставками.
        if m.chat.type in ("group", "supergroup"):
            replied = m.reply_to_message
            if not replied or replied.from_user is None or replied.from_user.is_bot is not True:
                await m.answer("↩️ Ответь именно на сообщение бота с запросом суммы ставки.")
                return
        raw = (m.text or "").strip().replace(" ", "").replace("_", "").replace(",", "")
        if not raw.isdigit() or not (1 <= int(raw) <= 1_000_000_000):
            await m.answer("⛔ Введи целое число от 1 до 1 000 000 000 ₽. Например: 25000")
            return
        CUSTOM_CASINO_PENDING.pop(m.from_user.id, None)
        await state.clear()
        await run_casino_round(m, m.from_user.id, pending_game, int(raw))
        return
    await m.answer("Используй кнопки игрового меню или команду /start.",reply_markup=main_menu())

async def legacy_auction_settlement_worker():
    """Автоматически завершает автомобильные аукционы, даже если никто не открыл меню."""
    while True:
        try:
            await settle_auctions()
        except Exception as exc:
            print(f"Ошибка завершения автоаукциона: {exc}")
        await asyncio.sleep(60)


async def main():
    if not BOT_TOKEN: raise RuntimeError("Не указан BOT_TOKEN в переменных окружения.")
    await db.init()
    await init_extra()
    await register_trading(dp, db, money, show, CARS, BUSINESSES, PROPERTIES, SHOP_ITEMS)
    settlement_task = asyncio.create_task(legacy_auction_settlement_worker())
    _BACKGROUND_TASKS.add(settlement_task)
    settlement_task.add_done_callback(_BACKGROUND_TASKS.discard)
    bot=Bot(token=BOT_TOKEN,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    print(f"{GAME_NAME} ULTIMATE запущен")
    try:
        # Telegram may briefly return 502/Bad Gateway during startup.
        # Keep the bot process alive and retry polling instead of exiting.
        while True:
            try:
                await dp.start_polling(bot)
                break
            except (TelegramNetworkError, TelegramServerError) as e:
                print(f"Telegram API временно недоступен: {e}. Повтор через 5 секунд.")
                await asyncio.sleep(5)
    finally:
        await bot.session.close()

if __name__=="__main__":
    asyncio.run(main())
