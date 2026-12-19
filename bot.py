import os
import re
import threading
from flask import Flask
import telebot
from telebot import types
from google import genai

BOT_TOKEN = os.environ.get("BOT_TOKEN", "").strip()
CHANNEL_ID = "@Abbasssjsj"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN environment variable is missing.")

bot = telebot.TeleBot(BOT_TOKEN)
user_states = {}

NEWS_AGENCIES = {
    "bbc": ("🇬🇧", "BBC News", "BBCNews"),
    "irib": ("🇮🇷", "IRIB News", "IRIBNews"),
    "aljazeera": ("🇶🇦", "Al Jazeera", "AlJazeera"),
    "reuters": ("🌐", "Reuters", "Reuters"),
    "tass": ("🇷🇺", "TASS", "TASS"),
    "xinhua": ("🇨🇳", "Xinhua", "Xinhua"),
}

app = Flask(__name__)

@app.route("/")
def home():
    return "Bot online"

def run_web():
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port)

def build_gemini_post(agency_key: str, raw_text: str) -> str:
    flag, agency_name, tag = NEWS_AGENCIES.get(agency_key, ("🌍", "World News", "WorldNews"))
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
                f"🔴 BREAKING | {flag} {agency_name}\n"
                "📰 <headline>\n\n"
                "<short diplomatic summary>\n\n"
                f"🌐 #{tag} #Diplomacy #TextRP"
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
        f"🔴 BREAKING | {flag} {agency_name}\n"
        f"📰 {headline}\n\n"
        f"{clean}\n\n"
        f"🌐 #{tag} #Diplomacy #TextRP"
    )

@bot.message_handler(commands=["start"])
def start(msg):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add(types.KeyboardButton("📢 ارسال بیانیه"))
    bot.send_message(msg.chat.id, "دکمه ارسال بیانیه را بزن:", reply_markup=kb)

@bot.message_handler(func=lambda m: m.text == "📢 ارسال بیانیه")
def agencies(msg):
    kb = types.InlineKeyboardMarkup(row_width=2)
    btns = [
        types.InlineKeyboardButton(f"{v[0]} {v[1]}", callback_data=f"ag_{k}")
        for k, v in NEWS_AGENCIES.items()
    ]
    kb.add(*btns)
    bot.send_message(msg.chat.id, "Select news agency:", reply_markup=kb)

@bot.callback_query_handler(func=lambda c: c.data.startswith("ag_"))
def picked(call):
    key = call.data.replace("ag_", "", 1)
    user_states[call.from_user.id] = key
    bot.answer_callback_query(call.id, "Selected")
    bot.send_message(call.message.chat.id, "حالا متن یا عکس+کپشن بیانیه را بفرست:")

@bot.message_handler(content_types=["text", "photo"])
def send_statement(msg):
    key = user_states.get(msg.from_user.id)
    if not key:
        return
    raw = msg.caption if msg.content_type == "photo" else msg.text
    if not raw or not raw.strip():
        bot.reply_to(msg, "متن یا کپشن را هم بنویس.")
        return

    post_text = build_gemini_post(key, raw)

    try:
        if msg.content_type == "photo":
            bot.send_photo(CHANNEL_ID, msg.photo[-1].file_id, caption=post_text)
        else:
            bot.send_message(CHANNEL_ID, text=post_text)
        user_states.pop(msg.from_user.id, None)
        bot.reply_to(msg, "✅ ارسال شد به کانال.")
    except Exception as e:
        bot.reply_to(msg, f"❌ خطا: {e}")

if __name__ == "__main__":
    threading.Thread(target=run_web, daemon=True).start()
    bot.infinity_polling(skip_pending=True)
