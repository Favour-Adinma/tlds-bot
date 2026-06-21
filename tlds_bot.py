"""
TLDS LIVE — Telegram Bot (TLDS)
================================
This bot is your real-time dashboard during meetings.
It runs alongside the backend and does three things:
  1. Notifies you when someone registers or joins the web stream
  2. Forwards web chat messages to you in Telegram
  3. Lets you reply from Telegram → message appears on website
  4. Lets you start/stop the meeting from Telegram commands

HOW TO RUN:
  pip install python-telegram-bot aiohttp python-dotenv
  python tlds_bot.py

COMMANDS (send these to your bot in Telegram):
  /start       - Welcome message
  /startmeeting - Mark meeting as live on the website
  /stopmeeting  - Mark meeting as offline
  /online      - See who is currently on the website
  /registered  - See all registered users
  /stats       - Quick stats summary
  /broadcast <message> - Send a message to the website chat as Host
"""

import asyncio
import logging
import os
import aiohttp
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)

load_dotenv()

# ── Config ──────────────────────────────────
BOT_TOKEN    = os.getenv("TELEGRAM_BOT_TOKEN")
ADMIN_ID     = int(os.getenv("ADMIN_TELEGRAM_ID", "0"))
BACKEND_URL  = os.getenv("BACKEND_URL", "http://localhost:3001")
ADMIN_KEY    = os.getenv("JWT_SECRET", "")

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)


# ── Helpers ──────────────────────────────────
def admin_only(func):
    """Decorator: only the admin can use this command."""
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        if update.effective_user.id != ADMIN_ID:
            await update.message.reply_text("⛔ This bot is for the TLDS admin only.")
            return
        return await func(update, ctx)
    return wrapper


async def api(method: str, path: str, data: dict = None):
    """Make a request to the TLDS backend."""
    url = f"{BACKEND_URL}{path}"
    headers = {"x-admin-key": ADMIN_KEY, "Content-Type": "application/json"}
    async with aiohttp.ClientSession() as session:
        fn = getattr(session, method)
        async with fn(url, json=data, headers=headers) as r:
            return await r.json()


# ── Commands ──────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ This bot is for the TLDS admin only.")
        return
    text = (
        "🌳 <b>Welcome to TLDS LIVE Bot</b>\n\n"
        "I'm your real-time dashboard during live meetings. "
        "I'll notify you when people join from the website, "
        "and let you chat with them without leaving Telegram.\n\n"
        "<b>Commands:</b>\n"
        "/startmeeting — Go live on the website\n"
        "/stopmeeting — End the live session\n"
        "/online — Who's on the website right now\n"
        "/registered — All registered users\n"
        "/stats — Quick summary\n"
        "/broadcast &lt;message&gt; — Send a message to website chat\n\n"
        "💡 <i>When someone messages from the website, just reply "
        "to that notification and it goes straight to the site!</i>"
    )
    await update.message.reply_text(text, parse_mode="HTML")


@admin_only
async def cmd_startmeeting(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Yes, go live!", callback_data="confirm_start"),
        InlineKeyboardButton("❌ Cancel", callback_data="cancel"),
    ]])
    await update.message.reply_text(
        "🔴 Start the live meeting on the website?\n"
        "This will show <b>● LIVE</b> and activate the audio player for web visitors.",
        parse_mode="HTML", reply_markup=kb
    )


@admin_only
async def cmd_stopmeeting(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    kb = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Yes, end it", callback_data="confirm_stop"),
        InlineKeyboardButton("❌ Cancel", callback_data="cancel"),
    ]])
    await update.message.reply_text(
        "⏹ Stop the live meeting on the website?",
        reply_markup=kb
    )


