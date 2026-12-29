
import os
import logging
import requests

from flask import Flask, request, jsonify

from config import Config
from database import (
    init_db,
    save_user,
    save_message,
    get_history,
    clear_history,
    get_user
)
from providers import generate_ai_response

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("JAN_AI")

app = Flask(__name__)

TELEGRAM_API = (
    f"https://api.telegram.org/bot{Config.BOT_TOKEN}"
)

def telegram(method, payload):
    response = requests.post(
        f"{TELEGRAM_API}/{method}",
        json=payload,
        timeout=30
    )
    response.raise_for_status()
    data = response.json()

    if not data.get("ok"):
        raise RuntimeError(data.get("description", "Telegram API error"))

    return data.get("result")

def send_message(chat_id, text):
    text = str(text)

    # Telegram giới hạn khoảng 4096 ký tự mỗi tin nhắn.
    chunks = [
        text[i:i + 4000]
        for i in range(0, len(text), 4000)
    ] or [""]

    for chunk in chunks:
        telegram("sendMessage", {
            "chat_id": chat_id,
            "text": chunk
        })

def send_typing(chat_id):
    telegram("sendChatAction", {
        "chat_id": chat_id,
        "action": "typing"
    })

def main_menu():
    return {
        "keyboard": [
            [{"text": "🤖 Chat AI"}, {"text": "💻 Coding AI"}],
            [{"text": "🧠 Reasoning AI"}, {"text": "🌐 Web Search"}],
            [{"text": "👤 Tài khoản"}, {"text": "ℹ️ Trợ giúp"}]
        ],
        "resize_keyboard": True
    }

def start_command(message):
    user = message["from"]
    chat_id = message["chat"]["id"]

    save_user(user)

    send_message(
        chat_id,
        "JAN AI đã sẵn sàng.\n\n"
        "Tôi là trợ lý AI đa năng của bạn.\n\n"
        "Chức năng hiện tại:\n"
        "• Trò chuyện AI\n"
        "• Lập trình và phân tích code\n"
        "• Suy luận và giải quyết vấn đề\n"
        "• Lưu lịch sử hội thoại\n\n"
        "Gửi tin nhắn để bắt đầu.",
    )

    telegram("sendMessage", {
        "chat_id": chat_id,
        "text": "Chọn chức năng:",
        "reply_markup": main_menu()
    })

def handle_message(message):
    if "text" not in message:
        send_message(
            message["chat"]["id"],
            "Phiên bản hiện tại hỗ trợ tin nhắn văn bản."
        )
        return

    user = message["from"]
    chat_id = message["chat"]["id"]
    user_id = user["id"]
    text = message["text"].strip()

    save_user(user)

    if not text:
        return

    if text == "/start":
        start_command(message)
        return

    if text == "/help" or text == "ℹ️ Trợ giúp":
        send_message(
            chat_id,
            "HƯỚNG DẪN JAN AI\n\n"
            "/start - Khởi động\n"
            "/help - Trợ giúp\n"
            "/reset - Xóa lịch sử chat\n"
            "/me - Tài khoản\n\n"
            "Gửi nội dung bất kỳ để trò chuyện với AI."
        )
        return

    if text == "/reset":
        clear_history(user_id)
        send_message(chat_id, "Đã xóa lịch sử hội thoại.")
        return

    if text == "/me" or text == "👤 Tài khoản":
        account = get_user(user_id)
        points = account["points"] if account else 0

        send_message(
            chat_id,
            f"JAN AI ACCOUNT\n\n"
            f"ID: {user_id}\n"
            f"Tên: {user.get('first_name', '')}\n"
            f"Username: @{user.get('username', 'N/A')}\n"
            f"Điểm: {points}"
        )
        return

    if text == "/admin":
        if user_id not in Config.ADMIN_IDS:
            send_message(chat_id, "Bạn không có quyền quản trị.")
            return

        send_message(
            chat_id,
            "JAN AI ADMIN\n\n"
            "Bạn đang đăng nhập bằng tài khoản quản trị."
        )
        return

    if text in [
        "🤖 Chat AI",
        "💻 Coding AI",
        "🧠 Reasoning AI",
        "🌐 Web Search"
    ]:
        modes = {
            "🤖 Chat AI": "Chế độ trò chuyện tổng quát.",
            "💻 Coding AI": "Chế độ chuyên gia lập trình.",
            "🧠 Reasoning AI": "Chế độ suy luận chuyên sâu.",
            "🌐 Web Search": "Tìm kiếm Internet sẽ được tích hợp ở module tiếp theo."
        }

        send_message(chat_id, modes[text])
        return

    if text.startswith("/"):
        send_message(chat_id, "Lệnh không tồn tại. Gửi /help.")
        return

    try:
        send_typing(chat_id)

        history = get_history(user_id, Config.MAX_HISTORY)

        messages = [
            {"role": item["role"], "content": item["content"]}
            for item in history
        ]

        messages.append({
            "role": "user",
            "content": text
        })

        result = generate_ai_response(messages)

        if not result["success"]:
            send_message(chat_id, result["answer"])
            return

        answer = result["answer"]

        save_message(user_id, "user", text)
        save_message(user_id, "assistant", answer)

        send_message(chat_id, answer)

        logger.info(
            "User %s received response from %s",
            user_id,
            result["provider"]
        )

    except Exception:
        logger.exception("Message processing failed")
        send_message(
            chat_id,
            "JAN AI gặp lỗi khi xử lý yêu cầu. Hãy thử lại."
        )

@app.get("/")
def home():
    return jsonify({
        "name": "JAN AI",
        "status": "online",
        "version": "1.0.0"
    })

@app.get("/health")
def health():
    return jsonify({"status": "healthy"})

@app.post("/webhook")
def webhook():
    if Config.WEBHOOK_SECRET:
        supplied = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token", ""
        )

        if supplied != Config.WEBHOOK_SECRET:
            return jsonify({"error": "Unauthorized"}), 403

    update = request.get_json(silent=True) or {}

    try:
        message = update.get("message")

        if message:
            handle_message(message)

        return jsonify({"ok": True})

    except Exception:
        logger.exception("Webhook processing failed")
        return jsonify({"ok": False}), 500

def setup_webhook():
    if not Config.BOT_TOKEN:
        logger.error("BOT_TOKEN is missing")
        return

    if not Config.WEBHOOK_URL:
        logger.error("WEBHOOK_URL is missing")
        return

    payload = {
        "url": Config.WEBHOOK_URL + "/webhook",
        "allowed_updates": ["message"]
    }

    if Config.WEBHOOK_SECRET:
        payload["secret_token"] = Config.WEBHOOK_SECRET

    try:
        result = telegram("setWebhook", payload)
        logger.info("Webhook configured: %s", result)
    except Exception:
        logger.exception("Webhook setup failed")

init_db()
setup_webhook()

if __name__ == "__main__":
    port = int(os.getenv("PORT", "10000"))
    app.run(host="0.0.0.0", port=port)
