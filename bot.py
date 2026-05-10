import os
import json
import logging
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes, ConversationHandler
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN")

CHOOSING_TYPE, CHOOSING_CATEGORY, ENTERING_AMOUNT, ENTERING_NOTE = range(4)

user_data_store = {}

INCOME_CATEGORIES = ["Maosh", "Freelance", "Biznes", "Sovg'a", "Boshqa"]
EXPENSE_CATEGORIES = ["Oziq-ovqat", "Transport", "Kiyim", "Kommunal", "O'yin-kulgi", "Sog'liq", "Ta'lim", "Boshqa"]

def get_user_data(user_id):
    if user_id not in user_data_store:
        user_data_store[user_id] = {"transactions": []}
    return user_data_store[user_id]

def get_balance(user_id):
    data = get_user_data(user_id)
    income = sum(t["amount"] for t in data["transactions"] if t["type"] == "income")
    expense = sum(t["amount"] for t in data["transactions"] if t["type"] == "expense")
    return income, expense, income - expense

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("💰 Kirim qo'shish", callback_data="add_income"),
         InlineKeyboardButton("💸 Chiqim qo'shish", callback_data="add_expense")],
        [InlineKeyboardButton("📊 Balans", callback_data="balance"),
         InlineKeyboardButton("📈 Hisobot", callback_data="report")],
        [InlineKeyboardButton("🕐 Oxirgi 10 ta", callback_data="history")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    text = "💼 *Moliya Boti*\n\nXarajat va daromadlaringizni kuzating!"
    if update.message:
        await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")
    else:
        await update.callback_query.edit_message_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data

    if data == "add_income":
        context.user_data["trans_type"] = "income"
        keyboard = [[InlineKeyboardButton(cat, callback_data=f"cat_{cat}")] for cat in INCOME_CATEGORIES]
        keyboard.append([InlineKeyboardButton("⬅️ Orqaga", callback_data="back")])
        await query.edit_message_text("Kirim kategoriyasini tanlang:", reply_markup=InlineKeyboardMarkup(keyboard))
        return CHOOSING_CATEGORY

    elif data == "add_expense":
        context.user_data["trans_type"] = "expense"
        keyboard = [[InlineKeyboardButton(cat, callback_data=f"cat_{cat}")] for cat in EXPENSE_CATEGORIES]
        keyboard.append([InlineKeyboardButton("⬅️ Orqaga", callback_data="back")])
        await query.edit_message_text("Chiqim kategoriyasini tanlang:", reply_markup=InlineKeyboardMarkup(keyboard))
        return CHOOSING_CATEGORY

    elif data.startswith("cat_"):
        context.user_data["category"] = data[4:]
        await query.edit_message_text(f"Kategoriya: *{context.user_data['category']}*\n\nSummani kiriting (faqat raqam):", parse_mode="Markdown")
        return ENTERING_AMOUNT

    elif data == "balance":
        user_id = update.effective_user.id
        income, expense, balance = get_balance(user_id)
        text = (f"📊 *Balans*\n\n"
                f"✅ Kirim: {income:,.0f} so'm\n"
                f"❌ Chiqim: {expense:,.0f} so'm\n"
                f"💰 Balans: {balance:,.0f} so'm")
        keyboard = [[InlineKeyboardButton("⬅️ Orqaga", callback_data="back")]]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        return ConversationHandler.END

    elif data == "report":
        user_id = update.effective_user.id
        data_store = get_user_data(user_id)
        if not data_store["transactions"]:
            await query.edit_message_text("Hali tranzaksiyalar yo'q.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Orqaga", callback_data="back")]]))
            return ConversationHandler.END
        cat_totals = {}
        total_expense = 0
        for t in data_store["transactions"]:
            if t["type"] == "expense":
                cat_totals[t["category"]] = cat_totals.get(t["category"], 0) + t["amount"]
                total_expense += t["amount"]
        report = "📈 *Xarajatlar hisoboti*\n\n"
        for cat, amount in sorted(cat_totals.items(), key=lambda x: -x[1]):
            pct = (amount / total_expense * 100) if total_expense > 0 else 0
            bars = int(pct / 5)
            bar = "█" * bars + "░" * (20 - bars)
            report += f"*{cat}*: {amount:,.0f} so'm ({pct:.1f}%)\n{bar}\n\n"
        keyboard = [[InlineKeyboardButton("⬅️ Orqaga", callback_data="back")]]
        await query.edit_message_text(report, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        return ConversationHandler.END

    elif data == "history":
        user_id = update.effective_user.id
        data_store = get_user_data(user_id)
        transactions = data_store["transactions"][-10:][::-1]
        if not transactions:
            text = "Hali tranzaksiyalar yo'q."
        else:
            text = "🕐 *Oxirgi tranzaksiyalar*\n\n"
            for t in transactions:
                icon = "✅" if t["type"] == "income" else "❌"
                text += f"{icon} {t['category']}: {t['amount']:,.0f} so'm"
                if t.get("note"):
                    text += f" - _{t['note']}_"
                text += f"\n_{t['date']}_\n\n"
        keyboard = [[InlineKeyboardButton("⬅️ Orqaga", callback_data="back")]]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
        return ConversationHandler.END

    elif data == "back":
        await start(update, context)
        return ConversationHandler.END

    elif data == "skip_note":
        return await save_transaction(update, context, note="")

async def amount_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        amount = float(update.message.text.replace(",", "").replace(" ", ""))
        context.user_data["amount"] = amount
        keyboard = [[InlineKeyboardButton("⏭ Izohsiz saqlash", callback_data="skip_note")]]
        await update.message.reply_text("Izoh qo'shing (yoki tugmani bosing):", reply_markup=InlineKeyboardMarkup(keyboard))
        return ENTERING_NOTE
    except ValueError:
        await update.message.reply_text("❌ Iltimos, faqat raqam kiriting:")
        return ENTERING_AMOUNT

async def note_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await save_transaction(update, context, note=update.message.text)

async def save_transaction(update: Update, context: ContextTypes.DEFAULT_TYPE, note: str):
    user_id = update.effective_user.id
    data = get_user_data(user_id)
    transaction = {
        "type": context.user_data.get("trans_type"),
        "category": context.user_data.get("category"),
        "amount": context.user_data.get("amount"),
        "note": note,
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
    }
    data["transactions"].append(transaction)
    icon = "✅" if transaction["type"] == "income" else "❌"
    type_text = "Kirim" if transaction["type"] == "income" else "Chiqim"
    text = (f"{icon} *{type_text} saqlandi!*\n\n"
            f"Kategoriya: {transaction['category']}\n"
            f"Summa: {transaction['amount']:,.0f} so'm\n"
            f"Izoh: {note or '-'}")
    keyboard = [[InlineKeyboardButton("🏠 Bosh menyu", callback_data="back")]]
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    return ConversationHandler.END

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            CallbackQueryHandler(button_handler),
        ],
        states={
            CHOOSING_CATEGORY: [CallbackQueryHandler(button_handler)],
            ENTERING_AMOUNT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, amount_handler),
                CallbackQueryHandler(button_handler),
            ],
            ENTERING_NOTE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, note_handler),
                CallbackQueryHandler(button_handler),
            ],
        },
        fallbacks=[
            CommandHandler("start", start),
            CallbackQueryHandler(button_handler, pattern="^back$"),
        ],
        per_message=False,
    )
    app.add_handler(conv_handler)
    logger.info("Bot ishga tushdi...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
