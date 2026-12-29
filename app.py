import os
import time
import logging
import requests
from flask import Flask, request, jsonify
import telebot
from telebot import types

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("waliif_bot")


def _parse_admin_chat_id() -> int:
    raw = (os.getenv("ADMIN_CHAT_ID") or "").strip()
    if not raw:
        return 0
    try:
        return int(raw)
    except ValueError:
        return 0


TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
GEMINI_FALLBACK_MODEL = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-flash").strip()
ADMIN_CHAT_ID = _parse_admin_chat_id()
WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "").strip()

if not TOKEN:
    logger.warning("Missing TELEGRAM_TOKEN environment variable.")

bot = telebot.TeleBot(TOKEN, parse_mode=None)
app = Flask(__name__)

# In-memory user language & last category state
USER_STATE = {}

CATEGORIES = [
    ("digital", "Digital Marketing & Tech", "ዲጂታል ማርኬቲንግ እና ቴክ", "Digital Marketing & Tech"),
    ("realestate", "Real Estate / Houses", "ሪል እስቴት / ቤቶች", "Real Estate / Houses"),
    ("construction", "Construction Materials", "የግንባታ እቃዎች", "Construction Materials"),
    ("vehicles", "Vehicles / Cars", "ተሽከርካሪዎች / መኪኖች", "Vehicles / Cars"),
    ("clothing", "Clothing", "አልባሳት", "Clothing"),
    ("electronics", "Electronics", "ኤሌክትሮኒክስ", "Electronics"),
    ("coffee", "Coffee", "ቡና", "Coffee"),
    ("furniture", "Household Furniture", "የቤት እቃዎች", "Household Furniture"),
    ("minimarket", "Mini Market", "ሚኒ ማርኬት", "Mini Market"),
    ("grains", "Food Grains", "እህል / ጥራጥሬ", "Food Grains"),
    ("other", "+ Other", "+ ሌላ", "+ Other"),
    ("contact", "Contact Us", "ያግኙን", "Contact Us"),
]

LANG_LABELS = {
    "om": "Afaan Oromoo",
    "am": "Afaan Amharic",
    "en": "English",
}

CHANGE_LANG_LABELS = {
    "om": "🌐 Change Language",
    "am": "🌐 ቋንቋ ቀይር",
    "en": "🌐 Change Language",
}

ALL_CATEGORY_LABELS = set()
LABEL_TO_KEY = {}
for key, om_lbl, am_lbl, en_lbl in CATEGORIES:
    for lbl in (om_lbl, am_lbl, en_lbl):
        ALL_CATEGORY_LABELS.add(lbl)
        LABEL_TO_KEY[lbl] = key

ALL_CHANGE_LANG_LABELS = set(CHANGE_LANG_LABELS.values())


def get_lang(chat_id: int) -> str:
    return USER_STATE.get(chat_id, {}).get("lang", "om")


def set_lang(chat_id: int, lang: str) -> None:
    if chat_id not in USER_STATE:
        USER_STATE[chat_id] = {}
    USER_STATE[chat_id]["lang"] = lang


def set_category(chat_id: int, cat_key: str) -> None:
    if chat_id not in USER_STATE:
        USER_STATE[chat_id] = {}
    USER_STATE[chat_id]["category"] = cat_key


def build_main_keyboard(lang: str) -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    idx = 1 if lang == "om" else (2 if lang == "am" else 3)

    rows = []
    for i in range(0, len(CATEGORIES), 2):
        pair = CATEGORIES[i : i + 2]
        btns = [types.KeyboardButton(item[idx]) for item in pair]
        rows.append(btns)

    for r in rows:
        kb.row(*r)

    kb.row(types.KeyboardButton(CHANGE_LANG_LABELS.get(lang, "🌐 Change Language")))
    return kb


def build_language_keyboard() -> types.ReplyKeyboardMarkup:
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=1)
    kb.row(types.KeyboardButton("Afaan Oromoo"))
    kb.row(types.KeyboardButton("Afaan Amharic"))
    kb.row(types.KeyboardButton("English"))
    return kb


def clean_text(text: str) -> str:
    if not text:
        return ""
    return text.replace("**", "").replace("*", "").strip()


