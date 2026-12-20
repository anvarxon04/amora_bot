
import os
import logging
import sqlite3
from datetime import datetime
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, ContextTypes, filters
)

# LOVINKA WORLD — Telegram dating bot
# Python 3.10+ | python-telegram-bot 21.10

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
DB_PATH = os.getenv("DATABASE_PATH", "lovinka_world.db")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO
)
log = logging.getLogger("lovinka")

AGE, GENDER, COUNTRY, CITY, LANGUAGE, INTERESTS, BIO, PHOTO = range(8)

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            age INTEGER,
            gender TEXT,
            country TEXT,
            city TEXT,
            language TEXT,
            interests TEXT,
            bio TEXT,
            photo_id TEXT,
            active INTEGER DEFAULT 1,
            created_at TEXT
        );
        CREATE TABLE IF NOT EXISTS likes (
            from_id INTEGER,
            to_id INTEGER,
            created_at TEXT,
            PRIMARY KEY(from_id, to_id)
        );
        CREATE TABLE IF NOT EXISTS matches (
            user1 INTEGER,
            user2 INTEGER,
            created_at TEXT,
            PRIMARY KEY(user1, user2)
        );
        CREATE TABLE IF NOT EXISTS blocks (
            blocker INTEGER,
            blocked INTEGER,
            created_at TEXT,
            PRIMARY KEY(blocker, blocked)
        );
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reporter INTEGER,
            reported INTEGER,
            reason TEXT,
            created_at TEXT
        );
        """)

def get_user(uid):
    with db() as c:
        return c.execute(
            "SELECT * FROM users WHERE user_id=?", (uid,)
        ).fetchone()

def is_matched(a, b):
    x, y = sorted((a, b))
    with db() as c:
        return c.execute(
            "SELECT 1 FROM matches WHERE user1=? AND user2=?", (x, y)
        ).fetchone() is not None

def blocked_either(a, b):
    with db() as c:
        return c.execute("""
            SELECT 1 FROM blocks
            WHERE (blocker=? AND blocked=?) OR (blocker=? AND blocked=?)
        """, (a, b, b, a)).fetchone() is not None

def menu():
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("🔎 Odamlarni topish"), KeyboardButton("👤 Profilim")],
            [KeyboardButton("💞 Matchlarim"), KeyboardButton("⚙️ Sozlamalar")],
            [KeyboardButton("ℹ️ Yordam")]
        ],
        resize_keyboard=True
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    user = get_user(uid)
    if user:
        await update.message.reply_text(
            "💎 LOVINKA WORLD ga xush kelibsiz!\n\n"
            "Yangi tanishuvlar sizni kutmoqda.",
            reply_markup=menu()
        )
        return ConversationHandler.END

    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("18 yosh yoki undan kattaman — roziman", callback_data="age_yes"),
        InlineKeyboardButton("18 yoshga to‘lmaganman", callback_data="age_no")
    ]])
    await update.message.reply_text(
        "✨ LOVINKA WORLD\n\n"
        "Bu platforma faqat 18 yoshdan kattalar uchun.\n"
        "Davom etish orqali yoshingiz 18 yoki undan katta ekanini tasdiqlaysiz.",
        reply_markup=keyboard
    )
    return ConversationHandler.END

async def age_gate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "age_no":
        await q.edit_message_text(
            "Kechirasiz, LOVINKA WORLD faqat 18 yoshdan kattalar uchun."
        )
        return
    await q.edit_message_text("Ro‘yxatdan o‘tish boshlanadi. /register buyrug‘ini yuboring.")

async def register(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if get_user(update.effective_user.id):
        await update.message.reply_text("Sizda allaqachon profil mavjud.", reply_markup=menu())
        return ConversationHandler.END
    await update.message.reply_text("Yoshingizni kiriting (18–99):")
    return AGE

async def age_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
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
        reply_markup=ReplyKeyboardMarkup(
            [["Erkak", "Ayol"]], resize_keyboard=True, one_time_keyboard=True
        )
    )
    return GENDER

async def gender_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    value = update.message.text.strip()
    if value not in ("Erkak", "Ayol"):
        await update.message.reply_text("Erkak yoki Ayol deb tanlang.")
        return GENDER
    context.user_data["gender"] = value
    await update.message.reply_text("Qaysi mamlakatdasiz?")
    return COUNTRY

async def country_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["country"] = update.message.text.strip()[:60]
    await update.message.reply_text("Qaysi shahar?")
    return CITY

async def city_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["city"] = update.message.text.strip()[:60]
    await update.message.reply_text("Qaysi tillarda gaplashasiz?")
    return LANGUAGE

async def language_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["language"] = update.message.text.strip()[:100]
    await update.message.reply_text("Qiziqishlaringizni yozing (masalan: sayohat, kino, sport):")
    return INTERESTS

async def interests_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["interests"] = update.message.text.strip()[:250]
    await update.message.reply_text("O‘zingiz haqingizda qisqacha yozing:")
    return BIO

async def bio_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["bio"] = update.message.text.strip()[:500]
    await update.message.reply_text("Endi profilingiz uchun bitta surat yuboring:")
    return PHOTO

async def photo_step(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message.photo:
        await update.message.reply_text("Iltimos, suratni rasm ko‘rinishida yuboring.")
        return PHOTO
    uid = update.effective_user.id
    p = context.user_data
    photo_id = update.message.photo[-1].file_id
    with db() as c:
        c.execute("""
            INSERT OR REPLACE INTO users
            (user_id, age, gender, country, city, language, interests, bio, photo_id, active, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
        """, (
            uid, p["age"], p["gender"], p["country"], p["city"],
            p["language"], p["interests"], p["bio"], photo_id,
            datetime.utcnow().isoformat()
        ))
    context.user_data.clear()
    await update.message.reply_text(
        "🎉 Profilingiz yaratildi!\n\nEndi yangi insonlar bilan tanishishingiz mumkin.",
        reply_markup=menu()
    )
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Ro‘yxatdan o‘tish bekor qilindi.", reply_markup=menu())
    return ConversationHandler.END

async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = get_user(update.effective_user.id)
    if not u:
        await update.message.reply_text("Avval /register orqali profil yarating.")
        return
    caption = (
        f"👤 Profilingiz\n\n"
        f"Yosh: {u['age']}\nJins: {u['gender']}\n"
        f"Manzil: {u['city']}, {u['country']}\n"
        f"Tillar: {u['language']}\nQiziqishlar: {u['interests']}\n\n"
        f"{u['bio']}"
    )
    await update.message.reply_photo(u["photo_id"], caption=caption)

async def discover(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    if not get_user(uid):
        await update.message.reply_text("Avval /register orqali profil yarating.")
        return
    with db() as c:
        candidates = c.execute("""
            SELECT * FROM users
            WHERE active=1 AND user_id != ?
            AND user_id NOT IN (SELECT to_id FROM likes WHERE from_id=?)
            AND user_id NOT IN (SELECT blocked FROM blocks WHERE blocker=?)
            AND user_id NOT IN (SELECT blocker FROM blocks WHERE blocked=?)
            ORDER BY RANDOM() LIMIT 1
        """, (uid, uid, uid, uid)).fetchone()

    if not candidates:
        await update.message.reply_text("Hozircha yangi profillar yo‘q. Keyinroq yana urinib ko‘ring.")
        return

    context.user_data["shown_profile"] = candidates["user_id"]
    caption = (
        f"✨ {candidates['age']} yosh\n"
        f"📍 {candidates['city']}, {candidates['country']}\n"
        f"🗣 {candidates['language']}\n"
        f"❤️ {candidates['interests']}\n\n"
        f"{candidates['bio']}"
    )
    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("❤️ Yoqdi", callback_data=f"like:{candidates['user_id']}"),
            InlineKeyboardButton("👎 O‘tkazish", callback_data=f"pass:{candidates['user_id']}")
        ],
        [InlineKeyboardButton("🚩 Shikoyat", callback_data=f"report:{candidates['user_id']}"),
         InlineKeyboardButton("⛔ Bloklash", callback_data=f"block:{candidates['user_id']}")]
    ])
    await update.message.reply_photo(candidates["photo_id"], caption=caption, reply_markup=keyboard)

async def profile_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    action, target_text = q.data.split(":")
    uid, target = q.from_user.id, int(target_text)

    if action == "pass":
        await q.edit_message_caption(caption="Profil o‘tkazib yuborildi.")
        return

    if action == "like":
        with db() as c:
            c.execute(
                "INSERT OR IGNORE INTO likes VALUES (?, ?, ?)",
                (uid, target, datetime.utcnow().isoformat())
            )
            reciprocal = c.execute(
                "SELECT 1 FROM likes WHERE from_id=? AND to_id=?", (target, uid)
            ).fetchone()
            if reciprocal:
                a, b = sorted((uid, target))
                c.execute(
                    "INSERT OR IGNORE INTO matches VALUES (?, ?, ?)",
                    (a, b, datetime.utcnow().isoformat())
                )
        if reciprocal:
            await q.edit_message_caption(caption="💞 Bu o‘zaro Match! Endi suhbatni boshlashingiz mumkin.")
            try:
                await context.bot.send_message(target, "💞 Sizda yangi Match bor! /matches orqali ko‘ring.")
            except Exception:
                pass
            await context.bot.send_message(uid, "💞 Yangi Match! /matches orqali suhbatni boshlang.")
        else:
            await q.edit_message_caption(caption="❤️ Like yuborildi!")
        return

    if action == "block":
        with db() as c:
            c.execute(
                "INSERT OR IGNORE INTO blocks VALUES (?, ?, ?)",
                (uid, target, datetime.utcnow().isoformat())
            )
        await q.edit_message_caption(caption="⛔ Foydalanuvchi bloklandi.")
        return

    if action == "report":
        with db() as c:
            c.execute(
                "INSERT INTO reports (reporter, reported, reason, created_at) VALUES (?, ?, ?, ?)",
                (uid, target, "Profil orqali shikoyat", datetime.utcnow().isoformat())
            )
        await q.edit_message_caption(caption="🚩 Shikoyatingiz qabul qilindi. Rahmat.")
        if ADMIN_ID:
            try:
                await context.bot.send_message(
                    ADMIN_ID, f"🚩 Yangi shikoyat\nYuboruvchi: {uid}\nProfil: {target}"
                )
            except Exception:
                pass

async def matches(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    with db() as c:
        rows = c.execute("""
            SELECT user1, user2 FROM matches WHERE user1=? OR user2=?
        """, (uid, uid)).fetchall()
    if not rows:
        await update.message.reply_text("Hozircha Match yo‘q.")
        return
    buttons = []
    for row in rows:
        partner = row["user2"] if row["user1"] == uid else row["user1"]
        u = get_user(partner)
        if u and not blocked_either(uid, partner):
            buttons.append([InlineKeyboardButton(
                f"💬 {u['age']} yosh — {u['city']}",
                callback_data=f"chat:{partner}"
            )])
    await update.message.reply_text(
        "💞 Matchlaringiz. Suhbatni boshlash uchun tanlang:",
        reply_markup=InlineKeyboardMarkup(buttons) if buttons else None
    )

async def choose_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    partner = int(q.data.split(":")[1])
    uid = q.from_user.id
    if not is_matched(uid, partner) or blocked_either(uid, partner):
        await q.edit_message_text("Bu suhbat mavjud emas.")
        return
    context.user_data["chat_partner"] = partner
    await q.edit_message_text(
        "💬 Suhbat rejimi yoqildi.\n"
        "Yozgan xabarlaringiz Match’ingizga yuboriladi.\n"
        "Suhbatdan chiqish uchun /stopchat yuboring."
    )
    try:
        await context.bot.send_message(partner, "💬 Match’ingiz suhbatni boshladi.")
    except Exception:
        pass

async def relay_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    partner = context.user_data.get("chat_partner")
    if not partner:
        return
    if not is_matched(uid, partner) or blocked_either(uid, partner):
        context.user_data.pop("chat_partner", None)
        await update.message.reply_text("Suhbat yopildi.")
        return
    try:
        await context.bot.send_message(partner, "💬 Match’ingiz:")
        await context.bot.copy_message(
            chat_id=partner,
            from_chat_id=update.effective_chat.id,
            message_id=update.message.message_id
        )
    except Exception:
        await update.message.reply_text("Xabar yuborilmadi. Qayta urinib ko‘ring.")

async def stopchat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("chat_partner", None)
    await update.message.reply_text("Suhbat rejimidan chiqdingiz.", reply_markup=menu())

async def delete_account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    with db() as c:
        c.execute("DELETE FROM users WHERE user_id=?", (uid,))
        c.execute("DELETE FROM likes WHERE from_id=? OR to_id=?", (uid, uid))
        c.execute("DELETE FROM matches WHERE user1=? OR user2=?", (uid, uid))
        c.execute("DELETE FROM blocks WHERE blocker=? OR blocked=?", (uid, uid))
        c.execute("DELETE FROM reports WHERE reporter=? OR reported=?", (uid, uid))
    context.user_data.clear()
    await update.message.reply_text("Profilingiz va unga tegishli ma’lumotlar o‘chirildi.")

async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "💎 LOVINKA WORLD yordam\n\n"
        "/start — boshlash\n/register — profil yaratish\n"
        "/matches — Matchlar\n/stopchat — suhbatdan chiqish\n"
        "/delete — akkauntni o‘chirish\n\n"
        "Maxfiylik: suhbat faqat o‘zaro Matchdan keyin ishlaydi. "
        "Telefon raqamingiz yoki Telegram profilingiz avtomatik oshkor qilinmaydi."
    )

async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "👤 Profilim":
        await profile(update, context)
    elif text == "🔎 Odamlarni topish":
        await discover(update, context)
    elif text == "💞 Matchlarim":
        await matches(update, context)
    elif text == "⚙️ Sozlamalar":
        await update.message.reply_text(
            "Sozlamalar:\n/delete — akkauntni o‘chirish\n"
            "/stopchat — suhbatni to‘xtatish"
        )
    elif text == "ℹ️ Yordam":
        await help_cmd(update, context)
    else:
        await relay_message(update, context)

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.exception("Bot xatosi:", exc_info=context.error)

def main():
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN Railway Variables ichida topilmadi.")
    init_db()
    app = Application.builder().token(BOT_TOKEN).build()

    registration = ConversationHandler(
        entry_points=[CommandHandler("register", register)],
        states={
            AGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, age_step)],
            GENDER: [MessageHandler(filters.TEXT & ~filters.COMMAND, gender_step)],
            COUNTRY: [MessageHandler(filters.TEXT & ~filters.COMMAND, country_step)],
            CITY: [MessageHandler(filters.TEXT & ~filters.COMMAND, city_step)],
            LANGUAGE: [MessageHandler(filters.TEXT & ~filters.COMMAND, language_step)],
            INTERESTS: [MessageHandler(filters.TEXT & ~filters.COMMAND, interests_step)],
            BIO: [MessageHandler(filters.TEXT & ~filters.COMMAND, bio_step)],
            PHOTO: [MessageHandler(filters.PHOTO, photo_step)]
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(age_gate, pattern="^age_(yes|no)$"))
    app.add_handler(registration)
    app.add_handler(CommandHandler("matches", matches))
    app.add_handler(CommandHandler("stopchat", stopchat))
    app.add_handler(CommandHandler("delete", delete_account))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(profile_action, pattern="^(like|pass|report|block):"))
    app.add_handler(CallbackQueryHandler(choose_chat, pattern="^chat:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.add_handler(MessageHandler(filters.PHOTO, relay_message))
    app.add_error_handler(error_handler)

    log.info("LOVINKA WORLD ishga tushmoqda...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()


