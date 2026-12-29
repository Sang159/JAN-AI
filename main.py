
import os
import re
import html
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


# =========================
# CẤU HÌNH
# =========================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger("JAN_AI")

app = Flask(__name__)

TELEGRAM_API = (
    f"https://api.telegram.org/bot{Config.BOT_TOKEN}"
)

# Chế độ hiện tại của từng người dùng.
# Lưu ý: dữ liệu này sẽ trở về Chat AI sau khi server khởi động lại.
USER_MODES = {}

# Chống xử lý lại webhook trùng trong thời gian server đang chạy.
PROCESSED_UPDATES = set()
MAX_PROCESSED_UPDATES = 2000

HTTP = requests.Session()


# =========================
# TELEGRAM API
# =========================

def telegram(method, payload=None):
    response = HTTP.post(
        f"{TELEGRAM_API}/{method}",
        json=payload or {},
        timeout=40
    )

    response.raise_for_status()
    data = response.json()

    if not data.get("ok"):
        raise RuntimeError(
            data.get("description", "Telegram API error")
        )

    return data.get("result")


def send_message(chat_id, message, reply_markup=None):
    message = str(message or "")

    chunks = [
        message[i:i + 4000]
        for i in range(0, len(message), 4000)
    ] or [""]

    for chunk in chunks:
        payload = {
            "chat_id": chat_id,
            "text": chunk
        }

        if reply_markup:
            payload["reply_markup"] = reply_markup

        telegram("sendMessage", payload)


def send_typing(chat_id):
    telegram("sendChatAction", {
        "chat_id": chat_id,
        "action": "typing"
    })


def answer_callback(callback_id, text=""):
    telegram("answerCallbackQuery", {
        "callback_query_id": callback_id,
        "text": text
    })


# =========================
# MENU
# =========================

def main_menu():
    return {
        "keyboard": [
            [
                {"text": "🤖 Chat AI"},
                {"text": "💻 Coding AI"}
            ],
            [
                {"text": "🧠 Reasoning AI"},
                {"text": "🌐 Web Search"}
            ],
            [
                {"text": "👤 Tài khoản"},
                {"text": "ℹ️ Trợ giúp"}
            ],
            [
                {"text": "🔄 Đổi chế độ"},
                {"text": "🗑 Xóa lịch sử"}
            ]
        ],
        "resize_keyboard": True,
        "is_persistent": True
    }


def mode_menu():
    return {
        "inline_keyboard": [
            [
                {
                    "text": "🤖 Chat AI",
                    "callback_data": "mode_chat"
                },
                {
                    "text": "💻 Coding AI",
                    "callback_data": "mode_coding"
                }
            ],
            [
                {
                    "text": "🧠 Reasoning AI",
                    "callback_data": "mode_reasoning"
                },
                {
                    "text": "🌐 Web Search",
                    "callback_data": "mode_search"
                }
            ]
        ]
    }


MODES = {
    "chat": {
        "name": "Chat AI",
        "instruction": (
            "Bạn là JAN AI, trợ lý AI thông minh, "
            "thân thiện. Hãy trả lời chính xác, dễ hiểu "
            "và bằng ngôn ngữ người dùng đang sử dụng."
        )
    },
    "coding": {
        "name": "Coding AI",
        "instruction": (
            "Bạn là chuyên gia lập trình cấp cao. "
            "Hãy phân tích yêu cầu, viết code hoàn chỉnh, "
            "có xử lý lỗi và hướng dẫn chạy rõ ràng. "
            "Không đưa code giả hoặc hàm chưa triển khai. "
            "Nếu sửa code, hãy ưu tiên cung cấp bản hoàn chỉnh."
        )
    },
    "reasoning": {
        "name": "Reasoning AI",
        "instruction": (
            "Bạn là trợ lý phân tích và suy luận. "
            "Hãy chia vấn đề thành các phần, kiểm tra giả định, "
            "đánh giá các phương án và đưa ra kết luận rõ ràng. "
            "Không khẳng định điều chưa chắc chắn."
        )
    }
}


def get_mode(user_id):
    return USER_MODES.get(user_id, "chat")


def set_mode(user_id, mode):
    if mode in ("chat", "coding", "reasoning", "search"):
        USER_MODES[user_id] = mode


# =========================
# TÀI KHOẢN
# =========================