def footer_text(lang: str) -> str:
    if lang == "am":
        return (
            "ማሳሰቢያ፡ ይህ የፋይናንስ ምክር አይደለም፤ በጥንቃቄ ውሳኔ ይስጡ።\n\n"
            "ለተጨማሪ እገዛ በ @imhammed23 ሊያግኙን ይችላሉ።"
        )
    if lang == "en":
        return (
            "Note: This is not financial advice; decide carefully.\n\n"
            "For additional support, contact us on Telegram at @imhammed23."
        )
    return (
        "Hubachiisa: Kun gorsa faayinaansii miti, of eeggannoon murteessi.\n\n"
        "Deeggarsa dabalataatiif karaa Telegram @imhammed23 irratti nu qunnamaa!"
    )


def welcome_text(lang: str) -> str:
    if lang == "am":
        return (
            "ሰላም! እንደምን አሉ? ወደ ዋሊፍ ትሬዲንግ ቦት (Waliif Trading Bot) እንኳን በደህና መጡ። "
            "በምን ልረዳዎት እችላለሁ?\n\n"
            + footer_text(lang)
        )
    if lang == "en":
        return (
            "Welcome! I am the Waliif Trading Bot assistant. How can I help you today?\n\n"
            + footer_text(lang)
        )
    return (
        "Baga nagaan dhuftan! Ani gargaaraa maamiltootaa Waliif Trading Bot ti. "
        "Maal irratti si gargaaruu danda'a?\n\n"
        + footer_text(lang)
    )


def category_intro_text(lang: str, cat_label: str) -> str:
    if lang == "am":
        return (
            f"ሰላም! ከዋሊፍ ትሬዲንግ ቦት እንኳን በደህና መጡ።\n\n"
            f"ስለ {cat_label} መረጃ ለማግኘት ወደ እኛ መምጣትዎ ጥሩ ነው! በምን ልንረዳዎት እንችላለን?\n\n"
            + footer_text(lang)
        )
    if lang == "en":
        return (
            f"Hello! Welcome to Waliif Trading Bot.\n\n"
            f"Great to have you here for {cat_label} inquiries. How can we assist you?\n\n"
            + footer_text(lang)
        )
    return (
        f"Akkam jirtu! Waliif Trading Bot irraa nagaan dhuftan.\n\n"
        f"Odeeffannoo {cat_label} argachuuf gara keenya dhufuun keessaa gaarii dha! "
        f"Maal irratti si gargaaruu dandeenya?\n\n"
        + footer_text(lang)
    )


def forward_to_admin(user: types.User, text: str, event_type: str = "message") -> None:
    if not ADMIN_CHAT_ID or not TOKEN:
        logger.warning("Admin forwarding skipped: ADMIN_CHAT_ID=%s", ADMIN_CHAT_ID)
        return

    full_name = " ".join(x for x in [user.first_name, user.last_name] if x).strip() or "Unknown"
    username = f"@{user.username}" if user.username else "no_username"
    msg = (
        f"[Waliif Trading Bot | {event_type}]\n"
        f"User: {full_name} ({username})\n"
        f"User ID: {user.id}\n"
        f"Text: {text}"
    )
    try:
        bot.send_message(ADMIN_CHAT_ID, msg)
        logger.info("Forwarded to admin %s", ADMIN_CHAT_ID)
    except Exception as e:
        logger.error("Failed to forward to admin %s: %s", ADMIN_CHAT_ID, e)


