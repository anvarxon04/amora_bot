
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
    async def profile(update: Update, context: ContextTypes.DEFAULT_TYPE):
    u = get_user(update.effective_user.id)
    if not u:
        await update.effective_message.reply_text("Avval /register orqali profil yarating.")
        return

    caption = (
        f"👤 PROFILINGIZ\n\n"
        f"🎂 Yosh: {u['age']}\n"
        f"👤 Jins: {u['gender']}\n"
        f"📍 Manzil: {u['city']}, {u['country']}\n"
        f"🗣 Tillar: {u['language']}\n"
        f"❤️ Qiziqishlar: {u['interests']}\n\n"
        f"{u['bio']}"
    )
    await update.effective_message.reply_photo(
        photo=u["photo_id"], caption=caption
    )


async def discover(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    if not get_user(uid):
        await update.effective_message.reply_text("Avval /register orqali profil yarating.")
        return

    with db() as c:
        candidate = c.execute("""
            SELECT * FROM users
            WHERE active=1 AND user_id != ?
            AND user_id NOT IN (SELECT to_id FROM likes WHERE from_id=?)
            AND user_id NOT IN (SELECT blocked FROM blocks WHERE blocker=?)
            AND user_id NOT IN (SELECT blocker FROM blocks WHERE blocked=?)
            ORDER BY RANDOM()
            LIMIT 1
        """, (uid, uid, uid, uid)).fetchone()

    if not candidate:
        await update.effective_message.reply_text(
            "Hozircha yangi profillar yo‘q. Keyinroq yana urinib ko‘ring."
        )
        return

    context.user_data["shown_profile"] = candidate["user_id"]

    caption = (
        f"✨ {candidate['age']} yosh\n"
        f"📍 {candidate['city']}, {candidate['country']}\n"
        f"🗣 {candidate['language']}\n"
        f"❤️ {candidate['interests']}\n\n"
        f"{candidate['bio']}"
    )

    keyboard = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("❤️ Yoqdi", callback_data=f"like:{candidate['user_id']}"),
            InlineKeyboardButton("👎 O‘tkazish", callback_data=f"pass:{candidate['user_id']}")
        ],
        [
            InlineKeyboardButton("🚩 Shikoyat", callback_data=f"report:{candidate['user_id']}"),
            InlineKeyboardButton("⛔ Bloklash", callback_data=f"block:{candidate['user_id']}")
        ]
    ])

    await update.effective_message.reply_photo(
        photo=candidate["photo_id"],
        caption=caption,
        reply_markup=keyboard
    )


