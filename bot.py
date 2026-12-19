import os
import re
import threading
from flask import Flask
import telebot
from telebot import types
from google import genai

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is missing.")

bot = telebot.TeleBot(BOT_TOKEN)
user_states = {}

NEWS_AGENCIES = {
    "bbc": ("UK", "BBC News", "BBCNews"),
    "irib": ("IR", "IRIB News", "IRIBNews"),
    "aljazeera": ("QA", "Al Jazeera", "AlJazeera"),
    "reuters": ("INTL", "Reuters", "Reuters"),
    "tass": ("RU", "TASS", "TASS"),
    "xinhua": ("CN", "Xinhua", "Xinhua"),
}

app = Flask(__name__)

@app.route("/")
def home():
    return "Bot online"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

def build_gemini_post(agency_key: str, raw_text: str) -> str:
    code, agency_name, tag = NEWS_AGENCIES.get(agency_key, ("WORLD", "World News", "WorldNews"))
    clean = re.sub(r"\s+", " ", raw_text.strip())

    if GEMINI_API_KEY:
        try:
            client = genai.Client(api_key=GEMINI_API_KEY)
            prompt = (
                f"You are a senior editor at {agency_name} in a geopolitical text RPG.\n"
                f"Player raw statement: {clean}\n\n"
                "Write a short, sharp, diplomatic breaking news post in Persian with:\n"
                f"1. A punchy breaking headline fitting the exact editorial tone of {agency_name}.\n"
                "2. A concise 2-3 sentence diplomatic summary/context (no fluff, no extra commentary).\n"
                "Return ONLY the final post text in this exact format:\n"
                f"BREAKING | [{code}] {agency_name}\n"
                "HEADLINE: <headline>\n\n"
                "<short diplomatic summary>\n\n"
                f"#{tag} #Diplomacy #TextRP"
            )
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
            )
            text = (response.text or "").strip()
            if text:
                return text
        except Exception as e:
            print("Gemini error:", e)

    headline = " ".join(clean.split()[:10]) or "Breaking Update"
    return (
        f"BREAKING | [{code}] {agency_name}\n"
        f"HEADLINE: {headline}\n\n"
        f"{clean}\n\n"
        f"#{tag} #Diplomacy #TextRP"
    )

@bot.message_handler(commands=["start"])
def start(msg):
    state = user_states.setdefault(msg.from_user.id, {"channel": None, "agency": None, "awaiting_channel": False})
    ch = state.get("channel") or "تنظیم نشده"
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add(types.KeyboardButton("ارسال بیانیه"), types.KeyboardButton("انتخاب کانال"))
    bot.send_message(
        msg.chat.id,
        f"کانال فعال: {ch}\nهر کانالی که ربات را ادمین کردی، با «انتخاب کانال» یا /setchannel @username ست کن.",
        reply_markup=kb,
    )

@bot.message_handler(commands=["setchannel"])
def set_channel_cmd(msg):
    parts = (msg.text or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.reply_to(msg, "مثال: /setchannel @MyChannel یا /setchannel -1001234567890")
        return
    target = parts[1].strip()
    state = user_states.setdefault(msg.from_user.id, {"channel": None, "agency": None, "awaiting_channel": False})
    state["channel"] = target
    state["awaiting_channel"] = False
    bot.reply_to(msg, f"کانال فعال شد: {target}")

@bot.message_handler(func=lambda m: m.text == "انتخاب کانال")
def ask_channel(msg):
    state = user_states.setdefault(msg.from_user.id, {"channel": None, "agency": None, "awaiting_channel": False})
    state["awaiting_channel"] = True
    bot.reply_to(msg, "آیدی کانال را بفرست (مثلاً @MyChannel یا -1001234567890):")

@bot.message_handler(func=lambda m: m.text == "ارسال بیانیه")
def agencies(msg):
    state = user_states.setdefault(msg.from_user.id, {"channel": None, "agency": None, "awaiting_channel": False})
    ch = state.get("channel")
    if not ch:
        bot.reply_to(msg, "اول با «انتخاب کانال» یا /setchannel @username کانالی که ربات ادمینش است را بده.")
        return
    kb = types.InlineKeyboardMarkup(row_width=2)
    btns = [
        types.InlineKeyboardButton(f"[{v[0]}] {v[1]}", callback_data=f"ag_{k}")
        for k, v in NEWS_AGENCIES.items()
    ]
    kb.add(*btns)
    bot.send_message(msg.chat.id, f"مقصد: {ch}\nخبرگزاری را انتخاب کن:", reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("ag_"))
def picked(call):
    state = user_states.setdefault(call.from_user.id, {"channel": None, "agency": None, "awaiting_channel": False})
    state["agency"] = call.data.replace("ag_", "", 1)
    state["awaiting_channel"] = False
    bot.answer_callback_query(call.id, "Selected")
    bot.send_message(call.message.chat.id, "حالا متن یا عکس+کپشن بیانیه را بفرست:")

@bot.message_handler(content_types=["text", "photo"])
def handle_content(msg):
    uid = msg.from_user.id
    state = user_states.setdefault(uid, {"channel": None, "agency": None, "awaiting_channel": False})

    if msg.content_type == "text" and state.get("awaiting_channel"):
        target = msg.text.strip()
        state["channel"] = target
        state["awaiting_channel"] = False
        bot.reply_to(msg, f"کانال فعال شد: {target}")
        return

    key = state.get("agency")
    target_channel = state.get("channel")
    if not key:
        return
    if not target_channel:
        bot.reply_to(msg, "اول کانال را با /setchannel @username مشخص کن.")
        return

    raw = msg.caption if msg.content_type == "photo" else msg.text
    if not raw or not raw.strip():
        bot.reply_to(msg, "متن یا کپشن را هم بنویس.")
        return

    post_text = build_gemini_post(key, raw)

    try:
        if msg.content_type == "photo":
            bot.send_photo(target_channel, msg.photo[-1].file_id, caption=post_text)
        else:
            bot.send_message(target_channel, text=post_text)
        state["agency"] = None
        bot.reply_to(msg, f"به {target_channel} ارسال شد.")
    except Exception as e:
        bot.reply_to(msg, f"خطا در ارسال به {target_channel}: {e}")

if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    bot.infinity_polling(skip_pending=True)
