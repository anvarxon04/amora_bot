
import os
import sqlite3
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ContextTypes
)

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
DB = "lovinka.db"

def init_db():
    with sqlite3.connect(DB) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                age_verified INTEGER DEFAULT 0,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    with sqlite3.connect(DB) as con:
        con.execute(
            "INSERT OR IGNORE INTO users (user_id) VALUES (?)",
            (user.id,)
        )

    keyboard = [
        [InlineKeyboardButton("18 yosh yoki kattaman", callback_data="adult")],
        [InlineKeyboardButton("18 yoshga to‘lmaganman", callback_data="underage")]
    ]

    await update.message.reply_text(
        "🌍 LOVINKA WORLD\n\n"
        "Dunyo bo‘ylab yangi insonlar bilan tanishing!\n\n"
        "Davom etish uchun yoshingizni tasdiqlang.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if query.data == "adult":
        with sqlite3.connect(DB) as con:
            con.execute(
                "UPDATE users SET age_verified=1 WHERE user_id=?",
                (user_id,)
            )

        keyboard = [
            [InlineKeyboardButton("👤 Profilim", callback_data="profile")],
            [InlineKeyboardButton("🔍 Odamlarni topish", callback_data="discover")],
            [InlineKeyboardButton("⚙️ Yordam", callback_data="help")]
        ]

        await query.edit_message_text(
            "✅ Yosh tasdiqlandi!\n\n"
            "LOVINKA WORLD ga xush kelibsiz.",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif query.data == "underage":
        await query.edit_message_text(
            "Kechirasiz. LOVINKA WORLD faqat 18 yoshdan kattalar uchun."
        )

    else:
        with sqlite3.connect(DB) as con:
            result = con.execute(
                "SELECT age_verified FROM users WHERE user_id=?",
                (user_id,)
            ).fetchone()

        if not result or not result[0]:
            await query.edit_message_text(
                "Avval yoshingizni tasdiqlang. /start"
            )
            return

        if query.data == "profile":
            await query.edit_message_text(
                "👤 Profil yaratish funksiyasi keyingi bosqichda qo‘shiladi."
            )
        elif query.data == "discover":
            await query.edit_message_text(
                "🔍 Tanishuv va qidiruv funksiyasi keyingi bosqichda qo‘shiladi."
            )
        elif query.data == "help":
            await query.edit_message_text(
                "LOVINKA WORLD — xalqaro tanishuv platformasi.\n"
                "Yordam uchun /start buyrug‘ini bosing."
            )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "LOVINKA WORLD yordam markazi.\n/start — botni boshlash"
    )

def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN sozlanmagan!")

    init_db()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CallbackQueryHandler(buttons))
    print("LOVINKA WORLD ishga tushdi!")
    app.run_polling()

if __name__ == "__main__":
    main()