async def profile_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    try:
        action, target_text = q.data.split(":", 1)
        uid = q.from_user.id
        target = int(target_text)
    except (ValueError, AttributeError):
        await q.edit_message_caption(caption="Noto‘g‘ri so‘rov.")
        return

    if uid == target or not get_user(uid) or not get_user(target):
        await q.edit_message_caption(caption="Bu profil endi mavjud emas.")
        return

    if blocked_either(uid, target):
        await q.edit_message_caption(caption="Bu profil bilan aloqa cheklangan.")
        return

    if action == "pass":
        await q.edit_message_caption(caption="Profil o‘tkazib yuborildi.")
        return

    if action == "like":
        with db() as c:
            c.execute(
                "INSERT OR IGNORE INTO likes VALUES (?,?,?)",
                (uid, target, now())
            )
            reciprocal = c.execute(
                "SELECT 1 FROM likes WHERE from_id=? AND to_id=?",
                (target, uid)
            ).fetchone() is not None

            if reciprocal:
                a, b = pair(uid, target)
                c.execute(
                    "INSERT OR IGNORE INTO matches VALUES (?,?,?)",
                    (a, b, now())
                )

        if reciprocal:
            await q.edit_message_caption(
                caption="💞 O‘zaro MATCH! Endi suhbatni boshlashingiz mumkin."
            )
            for person in (uid, target):
                try:
                    await context.bot.send_message(
                        person,
                        "💞 Sizda yangi Match bor! Matchlaringiz bo‘limiga o‘ting."
                    )
                except Exception:
                    log.warning("Match xabari yuborilmadi.")
        else:
            await q.edit_message_caption(caption="❤️ Like yuborildi!")
        return

    if action == "block":
        with db() as c:
            c.execute(
                "INSERT OR IGNORE INTO blocks VALUES (?,?,?)",
                (uid, target, now())
            )
            a, b = pair(uid, target)
            c.execute(
                "DELETE FROM chat_sessions WHERE user1=? AND user2=?",
                (a, b)
            )
        context.user_data.pop("chat_partner", None)
        await q.edit_message_caption(caption="⛔ Foydalanuvchi bloklandi.")
        return

    if action == "report":
        with db() as c:
            c.execute(
                """INSERT INTO reports(reporter,reported,reason,created_at)
                   VALUES(?,?,?,?)""",
                (uid, target, "Profil orqali shikoyat", now())
            )

        await q.edit_message_caption(caption="🚩 Shikoyatingiz qabul qilindi.")
        if ADMIN_ID:
            try:
                await context.bot.send_message(
                    ADMIN_ID,
                    f"🚩 Yangi shikoyat\nYuboruvchi ID: {uid}\nProfil ID: {target}"
                )
            except Exception:
                log.warning("Adminga shikoyat xabari yuborilmadi.")


async def matches(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    with db() as c:
        rows = c.execute(
            "SELECT user1,user2 FROM matches WHERE user1=? OR user2=?",
            (uid, uid)
        ).fetchall()

    buttons = []
    for row in rows:
        partner = row["user2"] if row["user1"] == uid else row["user1"]
        u = get_user(partner)

        if u and u["active"] and not blocked_either(uid, partner):
            buttons.append([
                InlineKeyboardButton(
                    f"💬 {u['age']} yosh — {u['city']}",
                    callback_data=f"chat:{partner}"
                )
            ])

    if not buttons:
        await update.effective_message.reply_text("Hozircha faol Matchlaringiz yo‘q.")
        return

    await update.effective_message.reply_text(
        "💞 MATCHLARINGIZ\n\nSuhbatni boshlash uchun tanlang:",
        reply_markup=InlineKeyboardMarkup(buttons)
    )


async def choose_chat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    try:
        partner = int(q.data.split(":", 1)[1])
    except ValueError:
        await q.edit_message_text("Noto‘g‘ri so‘rov.")
        return

    uid = q.from_user.id
    if (
        uid == partner
        or not is_matched(uid, partner)
        or blocked_either(uid, partner)
        or not get_user(uid)
        or not get_user(partner)
    ):
        await q.edit_message_text("Bu suhbat mavjud emas.")
        return

    a, b = pair(uid, partner)

    with db() as c:
        session = c.execute(
            "SELECT * FROM chat_sessions WHERE user1=? AND user2=?",
            (a, b)
        ).fetchone()

        if session and session["active"]:
            context.user_data["chat_partner"] = partner
            await q.edit_message_text(
                "💬 Suhbat faol. Xabarlaringiz Match’ingizga yuboriladi.\n"
                "To‘xtatish: /stopchat"
            )
            return

        if session and session["requested_by"] == uid:
            await q.edit_message_text(
                "⏳ Suhbat so‘rovingiz ikkinchi tomon javobini kutmoqda."
            )
            return

        if session and session["requested_by"] == partner:
            c.execute(
                """UPDATE chat_sessions
                   SET active=1, requested_by=NULL, updated_at=?
                   WHERE user1=? AND user2=?""",
                (now(), a, b)
            )
            context.user_data["chat_partner"] = partner
            await q.edit_message_text(
                "💞 Ikkalangiz ham rozilik berdingiz! Suhbat boshlandi.\n"
                "To‘xtatish: /stopchat"
            )
            try:
                await context.bot.send_message(
                    partner,
                    "💞 Suhbat so‘rovingiz qabul qilindi! Suhbat boshlandi."
                )
            except Exception:
                pass
            return

        c.execute(
            """INSERT OR REPLACE INTO chat_sessions
               (user1,user2,active,requested_by,updated_at)
               VALUES(?,?,0,?,?)""",
            (a, b, 0, uid, now())
        )

    await q.edit_message_text(
        "💌 Suhbat so‘rovi yuborildi. Ikkinchi tomon rozilik bersa, suhbat ochiladi."
    )

    try:
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Roziman", callback_data=f"chat:{uid}")
        ]])
        await context.bot.send_message(
            partner,
            "💌 Match’ingiz siz bilan suhbatlashmoqchi. Rozimisiz?",
            reply_markup=kb
        )
    except Exception:
        log.warning("Suhbat so‘rovi yuborilmadi.")
