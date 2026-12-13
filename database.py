
import aiosqlite
import os
import shutil
from pathlib import Path
from datetime import datetime


class Database:
    def __init__(self, path=None):
        configured_path = path or os.getenv("DATABASE_PATH")
        self.path = configured_path or "money_life.db"
        self.legacy_path = "money_life.db" if configured_path else None

    async def init(self):
        db_path = Path(self.path)
        db_path.parent.mkdir(parents=True, exist_ok=True)

        # Preserve an existing local database when moving to persistent storage.
        legacy_path = Path(self.legacy_path) if self.legacy_path else None
        if legacy_path and legacy_path.resolve() != db_path.resolve():
            if legacy_path.is_file() and not db_path.exists():
                shutil.copy2(legacy_path, db_path)

        async with aiosqlite.connect(self.path) as db:
            # Keep SQLite lightweight on the small Railway persistent volume.
            await db.execute("PRAGMA foreign_keys = ON")
            await db.execute("PRAGMA busy_timeout = 5000")
            await db.execute("PRAGMA synchronous = NORMAL")
            await db.execute("PRAGMA temp_store = MEMORY")
            await db.execute("PRAGMA cache_size = -2000")

            await db.executescript("""
            CREATE TABLE IF NOT EXISTS players (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                name TEXT NOT NULL,
                cash INTEGER NOT NULL DEFAULT 1000,
                bank INTEGER NOT NULL DEFAULT 0,
                level INTEGER NOT NULL DEFAULT 1,
                xp INTEGER NOT NULL DEFAULT 0,
                health INTEGER NOT NULL DEFAULT 100,
                energy INTEGER NOT NULL DEFAULT 100,
                strength INTEGER NOT NULL DEFAULT 10,
                defense INTEGER NOT NULL DEFAULT 10,
                reputation INTEGER NOT NULL DEFAULT 0,
                wanted INTEGER NOT NULL DEFAULT 0,
                vip TEXT DEFAULT 'none',
                last_daily TEXT DEFAULT '',
                last_work REAL DEFAULT 0,
                created_at TEXT NOT NULL,
                CHECK(cash >= 0),
                CHECK(bank >= 0),
                CHECK(health BETWEEN 0 AND 100),
                CHECK(energy BETWEEN 0 AND 100)
            );

            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                item_id TEXT NOT NULL,
                item_name TEXT NOT NULL,
                item_type TEXT NOT NULL,
                rarity TEXT DEFAULT 'common',
                quantity INTEGER DEFAULT 1,
                equipped INTEGER DEFAULT 0,
                purchased_at TEXT,
                FOREIGN KEY(user_id) REFERENCES players(user_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS cars (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                car_id TEXT NOT NULL,
                name TEXT NOT NULL,
                price INTEGER NOT NULL,
                condition INTEGER DEFAULT 100,
                tuning INTEGER DEFAULT 0,
                created_at TEXT,
                FOREIGN KEY(user_id) REFERENCES players(user_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS businesses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                business_id TEXT NOT NULL,
                name TEXT NOT NULL,
                level INTEGER DEFAULT 1,
                income INTEGER NOT NULL,
                expenses INTEGER DEFAULT 0,
                last_income TEXT,
                FOREIGN KEY(user_id) REFERENCES players(user_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS properties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                property_id TEXT NOT NULL,
                name TEXT NOT NULL,
                price INTEGER NOT NULL,
                rent INTEGER DEFAULT 0,
                level INTEGER DEFAULT 1,
                FOREIGN KEY(user_id) REFERENCES players(user_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                target_id INTEGER,
                amount INTEGER NOT NULL,
                operation TEXT NOT NULL,
                description TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES players(user_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS clans (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL,
                leader_id INTEGER NOT NULL,
                balance INTEGER DEFAULT 0,
                level INTEGER DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY(leader_id) REFERENCES players(user_id)
            );

            CREATE TABLE IF NOT EXISTS clan_members (
                user_id INTEGER PRIMARY KEY,
                clan_id INTEGER NOT NULL,
                role TEXT DEFAULT 'member',
                FOREIGN KEY(user_id) REFERENCES players(user_id)
                    ON DELETE CASCADE,
                FOREIGN KEY(clan_id) REFERENCES clans(id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS achievements (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                achievement_id TEXT NOT NULL,
                unlocked_at TEXT NOT NULL,
                UNIQUE(user_id, achievement_id),
                FOREIGN KEY(user_id) REFERENCES players(user_id)
                    ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS battles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                attacker_id INTEGER NOT NULL,
                defender_id INTEGER NOT NULL,
                winner_id INTEGER,
                reward INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS robberies (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                robbery_type TEXT NOT NULL,
                reward INTEGER DEFAULT 0,
                success INTEGER DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS casino_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                game TEXT NOT NULL,
                bet INTEGER NOT NULL,
                result INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS market_listings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seller_id INTEGER NOT NULL,
                item_type TEXT NOT NULL,
                item_id INTEGER NOT NULL,
                price INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_inventory_user
                ON inventory(user_id);

            CREATE INDEX IF NOT EXISTS idx_cars_user
                ON cars(user_id);

            CREATE INDEX IF NOT EXISTS idx_businesses_user
                ON businesses(user_id);

            CREATE INDEX IF NOT EXISTS idx_transactions_user
                ON transactions(user_id);

            CREATE INDEX IF NOT EXISTS idx_players_money
                ON players(cash, bank);
            """)

            await db.commit()
            await db.execute("PRAGMA optimize")

    async def register(self, user_id, username, name):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                INSERT INTO players (
                    user_id, username, name, created_at
                )
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username = excluded.username,
                    name = excluded.name
            """, (
                user_id,
                username,
                name,
                datetime.now().isoformat()
            ))
            await db.commit()

    async def get_player(self, user_id):
        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM players WHERE user_id = ?",
                (user_id,)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def add_money(self, user_id, amount, account="cash"):
        if amount <= 0 or account not in ("cash", "bank"):
            return False

        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                f"UPDATE players SET {account} = {account} + ? "
                "WHERE user_id = ?",
                (amount, user_id)
            )
            await db.commit()
            return cursor.rowcount > 0

    async def remove_money(self, user_id, amount, account="cash"):
        if amount <= 0 or account not in ("cash", "bank"):
            return False

        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute(
                f"UPDATE players SET {account} = {account} - ? "
                f"WHERE user_id = ? AND {account} >= ?",
                (amount, user_id, amount)
            )
            await db.commit()
            return cursor.rowcount > 0

    async def transfer(self, sender_id, receiver_id, amount):
        if amount <= 0 or sender_id == receiver_id:
            return False

        async with aiosqlite.connect(self.path) as db:
            await db.execute("BEGIN IMMEDIATE")

            try:
                cursor = await db.execute("""
                    UPDATE players
                    SET cash = cash - ?
                    WHERE user_id = ? AND cash >= ?
                """, (amount, sender_id, amount))

                if cursor.rowcount == 0:
                    await db.rollback()
                    return False

                cursor = await db.execute("""
                    UPDATE players
                    SET cash = cash + ?
                    WHERE user_id = ?
                """, (amount, receiver_id))

                if cursor.rowcount == 0:
                    await db.rollback()
                    return False

                now = datetime.now().isoformat()

                await db.execute("""
                    INSERT INTO transactions
                    (user_id, target_id, amount, operation,
                     description, created_at)
                    VALUES (?, ?, ?, 'transfer', ?, ?)
                """, (
                    sender_id, receiver_id, amount,
                    "Перевод игроку", now
                ))

                await db.commit()
                return True

            except Exception:
                await db.rollback()
                raise

    async def get_top_players(self, limit=10):
        limit = max(1, min(int(limit), 100))

        async with aiosqlite.connect(self.path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT user_id, name, cash, bank,
                       cash + bank AS total
                FROM players
                ORDER BY total DESC
                LIMIT ?
            """, (limit,))

            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def add_xp(self, user_id, amount):
        if amount <= 0:
            return False

        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("""
                SELECT level, xp FROM players
                WHERE user_id = ?
            """, (user_id,))

            player = await cursor.fetchone()

            if not player:
                return False

            level, xp = player
            xp += amount

            while xp >= level * 100:
                xp -= level * 100
                level += 1

            await db.execute("""
                UPDATE players
                SET level = ?, xp = ?
                WHERE user_id = ?
            """, (level, xp, user_id))

            await db.commit()
            return level
