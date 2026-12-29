import os
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

TELEGRAM_API = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

SYSTEM_INSTRUCTION = """
Ati gargaaraa maamiltootaa Waliif Trading Bot ti.
- Gaaffilee fayyadamtootaa afaan ittiin gaafatamaniin (Afaan Oromoo, Amharic, ykn English) gabaabsee fi ifatti deebisi.
- Gorsa invastimantii (financial advice) mirkanaa'e hin kennin; "Kun gorsa faayinaansii miti, of eeggannoon murteessi" jedhii hubachiisi.
- Deeggarsa namaatiif @imhammed23 irratti akka qunnaman ibsi.
"""


def _gemini_url(model_name: str) -> str:
    clean_name = model_name.replace("models/", "")
    return (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{clean_name}:generateContent?key={GEMINI_API_KEY}"
    )


def get_bot_reply(text: str) -> str:
    clean_text = (text or "").strip()
    if not clean_text:
        return "Maaloo gaaffii kee bifa barreeffamaan barreessi."
    if not GEMINI_API_KEY:
        return "GEMINI_API_KEY hin qindaa'in."

    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_INSTRUCTION}]},
        "contents": [{"parts": [{"text": clean_text}]}],
        "generationConfig": {"temperature": 0.4},
    }
    try:
        resp = requests.post(_gemini_url(GEMINI_MODEL), json=payload, timeout=20)
        data = resp.json()
        if "error" in data:
            return f"Gemini API error: {data['error'].get('message', 'Unknown error')}"
        return data["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception as e:
        return f"Rakkoo teeknikaatu uumame: {e}"


@app.route("/telegram-webhook", methods=["POST"])
def telegram_webhook():
    data = request.get_json(silent=True) or {}
    message = data.get("message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    user_text = message.get("text")
    if chat_id and user_text and TELEGRAM_TOKEN:
        reply_text = get_bot_reply(user_text)
        requests.post(
            f"{TELEGRAM_API}/sendMessage",
            json={"chat_id": chat_id, "text": reply_text},
            timeout=15,
        )
    return "OK", 200


@app.route("/web-chat", methods=["POST"])
def web_chat():
    data = request.get_json(silent=True) or {}
    user_text = data.get("message", "")
    if not str(user_text).strip():
        return jsonify({"reply": "Maaloo ergaa kee barreessi."}), 400
    return jsonify({"reply": get_bot_reply(user_text)})


@app.route("/", methods=["GET"])
def home():
    return f"Waliif Trading Bot backend is running! (model: {GEMINI_MODEL})", 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