async def relay_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    partner = context.user_data.get("chat_partner")

    if not partner:
        return

    if blocked_either(uid, partner) or not is_matched(uid, partner):
        context.user_data.pop("chat_partner", None)
        await update.effective_message.reply_text("Suhbat yopildi.")
        return

    a, b = pair(uid, partner)

    with db() as c:
        session = c.execute(
            """SELECT active FROM chat_sessions
               WHERE user1=? AND user2=?""",
            (a, b)
        ).fetchone()

    if not session or not session["active"]:
        context.user_data.pop("chat_partner", None)
        await update.effective_message.reply_text("Suhbat uchun rozilik bekor qilingan.")
        return

    try:
        await context.bot.copy_message(
            chat_id=partner,
            from_chat_id=update.effective_chat.id,
            message_id=update.effective_message.message_id
        )
    except Exception:
        await update.effective_message.reply_text(
            "Xabar yuborilmadi. Qayta urinib ko‘ring."
        )


async def stopchat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    partner = context.user_data.pop("chat_partner", None)

    if partner:
        a, b = pair(uid, partner)
        with db() as c:
            c.execute(
                """UPDATE chat_sessions SET active=0,
                   requested_by=NULL, updated_at=?
                   WHERE user1=? AND user2=?""",
                (now(), a, b)
            )
        try:
            await context.bot.send_message(
                partner,
                "ℹ️ Match’ingiz suhbatni to‘xtatdi."
            )
        except Exception:
            pass

    await update.effective_message.reply_text(
        "Suhbat rejimidan chiqdingiz.",
        reply_markup=menu()
    )


async def delete_account(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("🗑 Ha, o‘chirish", callback_data="delete:yes"),
        InlineKeyboardButton("Bekor qilish", callback_data="delete:no")
    ]])

    await update.effective_message.reply_text(
        "⚠️ Profilingiz, Matchlaringiz va tegishli ma’lumotlaringiz o‘chiriladi. "
        "Bu amalni qaytarib bo‘lmaydi.\n\nDavom etasizmi?",
        reply_markup=keyboard
    )


async def delete_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    uid = q.from_user.id

    if q.data == "delete:no":
        await q.edit_message_text("O‘chirish bekor qilindi.")
        return

    with db() as c:
        c.execute("DELETE FROM users WHERE user_id=?", (uid,))
        c.execute("DELETE FROM age_verifications WHERE user_id=?", (uid,))
        c.execute("DELETE FROM likes WHERE from_id=? OR to_id=?", (uid, uid))
        c.execute("DELETE FROM matches WHERE user1=? OR user2=?", (uid, uid))
        c.execute("DELETE FROM blocks WHERE blocker=? OR blocked=?", (uid, uid))
        c.execute("DELETE FROM reports WHERE reporter=? OR reported=?", (uid, uid))
        c.execute("DELETE FROM chat_sessions WHERE user1=? OR user2=?", (uid, uid))

    context.user_data.clear()
    await q.edit_message_text(
        "🗑 Akkauntingiz va unga tegishli ma’lumotlar o‘chirildi."
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "💎 LOVINKA WORLD — YORDAM\n\n"
        "/start — botni boshlash\n"
        "/register — profil yaratish\n"
        "/matches — Matchlaringiz\n"
        "/stopchat — suhbatni to‘xtatish\n"
        "/delete — akkauntni o‘chirish\n"
        "/help — yordam\n\n"
        "Xavfsizlik:\n"
        "• Suhbat faqat o‘zaro Match va rozilik bilan ochiladi.\n"
        "• Foydalanuvchini bloklash mumkin.\n"
        "• Shikoyatlar moderatorga yuboriladi.\n"
        "• Telefon raqamingiz avtomatik ulashilmaydi."
    )