def account_message(user):
    user_id = user["id"]
    account = get_user(user_id)

    points = account["points"] if account else 0
    username = user.get("username") or "Chưa đặt"

    mode = get_mode(user_id)

    mode_name = (
        "Web Search"
        if mode == "search"
        else MODES[mode]["name"]
    )

    return (
        "👤 JAN AI ACCOUNT\n\n"
        f"🆔 ID: {user_id}\n"
        f"👤 Tên: {user.get('first_name', '')}\n"
        f"📛 Username: @{username}\n"
        f"⭐ Điểm: {points}\n"
        f"🤖 Chế độ: {mode_name}\n"
    )


# =========================
# TÌM KIẾM INTERNET
# =========================

def web_search(query):
    """
    Tìm kiếm bằng trang HTML DuckDuckGo.
    Kết quả phụ thuộc vào khả năng truy cập dịch vụ.
    """

    url = "https://html.duckduckgo.com/html/"

    response = HTTP.post(
        url,
        data={"q": query},
        headers={
            "User-Agent": (
                "Mozilla/5.0 "
                "(Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/120 Safari/537.36"
            )
        },
        timeout=20
    )

    response.raise_for_status()

    page = response.text

    # Lấy tiêu đề và đường dẫn kết quả.
    pattern = re.compile(
        r'<a[^>]*class="result__a"[^>]*href="([^"]+)"'
        r'[^>]*>(.*?)</a>',
        re.IGNORECASE | re.DOTALL
    )

    matches = pattern.findall(page)

    results = []

    for link, title in matches[:6]:
        title = re.sub(r"<.*?>", "", title)
        title = html.unescape(title).strip()

        link = html.unescape(link).strip()

        if title and link:
            results.append({
                "title": title,
                "url": link
            })

    return results


def search_message(query):
    try:
        results = web_search(query)

        if not results:
            return (
                "Không tìm thấy kết quả phù hợp.\n"
                "Bạn hãy thử từ khóa khác."
            )

        output = [
            "🌐 JAN AI WEB SEARCH",
            f"🔎 Từ khóa: {query}",
            ""
        ]

        for index, item in enumerate(results, 1):
            output.append(
                f"{index}. {item['title']}\n"
                f"{item['url']}\n"
            )

        return "\n".join(output)

    except Exception:
        logger.exception("Web search failed")

        return (
            "JAN AI chưa thể truy cập dịch vụ tìm kiếm "
            "lúc này. Bạn hãy thử lại sau."
        )


# =========================
# LỆNH START / HELP
# =========================

def start_command(message):
    user = message["from"]
    chat_id = message["chat"]["id"]

    save_user(user)

    set_mode(user["id"], "chat")

    send_message(
        chat_id,
        "🚀 CHÀO MỪNG ĐẾN VỚI JAN AI!\n\n"
        "Tôi là trợ lý AI đa năng của bạn.\n\n"
        "✨ TÍNH NĂNG:\n"
        "• 🤖 Trò chuyện AI\n"
        "• 💻 Hỗ trợ lập trình\n"
        "• 🧠 Phân tích và suy luận\n"
        "• 🌐 Tìm kiếm Internet\n"
        "• 💬 Lưu lịch sử hội thoại\n"
        "• 👤 Hệ thống tài khoản\n\n"
        "Chọn một chức năng bên dưới để bắt đầu.",
        reply_markup=main_menu()
    )


def help_message():
    return (
        "ℹ️ HƯỚNG DẪN JAN AI\n\n"
        "/start - Khởi động bot\n"
        "/help - Hướng dẫn sử dụng\n"
        "/reset - Xóa lịch sử hội thoại\n"
        "/me - Xem tài khoản\n"
        "/mode - Chọn chế độ AI\n"
        "/admin - Khu vực quản trị\n\n"
        "Bạn cũng có thể sử dụng các nút "
        "trong menu để chọn chức năng."
    )


# =========================
# XỬ LÝ CHẾ ĐỘ AI
# =========================

