import asyncio
from datetime import datetime, timedelta
from html import escape

import aiosqlite
from aiogram import F


_TRADING_BACKGROUND_TASKS = set()


async def register_trading(dp, db, money, show, cars, businesses, properties, shop_items):
    """Player-to-player marketplace and auctions for every owned asset."""

    catalogs = {
        "car": {x[0]: x for x in cars},
        "business": {x[0]: x for x in businesses},
        "property": {x[0]: x for x in properties},
        "item": {x[0]: x for x in shop_items},
    }
    labels = {
        "car": ("🚘 Автомобили", "🚗"),
        "business": ("🏢 Бизнесы", "🏢"),
        "property": ("🏠 Недвижимость", "🏠"),
        "item": ("🎒 Аксессуары и предметы", "🎒"),
    }

    async def init_tables():
        async with aiosqlite.connect(db.path) as con:
            await con.executescript("""
            CREATE TABLE IF NOT EXISTS trade_listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                asset_type TEXT NOT NULL,
                asset_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                price INTEGER NOT NULL,
                item_key TEXT DEFAULT '',
                item_subtype TEXT DEFAULT 'item',
                rarity TEXT DEFAULT 'common',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS trade_auctions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                asset_type TEXT NOT NULL,
                asset_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                start_price INTEGER NOT NULL,
                current_bid INTEGER NOT NULL DEFAULT 0,
                bidder_id INTEGER,
                ends_at TEXT NOT NULL,
                item_key TEXT DEFAULT '',
                item_subtype TEXT DEFAULT 'item',
                rarity TEXT DEFAULT 'common',
                status TEXT NOT NULL DEFAULT 'active'
            );
            CREATE INDEX IF NOT EXISTS idx_trade_listings_created ON trade_listings(created_at);
            CREATE INDEX IF NOT EXISTS idx_trade_auctions_status ON trade_auctions(status, ends_at);
            """)
            await con.commit()

    def asset_table(kind):
        return {"car": "cars", "business": "businesses", "property": "properties", "item": "inventory"}.get(kind)

    async def owned_asset(con, uid, kind, asset_id):
        table = asset_table(kind)
        if not table:
            return None
        if kind == "car":
            row = await (await con.execute("SELECT id,name,price FROM cars WHERE id=? AND user_id=?", (asset_id, uid))).fetchone()
            return (row[0], row[1], row[2], "", "item", "common") if row else None
        if kind == "business":
            row = await (await con.execute("SELECT id,name,income,business_id FROM businesses WHERE id=? AND user_id=?", (asset_id, uid))).fetchone()
            base = catalogs["business"].get(row[3]) if row else None
            return (row[0], row[1], base[2] if base else max(1000, int(row[2] or 0) * 4), "", "item", "common") if row else None
        if kind == "property":
            row = await (await con.execute("SELECT id,name,price FROM properties WHERE id=? AND user_id=?", (asset_id, uid))).fetchone()
            return (row[0], row[1], row[2], "", "item", "common") if row else None
        row = await (await con.execute(
            "SELECT id,item_name,quantity,item_id,item_type,rarity,equipped FROM inventory WHERE id=? AND user_id=?",
            (asset_id, uid)
        )).fetchone()
        if not row or int(row[2]) < 1 or int(row[6] or 0):
            return None
        base = catalogs["item"].get(row[3])
        price = base[2] if base else 1000
        return (row[0], row[1], price, row[3], row[4] or "item", row[5] or "common")

    async def is_listed(con, kind, asset_id):
        a = await (await con.execute(
            "SELECT 1 FROM trade_listings WHERE asset_type=? AND asset_id=?",
            (kind, asset_id)
        )).fetchone()
        b = await (await con.execute(
            "SELECT 1 FROM trade_auctions WHERE asset_type=? AND asset_id=? AND status='active'",
            (kind, asset_id)
        )).fetchone()
        if kind == "car":
            old_market = await (await con.execute(
                "SELECT 1 FROM market_listings WHERE item_type='car' AND item_id=?", (asset_id,)
            )).fetchone()
            old_auction = await (await con.execute(
                "SELECT 1 FROM car_auctions WHERE car_id=? AND status='active'", (asset_id,)
            )).fetchone()
            return bool(a or b or old_market or old_auction)
        return bool(a or b)

    async def give_asset(con, buyer_id, kind, asset_id, item_key="", item_subtype="item", rarity="common"):
        if kind == "item":
            found = await (await con.execute(
                "SELECT id FROM inventory WHERE user_id=? AND item_id=? AND item_type=? AND rarity=? AND equipped=0 ORDER BY id LIMIT 1",
                (buyer_id, item_key, item_subtype, rarity)
            )).fetchone()
            if found:
                await con.execute("UPDATE inventory SET quantity=quantity+1 WHERE id=?", (found[0],))
            else:
                item = catalogs["item"].get(item_key)
                item_name = item[1] if item else "Предмет"
                await con.execute(
                    "INSERT INTO inventory(user_id,item_id,item_name,item_type,rarity,quantity,equipped,purchased_at) VALUES(?,?,?,?,?,1,0,?)",
                    (buyer_id, item_key, item_name, item_subtype, rarity, datetime.now().date().isoformat())
                )
        else:
            table = asset_table(kind)
            await con.execute(f"UPDATE {table} SET user_id=? WHERE id=?", (buyer_id, asset_id))

    async def restore_item(con, seller_id, item_key, item_subtype, rarity):
        await give_asset(con, seller_id, "item", 0, item_key, item_subtype, rarity)

    async def settle_expired():
        now = datetime.now().isoformat()
        async with aiosqlite.connect(db.path) as con:
            await con.execute("BEGIN IMMEDIATE")
            rows = await (await con.execute(
                "SELECT id,seller_id,asset_type,asset_id,current_bid,bidder_id,item_key,item_subtype,rarity "
                "FROM trade_auctions WHERE status='active' AND ends_at<=?", (now,)
            )).fetchall()
            for aid, seller, kind, asset_id, bid, bidder, item_key, subtype, rarity in rows:
                if bidder and bid > 0:
                    seller_exists = await (await con.execute("SELECT 1 FROM players WHERE user_id=?", (seller,))).fetchone()
                    buyer_exists = await (await con.execute("SELECT 1 FROM players WHERE user_id=?", (bidder,))).fetchone()
                    asset_ok = True
                    if kind != "item":
                        asset_ok = bool(await (await con.execute(
                            f"SELECT 1 FROM {asset_table(kind)} WHERE id=? AND user_id=?", (asset_id, seller)
                        )).fetchone())
                    if seller_exists and buyer_exists and asset_ok:
                        await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (bid, seller))
                        await give_asset(con, bidder, kind, asset_id, item_key, subtype, rarity)
                    else:
                        await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (bid, bidder))
                        if kind == "item":
                            await restore_item(con, seller, item_key, subtype, rarity)
                elif kind == "item":
                    await restore_item(con, seller, item_key, subtype, rarity)
                await con.execute("UPDATE trade_auctions SET status='closed' WHERE id=?", (aid,))
            await con.commit()

    @dp.callback_query(F.data == "trade_home")
    async def trade_home(c):
        await settle_expired()
        await show(c,
            "🏛 <b>ТОРГОВАЯ ПЛОЩАДКА MONEY LIFE</b>\n\n"
            "Продавай имущество другим игрокам по фиксированной цене или выставляй его на торги. "
            "Работают автомобили, бизнесы, недвижимость и аксессуары.\n\n"
            "💳 При ставке деньги временно резервируются. Если тебя перебьют, сумма вернётся автоматически.",
            [("🚘 Мои автомобили","trade_assets:car:0"),
             ("🏢 Мои бизнесы","trade_assets:business:0"),
             ("🏠 Моя недвижимость","trade_assets:property:0"),
             ("🎒 Мои аксессуары","trade_assets:item:0"),
             ("🏷️ Рынок игроков","trade_market"),
             ("🔨 Общий аукцион","trade_auctions")])

    @dp.callback_query(F.data.startswith("trade_assets:"))
    async def trade_assets(c):
        try:
            _, kind, raw_page = c.data.split(":")
            page = max(0, int(raw_page))
        except ValueError:
            await c.answer("Раздел не найден.", show_alert=True)
            return
        if kind not in labels:
            await c.answer("Раздел не найден.", show_alert=True)
            return
        table = asset_table(kind)
        async with aiosqlite.connect(db.path) as con:
            if kind == "item":
                rows = await (await con.execute(
                    "SELECT id,item_name,quantity FROM inventory WHERE user_id=? AND quantity>0 AND equipped=0 ORDER BY id DESC",
                    (c.from_user.id,)
                )).fetchall()
            else:
                rows = await (await con.execute(
                    f"SELECT id,name,1 FROM {table} WHERE user_id=? ORDER BY id DESC", (c.from_user.id,)
                )).fetchall()
        title, emoji = labels[kind]
        page_size = 8
        pages = max(1, (len(rows)+page_size-1)//page_size)
        page = min(page, pages-1)
        subset = rows[page*page_size:(page+1)*page_size]
        buttons = []
        lines = [f"📦 <b>{title.upper()}</b> · {len(rows)} шт.", "Выбери имущество для продажи или аукциона:"]
        for asset_id, name, quantity in subset:
            lines.append(f"• {escape(name)}" + (f" ×{quantity}" if kind == "item" else ""))
            buttons.append((f"{emoji} {str(name)[:28]} · открыть", f"trade_asset:{kind}:{asset_id}"))
        if page:
            buttons.append(("⬅️ Назад", f"trade_assets:{kind}:{page-1}"))
        if page < pages-1:
            buttons.append(("Далее ➡️", f"trade_assets:{kind}:{page+1}"))
        buttons.append(("⬅️ Торговая площадка", "trade_home"))
        await show(c, "\n".join(lines), buttons)

    @dp.callback_query(F.data.startswith("trade_asset:"))
    async def trade_asset(c):
        try:
            _, kind, raw_id = c.data.split(":")
            asset_id = int(raw_id)
        except ValueError:
            await c.answer("Лот не найден.", show_alert=True)
            return
        async with aiosqlite.connect(db.path) as con:
            asset = await owned_asset(con, c.from_user.id, kind, asset_id)
            listed = await is_listed(con, kind, asset_id) if asset else False
        if not asset:
            await c.answer("Имущество не найдено или уже продано.", show_alert=True)
            return
        if listed:
            await show(c, f"📦 <b>{escape(asset[1])}</b>\nЭтот предмет уже выставлен на торги или рынок.", [("🏛 Торговая площадка","trade_home")])
            return
        base_price = max(1000, int(asset[2] or 0))
        await show(c,
            f"📦 <b>{escape(asset[1])}</b>\nОриентировочная стоимость: {money(base_price)}\n\n"
            "Выбери цену для обычной продажи или стартовую цену аукциона:",
            [(f"🏷 Продать за 90% · {money(base_price*90//100)}",f"trade_sell:{kind}:{asset_id}:90"),
             (f"🔨 Аукцион · старт 50% ({money(base_price//2)})",f"trade_auction:{kind}:{asset_id}:50"),
             (f"🔨 Аукцион · старт 80% ({money(base_price*80//100)})",f"trade_auction:{kind}:{asset_id}:80"),
             (f"🔨 Аукцион · старт 100% ({money(base_price)})",f"trade_auction:{kind}:{asset_id}:100"),
             ("⬅️ К списку имущества",f"trade_assets:{kind}:0")])

    @dp.callback_query(F.data.startswith("trade_sell:"))
    async def trade_sell(c):
        try:
            _, kind, raw_id, raw_percent = c.data.split(":")
            asset_id, percent = int(raw_id), int(raw_percent)
        except ValueError:
            await c.answer("Некорректное объявление.", show_alert=True)
            return
        if kind not in labels or percent != 90:
            await c.answer("Недопустимая цена.", show_alert=True)
            return
        async with aiosqlite.connect(db.path) as con:
            await con.execute("BEGIN IMMEDIATE")
            asset = await owned_asset(con, c.from_user.id, kind, asset_id)
            if not asset or await is_listed(con, kind, asset_id):
                await con.rollback()
                await c.answer("Имущество уже недоступно или выставлено.", show_alert=True)
                return
            price = max(1000, int(asset[2]) * percent // 100)
            if kind == "item":
                cur = await con.execute("UPDATE inventory SET quantity=quantity-1 WHERE id=? AND user_id=? AND quantity>0 AND equipped=0", (asset_id,c.from_user.id))
                if not cur.rowcount:
                    await con.rollback()
                    await c.answer("Предмет уже недоступен.", show_alert=True)
                    return
                await con.execute("DELETE FROM inventory WHERE id=? AND quantity<=0", (asset_id,))
            await con.execute(
                "INSERT INTO trade_listings(seller_id,asset_type,asset_id,title,price,item_key,item_subtype,rarity,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (c.from_user.id,kind,asset_id,asset[1],price,asset[3],asset[4],asset[5],datetime.now().isoformat())
            )
            await con.commit()
        await show(c, f"✅ <b>ОБЪЯВЛЕНИЕ ОПУБЛИКОВАНО</b>\n{escape(asset[1])}\nЦена: {money(price)}", [("🏷️ Открыть рынок","trade_market"),("🏛 Торговая площадка","trade_home")])

    @dp.callback_query(F.data.startswith("trade_auction:"))
    async def trade_auction_create(c):
        try:
            _, kind, raw_id, raw_percent = c.data.split(":")
            asset_id, percent = int(raw_id), int(raw_percent)
        except ValueError:
            await c.answer("Некорректный лот.", show_alert=True)
            return
        if kind not in labels or percent not in (50,80,100):
            await c.answer("Недопустимая стартовая цена.", show_alert=True)
            return
        async with aiosqlite.connect(db.path) as con:
            await con.execute("BEGIN IMMEDIATE")
            asset = await owned_asset(con, c.from_user.id, kind, asset_id)
            if not asset or await is_listed(con, kind, asset_id):
                await con.rollback()
                await c.answer("Имущество уже недоступно или выставлено.", show_alert=True)
                return
            start_price = max(1000, int(asset[2]) * percent // 100)
            if kind == "item":
                cur = await con.execute("UPDATE inventory SET quantity=quantity-1 WHERE id=? AND user_id=? AND quantity>0 AND equipped=0", (asset_id,c.from_user.id))
                if not cur.rowcount:
                    await con.rollback()
                    await c.answer("Предмет уже недоступен.", show_alert=True)
                    return
                await con.execute("DELETE FROM inventory WHERE id=? AND quantity<=0", (asset_id,))
            ends = (datetime.now()+timedelta(minutes=90)).isoformat()
            await con.execute(
                "INSERT INTO trade_auctions(seller_id,asset_type,asset_id,title,start_price,ends_at,item_key,item_subtype,rarity) VALUES(?,?,?,?,?,?,?,?,?)",
                (c.from_user.id,kind,asset_id,asset[1],start_price,ends,asset[3],asset[4],asset[5])
            )
            await con.commit()
        await show(c, f"🔨 <b>ЛОТ ВЫСТАВЛЕН НА АУКЦИОН</b>\n{escape(asset[1])}\nСтарт: {money(start_price)}\nДлительность торгов: 90 минут.", [("🔨 Общий аукцион","trade_auctions"),("🏛 Торговая площадка","trade_home")])

    @dp.callback_query(F.data == "trade_market")
    async def trade_market(c):
        async with aiosqlite.connect(db.path) as con:
            rows = await (await con.execute(
                "SELECT l.id,l.asset_type,l.title,l.price,p.name FROM trade_listings l "
                "JOIN players p ON p.user_id=l.seller_id ORDER BY l.created_at DESC LIMIT 20"
            )).fetchall()
        if not rows:
            await show(c, "🏷️ <b>РЫНОК ИГРОКОВ</b>\nПока нет объявлений. Выставь своё имущество!", [("📦 Выставить имущество","trade_home")])
            return
        lines = ["🏷️ <b>РЫНОК ИГРОКОВ</b>"]
        buttons = []
        for lid, kind, title, price, seller in rows:
            emoji = labels.get(kind, ("","📦"))[1]
            lines.append(f"{emoji} {escape(title)} · {money(price)}\nПродавец: {escape(seller)}")
            buttons.append((f"Купить · {str(title)[:18]} · {money(price)}", f"trade_buy:{lid}"))
        await show(c, "\n".join(lines), buttons + [("🏛 Торговая площадка","trade_home")])

    @dp.callback_query(F.data.startswith("trade_buy:"))
    async def trade_buy(c):
        try:
            listing_id = int(c.data.split(":",1)[1])
        except ValueError:
            await c.answer("Объявление не найдено.", show_alert=True)
            return
        uid = c.from_user.id
        async with aiosqlite.connect(db.path) as con:
            await con.execute("BEGIN IMMEDIATE")
            row = await (await con.execute(
                "SELECT seller_id,asset_type,asset_id,title,price,item_key,item_subtype,rarity FROM trade_listings WHERE id=?",
                (listing_id,)
            )).fetchone()
            if not row:
                await con.rollback()
                await c.answer("Объявление уже закрыто.", show_alert=True)
                return
            seller,kind,asset_id,title,price,item_key,subtype,rarity = row
            if seller == uid:
                await con.rollback()
                await c.answer("Нельзя купить собственный лот.", show_alert=True)
                return
            buyer = await (await con.execute("SELECT cash FROM players WHERE user_id=?", (uid,))).fetchone()
            seller_exists = await (await con.execute("SELECT 1 FROM players WHERE user_id=?", (seller,))).fetchone()
            asset_ok = True
            if kind != "item":
                asset_ok = bool(await (await con.execute(
                    f"SELECT 1 FROM {asset_table(kind)} WHERE id=? AND user_id=?", (asset_id,seller)
                )).fetchone())
            if not buyer or buyer[0] < price or not seller_exists or not asset_ok:
                await con.rollback()
                await c.answer("Недостаточно денег или лот уже недоступен.", show_alert=True)
                return
            await con.execute("UPDATE players SET cash=cash-? WHERE user_id=?", (price,uid))
            await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (price,seller))
            await give_asset(con,uid,kind,asset_id,item_key,subtype,rarity)
            await con.execute("DELETE FROM trade_listings WHERE id=?", (listing_id,))
            await con.commit()
        await show(c, f"🎉 <b>ПОКУПКА УСПЕШНА!</b>\n{escape(title)}\nСписано: {money(price)}", [("🏷️ Рынок игроков","trade_market"),("🏛 Торговая площадка","trade_home")])

    @dp.callback_query(F.data == "trade_auctions")
    async def trade_auctions(c):
        await settle_expired()
        async with aiosqlite.connect(db.path) as con:
            rows = await (await con.execute(
                "SELECT a.id,a.asset_type,a.title,a.start_price,a.current_bid,a.seller_id,a.bidder_id,a.ends_at,p.name "
                "FROM trade_auctions a JOIN players p ON p.user_id=a.seller_id "
                "WHERE a.status='active' ORDER BY a.ends_at LIMIT 15"
            )).fetchall()
        if not rows:
            await show(c, "🔨 <b>ОБЩИЙ АУКЦИОН</b>\nАктивных торгов пока нет.", [("📦 Выставить лот","trade_home")])
            return
        lines = ["🔨 <b>ОБЩИЙ АУКЦИОН · 90 МИНУТ</b>"]
        buttons = []
        for aid,kind,title,start,bid,seller,bidder,ends,seller_name in rows:
            current = bid or start
            remaining_minutes = max(0, int((datetime.fromisoformat(ends)-datetime.now()).total_seconds()//60))
            emoji = labels.get(kind, ("","📦"))[1]
            lines.append(f"{emoji} <b>{escape(title)}</b>\nТекущая цена: {money(current)} · Осталось ~{remaining_minutes} мин.\nПродавец: {escape(seller_name)}")
            if seller != c.from_user.id:
                next_bid = start if not bid else max(start, bid + max(1000,bid*5//100))
                buttons.append((f"Ставка · {money(next_bid)}", f"trade_bid:{aid}"))
        await show(c, "\n\n".join(lines), buttons + [("🔄 Обновить","trade_auctions"),("🏛 Торговая площадка","trade_home")])

    @dp.callback_query(F.data.startswith("trade_bid:"))
    async def trade_bid(c):
        await settle_expired()
        try:
            aid = int(c.data.split(":",1)[1])
        except ValueError:
            await c.answer("Ставка некорректна.", show_alert=True)
            return
        uid = c.from_user.id
        async with aiosqlite.connect(db.path) as con:
            await con.execute("BEGIN IMMEDIATE")
            row = await (await con.execute(
                "SELECT seller_id,start_price,current_bid,bidder_id,ends_at FROM trade_auctions WHERE id=? AND status='active'",
                (aid,)
            )).fetchone()
            if not row:
                await con.rollback()
                await c.answer("Торги уже завершены.", show_alert=True)
                return
            seller,start,bid,old_bidder,ends = row
            if seller == uid or ends <= datetime.now().isoformat() or old_bidder == uid:
                await con.rollback()
                await c.answer("Ставка недоступна: выбери чужой лот или дождись следующего участника.", show_alert=True)
                return
            amount = max(start, bid + max(1000,bid*5//100))
            balance = await (await con.execute("SELECT cash FROM players WHERE user_id=?", (uid,))).fetchone()
            if not balance or balance[0] < amount:
                await con.rollback()
                await c.answer(f"Нужно {money(amount)} наличными.", show_alert=True)
                return
            await con.execute("UPDATE players SET cash=cash-? WHERE user_id=?", (amount,uid))
            if old_bidder and bid:
                await con.execute("UPDATE players SET cash=cash+? WHERE user_id=?", (bid,old_bidder))
            await con.execute("UPDATE trade_auctions SET current_bid=?,bidder_id=? WHERE id=?", (amount,uid,aid))
            await con.commit()
        await show(c, f"🔨 <b>СТАВКА ПРИНЯТА!</b>\nТвоя ставка: {money(amount)}\nДеньги удерживаются до конца торгов. Если ставку перебьют — вернутся.", [("🔨 Общий аукцион","trade_auctions")])

    # Make the new marketplace available from the legacy auctions and market screens too.
    @dp.callback_query(F.data == "trade_legacy")
    async def trade_legacy(c):
        await trade_home(c)

    await init_tables()

    async def settlement_worker():
        """Закрывает завершившиеся торги автоматически, не ожидая открытия меню."""
        while True:
            try:
                await settle_expired()
            except Exception as exc:
                print(f"Ошибка завершения торговой площадки: {exc}")
            await asyncio.sleep(60)

    task = asyncio.create_task(settlement_worker())
    _TRADING_BACKGROUND_TASKS.add(task)
    task.add_done_callback(_TRADING_BACKGROUND_TASKS.discard)