def call_gemini_with_retry(prompt: str, lang: str) -> str:
    if not GEMINI_API_KEY:
        if lang == "am":
            return "የAI ቁልፍ አልተዋቀረም። እባክዎ @imhammed23 ያግኙ።"
        if lang == "en":
            return "AI key is not configured. Please contact @imhammed23."
        return "Furtuun AI hin qophoofne. Maaloo @imhammed23 qunnamaa."

    lang_name = LANG_LABELS.get(lang, "Afaan Oromoo")
    system_instruction = (
        f"You are Waliif Trading Bot assistant. Reply strictly in {lang_name}. "
        "Keep answers concise, practical, and well-structured for trade, sourcing, logistics, and market inquiries. "
        "Do NOT use asterisks (* or **) for formatting. Do not invent prices or guarantees."
    )

    models_to_try = [m for m in [GEMINI_MODEL, GEMINI_FALLBACK_MODEL] if m]
    payload = {
        "contents": [{"parts": [{"text": f"{system_instruction}\n\nUser inquiry: {prompt}"}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 700},
    }

    for model_name in models_to_try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        for attempt in range(3):
            try:
                resp = requests.post(
                    url,
                    params={"key": GEMINI_API_KEY},
                    json=payload,
                    timeout=25,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    candidates = data.get("candidates") or []
                    if candidates:
                        parts = (candidates[0].get("content") or {}).get("parts") or []
                        out = "".join(p.get("text", "") for p in parts).strip()
                        if out:
                            return clean_text(out)
                elif resp.status_code in (429, 500, 502, 503, 504):
                    time.sleep(1.5 * (attempt + 1))
                    continue
                else:
                    logger.error("Gemini HTTP %s on %s: %s", resp.status_code, model_name, resp.text[:300])
                    break
            except Exception as e:
                logger.error("Gemini request error on %s: %s", model_name, e)
                time.sleep(1.5 * (attempt + 1))

    if lang == "am":
        return (
            "አሁን የAI አገልግሎት ከፍተኛ ጫና ላይ ነው። እባክዎ ከጥቂት ደቂቃ በኋላ ይሞክሩ ወይም በ @imhammed23 ያግኙ።\n\n"
            + footer_text(lang)
        )
    if lang == "en":
        return (
            "The AI service is currently experiencing high demand. Please try again shortly or contact @imhammed23.\n\n"
            + footer_text(lang)
        )
    return (
        "Yeroo ammaa tajaajilli AI yaaddoo/dhiibbaa guddaa keessa jira. Maaloo yeroo muraasa booda irra deebi'aa ykn @imhammed23 qunnamaa.\n\n"
        + footer_text(lang)
    )


@bot.message_handler(commands=["start"])
def handle_start(message: types.Message):
    chat_id = message.chat.id
    lang = get_lang(chat_id)
    forward_to_admin(message.from_user, "/start", event_type="start")
    bot.send_message(chat_id, welcome_text(lang), reply_markup=build_main_keyboard(lang))


@bot.message_handler(commands=["id"])
def handle_id(message: types.Message):
    bot.send_message(message.chat.id, f"Chat ID: {message.chat.id}\nUser ID: {message.from_user.id}")


@bot.message_handler(func=lambda m: True, content_types=["text"])
def handle_text(message: types.Message):
    chat_id = message.chat.id
    text = (message.text or "").strip()
    lang = get_lang(chat_id)

    # Always forward user activity to admin
    forward_to_admin(message.from_user, text, event_type="message")

    # Language selection
    if text in ALL_CHANGE_LANG_LABELS:
        prompt = (
            "Akkam jirtu! Afaan kam fayyadamuun barbaaddu? (Afaan Oromoo, Amharic, ykn English?)\n\n"
            + footer_text(lang)
        )
        bot.send_message(chat_id, prompt, reply_markup=build_language_keyboard())
        return

    if text in ("Afaan Oromoo", "Afaan Amharic", "English"):
        new_lang = "om" if text == "Afaan Oromoo" else ("am" if text == "Afaan Amharic" else "en")
        set_lang(chat_id, new_lang)
        bot.send_message(chat_id, welcome_text(new_lang), reply_markup=build_main_keyboard(new_lang))
        return

    # Category buttons
    if text in ALL_CATEGORY_LABELS:
        cat_key = LABEL_TO_KEY[text]
        set_category(chat_id, cat_key)

        if cat_key == "contact":
            bot.send_message(chat_id, footer_text(lang), reply_markup=build_main_keyboard(lang))
            return

        intro = category_intro_text(lang, text)
        bot.send_message(chat_id, intro, reply_markup=build_main_keyboard(lang))
        return

    # Free-text inquiry -> Gemini
    cat_key = USER_STATE.get(chat_id, {}).get("category", "general")
    ai_reply = call_gemini_with_retry(f"Category: {cat_key}\nQuestion: {text}", lang)
    final_reply = f"{ai_reply}\n\n{footer_text(lang)}" if "Hubachiisa:" not in ai_reply and "ማሳሰቢያ፡" not in ai_reply and "Note:" not in ai_reply else ai_reply
    bot.send_message(chat_id, final_reply, reply_markup=build_main_keyboard(lang))


@app.get("/")
def health():
    return f"Waliif Trading Bot backend is running! (model: {GEMINI_MODEL}, admin_id: {ADMIN_CHAT_ID})", 200


@app.post("/webhook")
def webhook():
    if WEBHOOK_SECRET:
        header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if header_secret != WEBHOOK_SECRET:
            return jsonify({"ok": False, "error": "unauthorized"}), 403

    if not TOKEN:
        return jsonify({"ok": False, "error": "missing token"}), 500

    data = request.get_json(silent=True)
    if not data:
        return jsonify({"ok": False}), 400

    update = telebot.types.Update.de_json(data)
    bot.process_new_updates([update])
    return jsonify({"ok": True}), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)
