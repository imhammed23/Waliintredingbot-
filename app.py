import os
import requests
from flask import Flask, request, jsonify
import telebot
from telebot import types

TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID", "0") or "0")

if not TOKEN:
    raise RuntimeError("Missing TELEGRAM_TOKEN environment variable.")

bot = telebot.TeleBot(TOKEN, parse_mode=None)
app = Flask(__name__)

# In-memory state (for multi-instance/restart persistence, move to DB/Redis later)
user_languages = {}
user_selected_category = {}
user_selected_service = {}

SERVICES = {
    "payment_bot": {
        "btn": {
            "om": "💳 Payment approval bot",
            "am": "💳 Payment approval bot",
            "en": "💳 Payment approval bot",
        },
        "prompt": {
            "om": "Tajaajila Payment approval bot filattan! 💳\nMaaloo karaa kaffaltii (bankii, Telebirr, kkf) fi fedhii keessan nuuf barreessaa.",
            "am": "የPayment approval bot አገልግሎት መርጠዋል! 💳\nእባክዎ የክፍያ መንገዶችን (ባንክ፣ ቴሌብር፣ ወዘተ.) እና ፍላጎትዎን ይጻፉ።",
            "en": "You selected Payment approval bot! 💳\nPlease share your payment methods (banks, Telebirr, etc.) and requirements.",
        },
    },
    "price_forecast": {
        "btn": {
            "om": "📈 Forecast future price Code",
            "am": "📈 Forecast future price Code",
            "en": "📈 Forecast future price Code",
        },
        "prompt": {
            "om": "Tajaajila Forecast future price Code filattan! 📈\nMaaloo gosa meeshaa/gabaa (data) fi yeroo tilmaamaa nuuf ibsaa.",
            "am": "የForecast future price Code አገልግሎት መርጠዋል! 📈\nእባክዎ የገበያ/ዳታ አይነት እና የትንበያ ጊዜ ይግለጹ።",
            "en": "You selected Forecast future price Code! 📈\nPlease share your dataset/market type and forecast horizon.",
        },
    },
    "website_app": {
        "btn": {
            "om": "🌐 Website application",
            "am": "🌐 Website application",
            "en": "🌐 Website application",
        },
        "prompt": {
            "om": "Tajaajila Website application filattan! 🌐\nMaaloo gosa weebsaayitii (suuqii, portfolio, dashboard, kkf) nuuf barreessaa.",
            "am": "የWebsite application አገልግሎት መርጠዋል! 🌐\nእባክዎ የሚፈልጉትን የድረ-ገጽ አይነት (E-commerce, Dashboard, ወዘተ.) ይጻፉ።",
            "en": "You selected Website application! 🌐\nPlease describe the website type (storefront, portal, dashboard, etc.).",
        },
    },
    "proposal_gen": {
        "btn": {
            "om": "💡 Business idea proposal generator website",
            "am": "💡 Business idea proposal generator website",
            "en": "💡 Business idea proposal generator website",
        },
        "prompt": {
            "om": "Tajaajila Business idea proposal generator website filattan! 💡\nMaaloo afaan, caasaa gabaasaa (PDF/export), fi fedhii keessan ibsaa.",
            "am": "የBusiness idea proposal generator website አገልግሎት መርጠዋል! 💡\nእባክዎ ቋንቋ፣ የሪፖርት አወጣጥ እና ፍላጎትዎን ይግለጹ።",
            "en": "You selected Business idea proposal generator website! 💡\nShare your target languages, export needs, and key features.",
        },
    },
    "video_gen": {
        "btn": {
            "om": "🎬 Video generator website application",
            "am": "🎬 Video generator website application",
            "en": "🎬 Video generator website application",
        },
        "prompt": {
            "om": "Tajaajila Video generator website application filattan! 🎬\nMaaloo gosa viidiyoo (ads, reels, avatar, kkf) fi baajata tilmaamaa nuuf ergaa.",
            "am": "የVideo generator website application አገልግሎት መርጠዋል! 🎬\nእባክዎ የቪዲዮ አይነት (ማስታወቂያ፣ Reels፣ ወዘተ.) እና የሚፈልጉትን ባህሪ ይላኩ።",
            "en": "You selected Video generator website application! 🎬\nShare your video format (ads, shorts, templates) and desired features.",
        },
    },
}

