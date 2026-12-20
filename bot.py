
import os
import logging
import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, ContextTypes, filters,
)

# LOVINKA WORLD — safer native Telegram bot
# Python 3.10+ | python-telegram-bot==21.10

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
DB_PATH = os.getenv("DATABASE_PATH", "lovinka_world.db")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or "0")

# Telegram API URL manzillarida bot token bo‘ladi.
logging.basicConfig(format="%(asctime)s | %(levelname)s | %(name)s | %(message)s", level=logging.INFO)
for logger_name in ("httpx", "httpcore", "telegram", "telegram.ext"):
    logging.getLogger(logger_name).setLevel(logging.WARNING)
log = logging.getLogger("lovinka")

AGE, GENDER, COUNTRY, CITY, LANGUAGE, INTERESTS, BIO, PHOTO = range(8)


def now():
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS age_verifications (
            user_id INTEGER PRIMARY KEY, verified_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY, age INTEGER NOT NULL CHECK(age BETWEEN 18 AND 99),
            gender TEXT NOT NULL, country TEXT NOT NULL, city TEXT NOT NULL,
            language TEXT NOT NULL, interests TEXT NOT NULL, bio TEXT NOT NULL,
            photo_id TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS likes (
            from_id INTEGER NOT NULL, to_id INTEGER NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(from_id,to_id)
        );
        CREATE TABLE IF NOT EXISTS matches (
            user1 INTEGER NOT NULL, user2 INTEGER NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(user1,user2), CHECK(user1 < user2)
        );
        CREATE TABLE IF NOT EXISTS blocks (
            blocker INTEGER NOT NULL, blocked INTEGER NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(blocker,blocked)
        );
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT, reporter INTEGER NOT NULL,
            reported INTEGER NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chat_sessions (
            user1 INTEGER NOT NULL, user2 INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 0,
            requested_by INTEGER, updated_at TEXT NOT NULL,
            PRIMARY KEY(user1,user2), CHECK(user1 < user2)
        );
        CREATE INDEX IF NOT EXISTS idx_users_active ON users(active);
        CREATE INDEX IF NOT EXISTS idx_likes_to ON likes(to_id);
        CREATE INDEX IF NOT EXISTS idx_reports_created ON reports(created_at);
        """)


def get_user(uid):
    with db() as c:
        return c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()


def is_verified(uid):
    with db() as c:
        return c.execute("SELECT 1 FROM age_verifications WHERE user_id=?", (uid,)).fetchone() is not None


def pair(a, b):
    return tuple(sorted((int(a), int(b))))


def is_matched(a, b):
    x, y = pair(a, b)
    with db() as c:
        return c.execute("SELECT 1 FROM matches WHERE user1=? AND user2=?", (x, y)).fetchone() is not None


def blocked_either(a, b):
    with db() as c:
        return c.execute(
            "SELECT 1 FROM blocks WHERE (blocker=? AND blocked=?) OR (blocker=? AND blocked=?)",
            (a, b, b, a)
        ).fetchone() is not None


def menu():
    return ReplyKeyboardMarkup([
        [KeyboardButton("🔎 Odamlarni topish"), KeyboardButton("👤 Profilim")],
        [KeyboardButton("💞 Matchlarim"), KeyboardButton("⚙️ Sozlamalar")],
        [KeyboardButton("ℹ️ Yordam")]
    ], resize_keyboard=True)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_verified(uid):
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("18+ | Davom etish", callback_data="age:yes"),
            InlineKeyboardButton("18 yoshga to‘lmaganman", callback_data="age:no")
        ]])
        await update.effective_message.reply_text(
            "💎 LOVINKA WORLD\n\nPlatforma faqat 18 yoshdan kattalar uchun. Davom etish orqali 18+ ekaningizni tasdiqlaysiz.",
            reply_markup=kb
        )
        return
    await update.effective_message.reply_text(
        "💎 LOVINKA WORLD ga xush kelibsiz!", reply_markup=menu()
    )


async def age_gate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "age:no":
        await q.edit_message_text("Kechirasiz, platforma faqat 18 yoshdan kattalar uchun.")
        return
    with db() as c:
        c.execute("INSERT OR REPLACE INTO age_verifications VALUES (?,?)", (q.from_user.id, now()))
    await q.edit_message_text("18+ tasdiqlandi. Endi /register buyrug‘i orqali profilingizni yarating.")


async def register(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not is_verified(uid):
        await update.message.reply_text("Avval /start orqali 18+ tasdig‘idan o‘ting.")
        return ConversationHandler.END
    if get_user(uid):
        await update.message.reply_text("Sizda profil mavjud.", reply_markup=menu())
        return ConversationHandler.END
    await update.message.reply_text("Yoshingizni kiriting (18–99):")
    return AGE


async def age_step(update, context):
    try:
        age = int(update.message.text.strip())
        if not 18 <= age <= 99:
            raise ValueError
    except ValueError:
        await update.message.reply_text("18 dan 99 gacha bo‘lgan yoshni kiriting.")
        return AGE
    context.user_data["age"] = age
    await update.message.reply_text(
        "Jinsingizni tanlang:",
        reply_markup=ReplyKeyboardMarkup([["Erkak", "Ayol"]], resize_keyboard=True, one_time_keyboard=True)
    )
    return GENDER


async def gender_step(update, context):
    value = update.message.text.strip()
    if value not in ("Erkak", "Ayol"):
        await update.message.reply_text("Erkak yoki Ayol deb tanlang.")
        return GENDER
    context.user_data["gender"] = value
    await update.message.reply_text("Mamlakatingiz?")
    return COUNTRY


async def country_step(update, context):
    v = update.message.text.strip()
    if not v or len(v) > 60:
        await update.message.reply_text("Mamlakat nomini 1–60 belgi bilan kiriting.")
        return COUNTRY
    context.user_data["country"] = v
    await update.message.reply_text("Shahringiz?")
    return CITY


async def city_step(update, context):
    v = update.message.text.strip()
    if not v or len(v) > 60:
        await update.message.reply_text("Shahar nomini 1–60 belgi bilan kiriting.")
        return CITY
    context.user_data["city"] = v
    await update.message.reply_text("Qaysi tillarda gaplashasiz?")
    return LANGUAGE


async def language_step(update, context):
    context.user_data["language"] = update.message.text.strip()[:100]
    await update.message.reply_text("Qiziqishlaringiz? (masalan: sayohat, kino, sport)")
    return INTERESTS


async def interests_step(update, context):
    context.user_data["interests"] = update.message.text.strip()[:250]
    await update.message.reply_text("O‘zingiz haqingizda qisqacha yozing:")
    return BIO


async def bio_step(update, context):
    context.user_data["bio"] = update.message.text.strip()[:500]
    await update.message.reply_text("Profilingiz uchun bitta surat yuboring:")
    return PHOTO


async def photo_step(update, context):
    if not update.message.photo:
        await update.message.reply_text("Iltimos, suratni rasm ko‘rinishida yuboring.")
        return PHOTO
    uid, p = update.effective_user.id, context.user_data
    if not is_verified(uid):
        context.user_data.clear()
        await update.message.reply_text("18+ tasdig‘i topilmadi. /start dan qayta boshlang.")
        return ConversationHandler.END
    with db() as c:
        c.execute("""
            INSERT INTO users(user_id,age,gender,country,city,language,interests,bio,photo_id,active,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,1,?)
        """, (
            uid, p["age"], p["gender"], p["country"], p["city"],
            p["language"], p["interests"], p["bio"],
            update.message.photo[-1].file_id, now()
        ))
    context.user_data.clear()
    await update.message.reply_text("🎉 Profilingiz yaratildi!", reply_markup=menu())
    return ConversationHandler.END


async def cancel(update, context):
    context.user_data.clear()
    await update.message.reply_text("Ro‘yxatdan o‘tish bekor qilindi.", reply_markup=menu())
    return ConversationHandler.END