def ask_ai(user_id, text):
    mode = get_mode(user_id)

    instruction = MODES.get(
        mode,
        MODES["chat"]
    )["instruction"]

    history = get_history(
        user_id,
        Config.MAX_HISTORY
    )

    messages = [
        {
            "role": item["role"],
            "content": item["content"]
        }
        for item in history
    ]

    # Đưa hướng dẫn chế độ vào nội dung yêu cầu
    # để tương thích với provider hiện tại.
    prompt = (
        "[HƯỚNG DẪN CHẾ ĐỘ AI]\n"
        f"{instruction}\n\n"
        "[YÊU CẦU NGƯỜI DÙNG]\n"
        f"{text}"
    )

    messages.append({
        "role": "user",
        "content": prompt
    })

    result = generate_ai_response(messages)

    if not isinstance(result, dict):
        raise RuntimeError("AI provider trả về dữ liệu không hợp lệ.")

    if not result.get("success"):
        return result.get(
            "answer",
            "AI hiện không thể xử lý yêu cầu."
        )

    answer = result.get("answer", "")

    if not answer:
        return "AI chưa tạo được câu trả lời. Hãy thử lại."

    save_message(user_id, "user", text)
    save_message(user_id, "assistant", answer)

    logger.info(
        "User %s received response from %s in %s mode",
        user_id,
        result.get("provider", "unknown"),
        mode
    )

    return answer


# =========================
# XỬ LÝ NÚT MENU
# =========================

def handle_menu_button(message, text):
    chat_id = message["chat"]["id"]
    user_id = message["from"]["id"]

    if text == "🤖 Chat AI":
        set_mode(user_id, "chat")
        send_message(
            chat_id,
            "🤖 Đã bật Chat AI.\n"
            "Bạn có thể hỏi tôi bất cứ điều gì."
        )
        return True

    if text == "💻 Coding AI":
        set_mode(user_id, "coding")
        send_message(
            chat_id,
            "💻 Đã bật Coding AI.\n"
            "Gửi code hoặc mô tả dự án bạn muốn xây dựng."
        )
        return True

    if text == "🧠 Reasoning AI":
        set_mode(user_id, "reasoning")
        send_message(
            chat_id,
            "🧠 Đã bật Reasoning AI.\n"
            "Gửi vấn đề bạn muốn phân tích."
        )
        return True

    if text == "🌐 Web Search":
        set_mode(user_id, "search")
        send_message(
            chat_id,
            "🌐 Đã bật Web Search.\n"
            "Gửi từ khóa bạn muốn tìm kiếm."
        )
        return True

    if text == "🔄 Đổi chế độ":
        send_message(
            chat_id,
            "Chọn chế độ bạn muốn sử dụng:",
            reply_markup=mode_menu()
        )
        return True

    if text == "👤 Tài khoản":
        send_message(
            chat_id,
            account_message(message["from"])
        )
        return True

    if text == "ℹ️ Trợ giúp":
        send_message(chat_id, help_message())
        return True

    if text == "🗑 Xóa lịch sử":
        clear_history(user_id)
        send_message(
            chat_id,
            "🗑 Đã xóa lịch sử hội thoại của bạn."
        )
        return True

    return False


# =========================
# ADMIN
# =========================

def admin_panel(user_id):
    if user_id not in Config.ADMIN_IDS:
        return (
            "⛔ Bạn không có quyền truy cập "
            "khu vực quản trị."
        )

    return (
        "🛡 JAN AI ADMIN PANEL\n\n"
        "Trạng thái: Online\n"
        "Quyền truy cập: Administrator\n\n"
        "Các lệnh:\n"
        "/admin - Mở bảng quản trị\n"
        "/health - Kiểm tra trạng thái server\n\n"
        "Lưu ý: Các chức năng quản lý người dùng "
        "và thống kê nâng cao chưa được bật."
    )


# =========================
# XỬ LÝ TIN NHẮN
# =========================