SERVICE_ORDER = [
    "payment_bot",
    "price_forecast",
    "website_app",
    "proposal_gen",
    "video_gen",
]

TEXTS = {
    "om": {
        "choose_lang": (
            "Maaloo afaan itti fayyadamuu barbaaddan filadhaa:\n"
            "Please select your preferred language:\n"
            "እባክዎ የሚፈልጉትን ቋንቋ ይምረጡ፡"
        ),
        "welcome": (
            "Baga nagaan gara Waliin digital marketing bot dhuftan! 🚀🛍️\n\n"
            "Gaafii: Daldala keessaniif Maal isin barbaachisa?\n"
            "✓ Payment approval bot\n"
            "✓ Forecast future price Code\n"
            "✓ Website application\n"
            "✓ Business idea proposal generator website\n"
            "✓ Video generator website application\n\n"
            "Akka fedhii keessaniitti gatii madaalawaan isiniif hojjanna.\n"
            "Gatii gaafachuuf tajaajila armaan gadii tuqaa ykn yaada keessan barreessaa! 💬\n\n"
            "📌 Nu Hordofaa & Nu Quunnamaa:\n"
            "1. Join Community: https://t.me/imhammed2\n"
            "2. Join Group: https://t.me/siifanupdat\n"
            "3. Email: imhammed23@gmail.com\n"
            "4. Phone: +251942422198"
        ),
        "change_lang_btn": "🌐 Afaan Jijjiiri (Language)",
        "quote_cta": "Gatii gaafachuuf lakkoofsa bilbilaa fi ibsa gabaabaa asirratti nuuf ergaa.",
        "fallback": (
            "✅ Galatoomaa! Ergaan keessan galmaa'eera.\n"
            "Yoo filannoo barbaaddan menu armaan gadii fayyadamaa, /start tuqaa, "
            "ykn afaan jijjiiruuf /lang fayyadamaa."
        ),
        "categories": {
            "digital_marketing": (
                "💻 Digital Marketing & Tech",
                "Baga nagaan gara Waliin digital marketing bot dhuftan! 💻\n\n"
                "Tajaajila gatii gaafachuu barbaaddan armaan gadii keessaa filadhaa:",
            ),
            "house": ("🏠 Mana Gurgurtaa", "Kutaa Mana Gurgurtaa filattan! 🏠\n\nMana jireenyaa moo mana daldalaa barbaaddu? Iddoo kamirraa?"),
            "construction": ("🏗️ Meeshaa Construction", "Kutaa Meeshaalee Ijaarsaa filattan! 🏗️\n\nSimaatoo, qorqoorroo, sibiila moo maal isiniif dhiyeessina?"),
            "car": ("🚗 Konkolaataa", "Kutaa Konkolaataa filattan! 🚗\n\nKonkolaataa fe'isaa moo kan geejjibaa barbaaddu? Gosa kam?"),
            "clothes": ("👕 Uffata", "Kutaa Uffataa filattan! 👕\n\nUffata aadaa moo uffata ammayyaa barbaaddu?"),
            "electronics": ("📱 Electronics", "Kutaa Electronics filattan! 📱\n\nBilbila, kompiwutara, moo TV barbaaddu?"),
            "coffee": ("☕ Buna", "Kutaa Bunaa filattan! ☕\n\nBuna dhiqamaa, buna jimaa, moo gosa buna akkamii barbaaddu?"),
            "furniture": ("🛋️ Meeshaa Mana Keessaa", "Kutaa Meeshaa Mana Keessaa filattan! 🛋️\n\nMeeshaa ibsaa, firaashii, moo meeshaa nyaata ittiin bilcheessan barbaaddu?"),
            "mini_market": ("🛒 Mia Suuqii", "Kutaa Mia Suuqii filattan! 🛒\n\nSaamunaa, zayitii, moo meeshaa biroo isiniif haa kenninu?"),
            "grains": ("🌾 Midhaan Nyaataa", "Kutaa Midhaan Nyaataa filattan! 🌾\n\nQamadii, xaafii, boqqoolloo moo maal barbaaddu?"),
            "other": ("➕ Other (Kaan)", "Filannoo biroo (Other) tuqtan! ➕\n\nMaaloo meeshaa ykn tajaajila barbaaddan barreeffamaan nuuf ergaa."),
            "contact": (
                "📞 Nu Quunnamaa",
                "1. Join Community: https://t.me/imhammed2\n"
                "2. Join Group: https://t.me/siifanupdat\n"
                "3. Email: imhammed23@gmail.com\n"
                "4. Phone: +251942422198",
            ),
        },
    },
    "am": {
        "choose_lang": (
            "እባክዎ የሚፈልጉትን ቋንቋ ይምረጡ፡\n"
            "Maaloo afaan itti fayyadamuu barbaaddan filadhaa:\n"
            "Please select your preferred language:"
        ),
        "welcome": (
            "እንኳን ደህና መጡ — Waliin digital marketing bot! 🚀🛍️\n\n"
            "ጥያቄ፡ ለንግድዎ ምን ያስፈልግዎታል?\n"
            "✓ Payment approval bot\n"
            "✓ Forecast future price Code\n"
            "✓ Website application\n"
            "✓ Business idea proposal generator website\n"
            "✓ Video generator website application\n\n"
            "በፍላጎትዎ መሰረት በተመጣጣኝ ዋጋ እንሰራለን።\n"
            "ዋጋ ለመጠየቅ ከታች ያለውን አገልግሎት ይምረጡ ወይም ሀሳብዎን ይጻፉ! 💬\n\n"
            "📌 ያግኙንና ይቀላቀሉን፡\n"
            "1. Join Community: https://t.me/imhammed2\n"
            "2. Join Group: https://t.me/siifanupdat\n"
            "3. Email: imhammed23@gmail.com\n"
            "4. Phone: +251942422198"
        ),
        "change_lang_btn": "🌐 ቋንቋ ቀይር (Language)",
        "quote_cta": "ዋጋ ለመጠየቅ ስልክ ቁጥርዎን እና አጭር ዝርዝር እዚህ ይላኩ።",
        "fallback": (
            "✅ እናመሰግናለን! መልዕክትዎ ተመዝግቧል።\n"
            "ከታች ያሉትን አማራጮች ይጠቀሙ፣ /start ይጫኑ፣ ወይም ቋንቋ ለመቀየር /lang ይጠቀሙ።"
        ),
        "categories": {
            "digital_marketing": (
                "💻 Digital Marketing & Tech",
                "እንኳን ደህና መጡ — Waliin digital marketing bot! 💻\n\n"
                "ዋጋ ለመጠየቅ የሚፈልጉትን አገልግሎት ከታች ይምረጡ፡",
            ),
            "house": ("🏠 ቤት ሽያጭ", "የቤት ሽያጭ ክፍል መርጠዋል! 🏠\n\nየመኖሪያ ቤት ወይስ የንግድ ቤት ይፈልጋሉ? ከየት አካባቢ?"),
            "construction": ("🏗️ የኮንስትራክሽን እቃዎች", "የኮንስትራክሽን እቃዎች ክፍል መርጠዋል! 🏗️\n\nሲሚንቶ፣ ቆርቆሮ፣ ብረት ወይስ ምን እናቅርብልዎ?"),
            "car": ("🚗 መኪና", "የመኪና ክፍል መርጠዋል! 🚗\n\nየጭነት መኪና ወይስ የትራንስፖርት/የግል መኪና ይፈልጋሉ? ምን አይነት?"),
            "clothes": ("👕 አልባሳት", "የአልባሳት ክፍል መርጠዋል! 👕\n\nባህላዊ ልብስ ወይስ ዘመናዊ ልብስ ይፈልጋሉ?"),
            "electronics": ("📱 ኤሌክትሮኒክስ", "የኤሌክትሮኒክስ ክፍል መርጠዋል! 📱\n\nስልክ፣ ኮምፒውተር፣ ወይስ ቲቪ ይፈልጋሉ?"),
            "coffee": ("☕ ቡና", "የቡና ክፍል መርጠዋል! ☕\n\nታጥቦ የታጠበ (Washed)፣ ጅማ/ሰንፔር፣ ወይስ ምን አይነት ቡና ይፈልጋሉ?"),
            "furniture": ("🛋️ የቤት እቃዎች", "የቤት እቃዎች ክፍል መርጠዋል! 🛋️\n\nመብራት፣ ፍራሽ፣ ወይስ የማብሰያ እቃዎች ይፈልጋሉ?"),
            "mini_market": ("🛒 ሚኒ ማርኬት", "የሚኒ ማርኬት ክፍል መርጠዋል! 🛒\n\nሳሙና፣ ዘይት፣ ወይስ ሌሎች እቃዎች እንስጥዎት?"),
            "grains": ("🌾 የእህል ምርቶች", "የእህል ምርቶች ክፍል መርጠዋል! 🌾\n\nስንዴ፣ ጤፍ፣ በቆሎ ወይስ ምን ይፈልጋሉ?"),
            "other": ("➕ ሌላ (Other)", "ሌላ አማራጭ መርጠዋል! ➕\n\nእባክዎ የሚፈልጉትን እቃ ወይም አገልግሎት በጽሁፍ ይላኩልን።"),
            "contact": (
                "📞 ያግኙን",
                "1. Join Community: https://t.me/imhammed2\n"
                "2. Join Group: https://t.me/siifanupdat\n"
                "3. Email: imhammed23@gmail.com\n"
                "4. Phone: +251942422198",
            ),
        },
    },
    "en": {
        "choose_lang": (
            "Please select your preferred language:\n"
            "Maaloo afaan itti fayyadamuu barbaaddan filadhaa:\n"
            "እባክዎ የሚፈልጉትን ቋንቋ ይምረጡ፡"
        ),
        "welcome": (
            "Welcome to Waliin digital marketing bot! 🚀🛍️\n\n"
            "What does your business need?\n"
            "✓ Payment approval bot\n"
            "✓ Forecast future price Code\n"
            "✓ Website application\n"
            "✓ Business idea proposal generator website\n"
            "✓ Video generator website application\n\n"
            "We build custom solutions at fair, affordable prices.\n"
            "Tap a service below to request a quote or send your ideas! 💬\n\n"
            "📌 Community & Contact:\n"
            "1. Join Community: https://t.me/imhammed2\n"
            "2. Join Group: https://t.me/siifanupdat\n"
            "3. Email: imhammed23@gmail.com\n"
            "4. Phone: +251942422198"
        ),
        "change_lang_btn": "🌐 Change Language",
        "quote_cta": "Reply with your phone number and a brief note to get a quote.",
        "fallback": (
            "✅ Thank you! Your message has been recorded.\n"
            "Use the menu below, tap /start, or use /lang to switch language."
        ),
        "categories": {
            "digital_marketing": (
                "💻 Digital Marketing & Tech",
                "Welcome to Waliin digital marketing bot! 💻\n\n"
                "Select a service below to request a quote:",
            ),
            "house": ("🏠 Real Estate / Houses", "You selected Real Estate! 🏠\n\nAre you looking for a residential home or a commercial property? Which area?"),
            "construction": ("🏗️ Construction Materials", "You selected Construction Materials! 🏗️\n\nCement, corrugated iron sheets, rebar, or what would you like us to supply?"),
            "car": ("🚗 Vehicles / Cars", "You selected Vehicles! 🚗\n\nAre you looking for a cargo/commercial vehicle or passenger car? Which type?"),
            "clothes": ("👕 Clothing", "You selected Clothing! 👕\n\nAre you looking for traditional wear or modern fashion?"),
            "electronics": ("📱 Electronics", "You selected Electronics! 📱\n\nAre you looking for a phone, laptop/computer, or TV?"),
            "coffee": ("☕ Coffee", "You selected Coffee! ☕\n\nWashed, sundried/unwashed, or which specific coffee grade/origin do you need?"),
            "furniture": ("🛋️ Household Furniture", "You selected Household Furniture! 🛋️\n\nLighting, mattresses, or kitchen/cooking items?"),
            "mini_market": ("🛒 Mini Market", "You selected Mini Market! 🛒\n\nSoap, cooking oil, or other everyday items?"),
            "grains": ("🌾 Food Grains", "You selected Food Grains! 🌾\n\nWheat, teff, maize/corn, or other grains?"),
            "other": ("➕ Other", "You selected Other! ➕\n\nPlease send us a message describing what you are looking for."),
            "contact": (
                "📞 Contact Us",
                "1. Join Community: https://t.me/imhammed2\n"
                "2. Join Group: https://t.me/siifanupdat\n"
                "3. Email: imhammed23@gmail.com\n"
                "4. Phone: +251942422198",
            ),
        },
    },
}