@admin_only
async def cmd_online(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        data = await api("get", "/api/presence")
        online = data.get("online", [])
        if not online:
            await update.message.reply_text("👥 Nobody is on the website right now.")
            return
        lines = [f"👥 <b>{len(online)} online now:</b>\n"]
        for i, u in enumerate(online, 1):
            lines.append(f"{i}. {u['name']} — joined {u.get('onlineSince','?')}")
            if u.get('location'):
                lines[-1] += f" 📍 {u['location']}"
        await update.message.reply_text("\n".join(lines), parse_mode="HTML")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


@admin_only
async def cmd_registered(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        data = await api("get", "/api/users")
        users = data.get("users", [])
        if not users:
            await update.message.reply_text("📋 No registered users yet.")
            return
        lines = [f"📋 <b>{len(users)} registered users:</b>\n"]
        for i, u in enumerate(users, 1):
            loc = f" — {u['location']}" if u.get('location') else ""
            lines.append(f"{i}. <b>{u['name']}</b>{loc}\n   {u['email']}")
        await update.message.reply_text("\n".join(lines), parse_mode="HTML")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


@admin_only
async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    try:
        data = await api("get", "/api/stats")
        meeting = data.get("meeting", {})
        status = "🔴 LIVE" if meeting.get("isLive") else "⚫ Offline"
        text = (
            f"📊 <b>TLDS LIVE Stats</b>\n\n"
            f"Meeting: {status}\n"
            f"👤 Registered: <b>{data.get('registeredUsers', 0)}</b>\n"
            f"🟢 Online now: <b>{data.get('onlineNow', 0)}</b>\n"
            f"💬 Messages: <b>{data.get('totalMessages', 0)}</b>"
        )
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


@admin_only
async def cmd_broadcast(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    text = " ".join(ctx.args)
    if not text:
        await update.message.reply_text(
            "Usage: /broadcast &lt;your message&gt;\n"
            "Example: /broadcast Welcome everyone! We're starting now 🙏",
            parse_mode="HTML"
        )
        return
    try:
        await api("post", "/api/admin/broadcast", {"text": text})
        await update.message.reply_text(f"✅ Sent to website:\n\"{text}\"")
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


# ── Callback buttons ──────────────────────────
async def handle_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "confirm_start":
        try:
            stream_url = os.getenv("HLS_STREAM_URL", "")
            await api("post", "/api/admin/meeting", {
                "isLive": True,
                "streamUrl": stream_url,
                "title": "Weekly Community Meeting"
            })
            # Also post a welcome message to the website chat
            await api("post", "/api/admin/broadcast", {
                "text": "🙏 The meeting has started! Welcome everyone. God bless you."
            })
            await query.edit_message_text(
                "✅ <b>Meeting is now LIVE!</b>\n\n"
                "The website now shows ● LIVE and the audio player is active.\n"
                "People joining from the web will see this immediately.\n\n"
                "💡 Send /online anytime to see who's listening.\n"
                "💡 Reply to any chat notification to respond on the website.",
                parse_mode="HTML"
            )
        except Exception as e:
            await query.edit_message_text(f"❌ Error starting meeting: {e}")

    elif query.data == "confirm_stop":
        try:
            await api("post", "/api/admin/meeting", {"isLive": False})
            await api("post", "/api/admin/broadcast", {
                "text": "🙏 The meeting has ended. Thank you for joining us! God bless you."
            })
            # Send attendance summary
            data = await api("get", "/api/stats")
            await query.edit_message_text(
                f"⏹ <b>Meeting ended.</b>\n\n"
                f"📊 Session summary:\n"
                f"👤 Total registered: {data.get('registeredUsers',0)}\n"
                f"💬 Messages sent: {data.get('totalMessages',0)}\n\n"
                f"Recording is saved on Telegram. God bless! 🌳",
                parse_mode="HTML"
            )
        except Exception as e:
            await query.edit_message_text(f"❌ Error stopping meeting: {e}")

    elif query.data == "cancel":
        await query.edit_message_text("❌ Cancelled.")


# ── Handle replies from admin → forward to website ──
async def handle_reply(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """When admin replies to a chat notification, post it to the website."""
    if update.effective_user.id != ADMIN_ID:
        return
    if not update.message.reply_to_message:
        return
    # Only forward if it's a reply to a chat notification
    original = update.message.reply_to_message.text or ""
    if "joined the live stream" in original or "New registration" in original or "Reply to this message" in original:
        text = update.message.text
        try:
            await api("post", "/api/admin/broadcast", {"text": text})
            await update.message.reply_text("✅ Your reply was sent to the website chat.")
        except Exception as e:
            await update.message.reply_text(f"❌ Couldn't send: {e}")


# ── Main ──────────────────────────────────────
def main():
    if not BOT_TOKEN:
        print("❌ TELEGRAM_BOT_TOKEN not set in .env")
        return
    if not ADMIN_ID:
        print("❌ ADMIN_TELEGRAM_ID not set in .env")
        return

    print(f"🤖 TLDS Bot starting...")
    print(f"   Admin ID: {ADMIN_ID}")
    print(f"   Backend:  {BACKEND_URL}")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("startmeeting", cmd_startmeeting))
    app.add_handler(CommandHandler("stopmeeting", cmd_stopmeeting))
    app.add_handler(CommandHandler("online", cmd_online))
    app.add_handler(CommandHandler("registered", cmd_registered))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("broadcast", cmd_broadcast))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.REPLY & filters.TEXT, handle_reply))

    print("✅ Bot is running! Send /start to your bot on Telegram.\n")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