def handle_message(message):
    if "from" not in message or "chat" not in message:
        return

    user = message["from"]
    chat_id = message["chat"]["id"]
    user_id = user["id"]

    save_user(user)

    text = message.get("text", "").strip()

    if not text:
        send_message(
            chat_id,
            "Phiên bản hiện tại hỗ trợ tin nhắn văn bản."
        )
        return

    if text == "/start":
        start_command(message)
        return

    if text == "/help":
        send_message(chat_id, help_message())
        return

    if text == "/reset":
        clear_history(user_id)
        send_message(
            chat_id,
            "🗑 Đã xóa lịch sử hội thoại."
        )
        return

    if text == "/me":
        send_message(
            chat_id,
            account_message(user)
        )
        return

    if text == "/mode":
        send_message(
            chat_id,
            "Chọn chế độ AI:",
            reply_markup=mode_menu()
        )
        return

    if text == "/admin":
        send_message(
            chat_id,
            admin_panel(user_id)
        )
        return

    if text == "/health":
        if user_id not in Config.ADMIN_IDS:
            send_message(chat_id, "Không có quyền.")
            return

        send_message(chat_id, "JAN AI server đang hoạt động.")
        return

    if text.startswith("/"):
        send_message(
            chat_id,
            "Lệnh không tồn tại. Gửi /help để xem hướng dẫn."
        )
        return

    if handle_menu_button(message, text):
        return

    try:
        send_typing(chat_id)

        mode = get_mode(user_id)

        if mode == "search":
            answer = search_message(text)
            send_message(chat_id, answer)
            return

        answer = ask_ai(user_id, text)
        send_message(chat_id, answer)

    except Exception:
        logger.exception(
            "Message processing failed for user %s",
            user_id
        )

        send_message(
            chat_id,
            "⚠️ JAN AI gặp lỗi khi xử lý yêu cầu.\n"
            "Vui lòng thử lại sau."
        )


# =========================
# CALLBACK BUTTON
# =========================

def handle_callback(callback):
    callback_id = callback["id"]
    user = callback.get("from", {})
    user_id = user.get("id")
    data = callback.get("data", "")

    chat = callback.get("message", {}).get("chat", {})
    chat_id = chat.get("id")

    modes = {
        "mode_chat": ("chat", "🤖 Chat AI"),
        "mode_coding": ("coding", "💻 Coding AI"),
        "mode_reasoning": ("reasoning", "🧠 Reasoning AI"),
        "mode_search": ("search", "🌐 Web Search")
    }

    if data in modes:
        mode, name = modes[data]
        set_mode(user_id, mode)

        answer_callback(
            callback_id,
            f"Đã bật {name}"
        )

        if chat_id:
            send_message(
                chat_id,
                f"✅ Đã chuyển sang {name}.\n"
                "Gửi tin nhắn để bắt đầu."
            )

        return

    answer_callback(callback_id, "Không nhận diện được thao tác.")


# =========================
# FLASK ROUTES
# =========================

@app.get("/")
def home():
    return jsonify({
        "name": "JAN AI",
        "status": "online",
        "version": "2.0.0"
    })


@app.get("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": "JAN AI"
    })


@app.post("/webhook")
def webhook():
    if Config.WEBHOOK_SECRET:
        supplied = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token",
            ""
        )

        if supplied != Config.WEBHOOK_SECRET:
            return jsonify({
                "error": "Unauthorized"
            }), 403

    update = request.get_json(silent=True) or {}

    update_id = update.get("update_id")

    if update_id is not None:
        if update_id in PROCESSED_UPDATES:
            return jsonify({"ok": True})

        PROCESSED_UPDATES.add(update_id)

        if len(PROCESSED_UPDATES) > MAX_PROCESSED_UPDATES:
            PROCESSED_UPDATES.clear()
            PROCESSED_UPDATES.add(update_id)

    try:
        message = update.get("message")

        if message:
            handle_message(message)

        callback = update.get("callback_query")

        if callback:
            handle_callback(callback)

        return jsonify({"ok": True})

    except Exception:
        logger.exception("Webhook processing failed")
        return jsonify({"ok": False}), 500


# =========================
# KHỞI ĐỘNG DATABASE
# =========================

init_db()


# =========================
# CẤU HÌNH WEBHOOK
# =========================

def setup_webhook():
    if not Config.BOT_TOKEN:
        logger.error("BOT_TOKEN is missing")
        return

    if not Config.WEBHOOK_URL:
        logger.error("WEBHOOK_URL is missing")
        return

    payload = {
        "url": Config.WEBHOOK_URL + "/webhook",
        "allowed_updates": [
            "message",
            "callback_query"
        ]
    }

    if Config.WEBHOOK_SECRET:
        payload["secret_token"] = Config.WEBHOOK_SECRET

    try:
        result = telegram("setWebhook", payload)
        logger.info("Webhook configured: %s", result)

    except Exception:
        logger.exception("Webhook setup failed")


setup_webhook()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "10000"))

    app.run(
        host="0.0.0.0",
        port=port
    )