LANG_BUTTONS = {
    "🇪🇹 Afaan Oromoo": "om",
    "🇪🇹 አማርኛ (Amharic)": "am",
    "🇬🇧 English": "en",
}

CATEGORY_ORDER = [
    "digital_marketing",
    "house",
    "construction",
    "car",
    "clothes",
    "electronics",
    "coffee",
    "furniture",
    "mini_market",
    "grains",
    "other",
    "contact",
]


def build_language_markup():
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    buttons = [types.KeyboardButton(label) for label in LANG_BUTTONS.keys()]
    markup.add(*buttons)
    return markup


def build_main_menu(lang: str):
    lang_data = TEXTS.get(lang, TEXTS["om"])
    cats = lang_data["categories"]
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    buttons = [types.KeyboardButton(cats[key][0]) for key in CATEGORY_ORDER]
    markup.add(*buttons)
    markup.add(types.KeyboardButton(lang_data["change_lang_btn"]))
    return markup


def build_services_inline_markup(lang: str):
    markup = types.InlineKeyboardMarkup(row_width=1)
    for key in SERVICE_ORDER:
        label = SERVICES[key]["btn"].get(lang, SERVICES[key]["btn"]["en"])
        markup.add(types.InlineKeyboardButton(text=label, callback_data=f"service:{key}"))
    return markup