async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not ADMIN_ID or update.effective_user.id != ADMIN_ID:
        await update.effective_message.reply_text("Bu buyruq faqat administrator uchun.")
        return

    with db() as c:
        users = c.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        active = c.execute("SELECT COUNT(*) FROM users WHERE active=1").fetchone()[0]
        matches_count = c.execute("SELECT COUNT(*) FROM matches").fetchone()[0]
        reports = c.execute("SELECT COUNT(*) FROM reports").fetchone()[0]
        pending = c.execute(
            "SELECT COUNT(*) FROM reports WHERE id NOT IN (SELECT id FROM reports WHERE reason LIKE '[KO‘RILDI]%')"
        ).fetchone()[0]

    await update.effective_message.reply_text(
        "💎 LOVINKA WORLD — ADMIN\n\n"
        f"👥 Jami profillar: {users}\n"
        f"🟢 Faol profillar: {active}\n"
        f"💞 Matchlar: {matches_count}\n"
        f"🚩 Shikoyatlar: {reports}\n"
        f"📬 Ko‘rilmagan shikoyatlar: {pending}"
    )


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message_text = update.effective_message.text or ""

    if message_text == "👤 Profilim":
        await profile(update, context)
    elif message_text == "🔎 Odamlarni topish":
        await discover(update, context)
    elif message_text == "💞 Matchlarim":
        await matches(update, context)
    elif message_text == "⚙️ Sozlamalar":
        await update.effective_message.reply_text(
            "⚙️ SOZLAMALAR\n\n"
            "/delete — akkauntni o‘chirish\n"
            "/stopchat — suhbatni to‘xtatish\n"
            "/help — yordam"
        )
    elif message_text == "ℹ️ Yordam":
        await help_cmd(update, context)
    elif context.user_data.get("chat_partner"):
        await relay_message(update, context)
    else:
        await update.effective_message.reply_text(
            "Kerakli bo‘limni menyudan tanlang."
        )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.error(
        "Botda xatolik yuz berdi: %s",
        type(context.error).__name__ if context.error else "UnknownError"
    )
    def main():
    if not BOT_TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN Railway Variables ichida topilmadi."
        )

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
            PHOTO: [MessageHandler(filters.PHOTO, photo_step)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    # Asosiy buyruqlar
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("matches", matches))
    app.add_handler(CommandHandler("stopchat", stopchat))
    app.add_handler(CommandHandler("delete", delete_account))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("admin", admin_stats))

    # Ro‘yxatdan o‘tish
    app.add_handler(registration)

    # Tugmalar
    app.add_handler(CallbackQueryHandler(age_gate, pattern=r"^age:(yes|no)$"))
    app.add_handler(CallbackQueryHandler(
        profile_action, pattern=r"^(like|pass|report|block):\d+$"
    ))
    app.add_handler(CallbackQueryHandler(choose_chat, pattern=r"^chat:\d+$"))
    app.add_handler(CallbackQueryHandler(
        delete_confirm, pattern=r"^delete:(yes|no)$"
    ))

    # Xabarlar
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND, text_router
    ))
    app.add_handler(MessageHandler(filters.PHOTO, relay_message))

    app.add_error_handler(error_handler)

    log.info("LOVINKA WORLD ishga tushmoqda...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
