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
        f"📰