def find_category_key(lang: str, text: str):
    cats = TEXTS[lang]["categories"]
    for key, (btn_label, _) in cats.items():
        if text == btn_label:
            return key
    for _, l_data in TEXTS.items():
        for key, (btn_label, _) in l_data["categories"].items():
            if text == btn_label:
                return key
    return None


def ask_gemini(prompt_text: str, lang: str) -> str:
    if not GEMINI_API_KEY:
        return ""
    lang_instruction = {
        "om": "Deebii kee Afaan Oromootiin gabaabaa fi ifa ta'een kenni.",
        "am": "መልስዎን በአማርኛ አጭር እና ግልጽ አድርገው ይስጡ።",
        "en": "Reply concisely and clearly in English.",
    }.get(lang, "Reply concisely and clearly.")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    payload = {
        "contents": [
            {
                "parts": [
                    {
                        "text": (
                            f"{lang_instruction}\n"
                            "You are Waliif Trading Bot assistant. For trading questions, note it is not financial advice.\n\n"
                            f"User message: {prompt_text}"
                        )
                    }
                ]
            }
        ]
    }
    try:
        resp = requests.post(url, json=payload, timeout=25)
        resp.raise_for_status()
        data = resp.json()
        candidates = data.get("candidates") or []
        parts = ((candidates[0].get("content") or {}).get("parts")) or []
        return (parts[0].get("text") or "").strip()
    except Exception as err:
        app.logger.warning(f"Gemini request failed: {err}")
        return ""


def forward_to_admin(message, lang: str, text: str):
    if not ADMIN_CHAT_ID:
        return
    username = f"@{message.from_user.username}" if message.from_user.username else "No username"
    full_name = message.from_user.first_name or "User"
    active_cat = user_selected_category.get(message.from_user.id, "General / Unspecified")
    active_service = user_selected_service.get(message.from_user.id, "None")
    admin_note = (
        "📩 New Client Message\n"
        f"Name: {full_name} ({username})\n"
        f"ID: {message.from_user.id}\n"
        f"Lang: {lang}\n"
        f"Category: {active_cat}\n"
        f"Service: {active_service}\n"
        f"Message: {text}"
    )
    try:
        bot.send_message(ADMIN_CHAT_ID, admin_note)
    except Exception as err:
        app.logger.warning(f"Failed to forward to admin: {err}")


@bot.message_handler(commands=["start", "lang"])
def send_welcome_or_lang(message):
    prompt = TEXTS["om"]["choose_lang"]
    bot.reply_to(message, prompt, reply_markup=build_language_markup())


@bot.callback_query_handler(func=lambda call: call.data and call.data.startswith("service:"))
def handle_service_quote_request(call):
    user_id = call.from_user.id
    service_key = call.data.split(":", 1)[1]
    if service_key not in SERVICES:
        bot.answer_callback_query(call.id, "Service not found.")
        return

    lang = user_languages.get(user_id, "om")
    user_selected_category[user_id] = "digital_marketing"
    user_selected_service[user_id] = service_key

    service_data = SERVICES[service_key]
    prompt = service_data["prompt"].get(lang, service_data["prompt"]["en"])
    cta = TEXTS[lang]["quote_cta"]

    bot.answer_callback_query(call.id)
    bot.send_message(
        call.message.chat.id,
        f"{prompt}\n\n{cta}",
        reply_markup=build_main_menu(lang),
    )


@bot.message_handler(func=lambda message: True)
def handle_messages(message):
    user_id = message.from_user.id
    text = (message.text or "").strip()

    if text in LANG_BUTTONS:
        selected_lang = LANG_BUTTONS[text]
        user_languages[user_id] = selected_lang
        bot.reply_to(
            message,
            TEXTS[selected_lang]["welcome"],
            disable_web_page_preview=True,
            reply_markup=build_services_inline_markup(selected_lang),
        )
        bot.send_message(
            message.chat.id,
            TEXTS[selected_lang]["categories"]["digital_marketing"][0],
            reply_markup=build_main_menu(selected_lang),
        )
        return

    lang = user_languages.get(user_id, "om")
    lang_data = TEXTS[lang]

    if text == lang_data["change_lang_btn"] or text in {
        TEXTS["om"]["change_lang_btn"],
        TEXTS["am"]["change_lang_btn"],
        TEXTS["en"]["change_lang_btn"],
    }:
        bot.reply_to(message, lang_data["choose_lang"], reply_markup=build_language_markup())
        return

    cat_key = find_category_key(lang, text)
    if cat_key:
        user_selected_category[user_id] = cat_key
        _, reply_text = lang_data["categories"][cat_key]
        reply_markup = (
            build_services_inline_markup(lang)
            if cat_key == "digital_marketing"
            else build_main_menu(lang)
        )
        bot.reply_to(
            message,
            reply_text,
            disable_web_page_preview=True,
            reply_markup=reply_markup,
        )
        return

    forward_to_admin(message, lang, text)

    ai_reply = ask_gemini(text, lang) if text else ""
    reply_text = ai_reply or lang_data["fallback"]
    bot.reply_to(message, reply_text, reply_markup=build_main_menu(lang))


@app.route("/", methods=["GET"])
def health_check():
    return f"Waliif Trading Bot backend is running! (model: {GEMINI_MODEL})", 200


@app.route("/telegram-webhook", methods=["POST"])
def telegram_webhook():
    payload = request.get_json(silent=True)
    if not payload:
        return jsonify({"ok": False, "error": "Invalid JSON"}), 400
    update = telebot.types.Update.de_json(payload)
    bot.process_new_updates([update])
    return jsonify({"ok": True}), 200


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port)
