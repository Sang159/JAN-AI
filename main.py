
import os
import re
import html
import time
import tempfile
import logging
import threading

import requests
from bs4 import BeautifulSoup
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
from agents import multi_agent
from file_assistant import extract_file_text


# =====================================================
# CONFIGURATION
# =====================================================

app = Flask(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

logger = logging.getLogger("JAN_AI")

BOT_TOKEN = Config.BOT_TOKEN
WEBHOOK_URL = Config.WEBHOOK_URL
WEBHOOK_SECRET = Config.WEBHOOK_SECRET

TELEGRAM_API = (
    f"https://api.telegram.org/bot{BOT_TOKEN}"
)

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_MESSAGE_LENGTH = 4000

USER_MODES = {}
PROCESSED_UPDATES = set()
UPDATE_LOCK = threading.Lock()

SUPPORTED_FILES = {
    ".pdf",
    ".docx",
    ".xlsx",
    ".txt"
}


# =====================================================
# TELEGRAM API
# =====================================================

def telegram_request(method, data=None, files=None, timeout=60):

    if not BOT_TOKEN:
        logger.error("BOT_TOKEN is missing.")
        return None

    try:
        response = requests.post(
            f"{TELEGRAM_API}/{method}",
            data=data,
            files=files,
            timeout=timeout
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            logger.error(
                "Telegram API error: %s",
                result
            )
            return None

        return result.get("result")

    except requests.RequestException as error:
        logger.error(
            "Telegram request failed: %s",
            error
        )
        return None


def send_message(chat_id, text, reply_markup=None):

    if not text:
        text = "JAN AI chưa có nội dung trả lời."

    chunks = [
        text[i:i + MAX_MESSAGE_LENGTH]
        for i in range(0, len(text), MAX_MESSAGE_LENGTH)
    ]

    for index, chunk in enumerate(chunks):

        data = {
            "chat_id": chat_id,
            "text": chunk
        }

        if index == 0 and reply_markup:
            data["reply_markup"] = reply_markup

        telegram_request(
            "sendMessage",
            data=data
        )


def send_typing(chat_id):

    telegram_request(
        "sendChatAction",
        data={
            "chat_id": chat_id,
            "action": "typing"
        }
    )


def answer_callback(callback_id, text=""):

    telegram_request(
        "answerCallbackQuery",
        data={
            "callback_query_id": callback_id,
            "text": text
        }
    )


# =====================================================
# KEYBOARDS
# =====================================================

def main_menu():

    return {
        "keyboard": [
            [
                {"text": "💬 Chat AI"},
                {"text": "💻 Coding AI"}
            ],
            [
                {"text": "🧠 Reasoning AI"},
                {"text": "🌐 Web Search"}
            ],
            [
                {"text": "🤖 Multi-Agent"},
                {"text": "📂 File AI"}
            ],
            [
                {"text": "👤 Tài khoản"},
                {"text": "⚙️ Chế độ"}
            ],
            [
                {"text": "🗑 Xóa lịch sử"},
                {"text": "❓ Trợ giúp"}
            ]
        ],
        "resize_keyboard": True
    }


def mode_keyboard():

    return {
        "inline_keyboard": [
            [
                {
                    "text": "💬 Chat AI",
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
            ],
            [
                {
                    "text": "🤖 Multi-Agent",
                    "callback_data": "mode_agents"
                }
            ]
        ]
    }


# =====================================================
# USER MODES
# =====================================================

MODES = {
    "chat": "Chat AI",
    "coding": "Coding AI",
    "reasoning": "Reasoning AI",
    "search": "Web Search",
    "agents": "Multi-Agent",
    "file": "File AI"
}


def get_mode(user_id):

    return USER_MODES.get(user_id, "chat")


def set_mode(user_id, mode):

    if mode not in MODES:
        return False

    USER_MODES[user_id] = mode

    return True


# =====================================================
# USER ACCOUNT
# =====================================================

def account_message(user_id):

    user = get_user(user_id)

    if not user:
        return (
            "👤 TÀI KHOẢN JAN AI\n\n"
            f"ID: {user_id}\n"
            "Điểm: 100\n"
            f"Chế độ: {MODES[get_mode(user_id)]}"
        )

    return (
        "👤 TÀI KHOẢN JAN AI\n\n"
        f"ID: {user_id}\n"
        f"Tên: {user.get('first_name') or 'Người dùng'}\n"
        f"Username: @{user.get('username') or 'Chưa có'}\n"
        f"Điểm: {user.get('points', 100)}\n"
        f"Chế độ: {MODES[get_mode(user_id)]}"
    )


# =====================================================
# WEB SEARCH
# =====================================================

def web_search(query):

def web_search(query):
    """Search the web and let JAN AI analyze the results."""

    try:
        response = requests.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers={
                "User-Agent": "Mozilla/5.0 JAN-AI/2.0"
            },
            timeout=20
        )
        response.raise_for_status()

        soup = BeautifulSoup(
            response.text,
            "html.parser"
        )

        results = []

        for item in soup.select(".result")[:8]:
            title_element = item.select_one(
                ".result__title"
            )
            link_element = item.select_one(
                ".result__url"
            )
            snippet_element = item.select_one(
                ".result__snippet"
            )

            if not title_element:
                continue

            link = ""

            if link_element:
                link = link_element.get("href", "")

            if not link:
                continue

            title = title_element.get_text(
                " ", strip=True
            )

            snippet = (
                snippet_element.get_text(
                    " ", strip=True
                )
                if snippet_element else ""
            )

            results.append({
                "title": title,
                "url": link,
                "snippet": snippet
            })

        if not results:
            return (
                "Không tìm thấy kết quả phù hợp. "
                "Hãy thử từ khóa khác."
            )

        sources = "\n\n".join(
            f"NGUỒN {i}:\n"
            f"Tiêu đề: {item['title']}\n"
            f"URL: {item['url']}\n"
            f"Nội dung: {item['snippet']}"
            for i, item in enumerate(results, 1)
        )

        prompt = f"""
Bạn là JAN AI Web Research Assistant.

Người dùng muốn tìm kiếm:
{query}

Dữ liệu tìm kiếm từ Internet:
{sources}

NHIỆM VỤ:
1. Phân tích các kết quả tìm kiếm.
2. Trả lời trực tiếp câu hỏi của người dùng.
3. Tổng hợp thông tin từ nhiều nguồn.
4. Không tự bịa thông tin.
5. Nếu nguồn chưa đủ dữ liệu, hãy nói rõ.
6. Đính kèm URL nguồn tham khảo.
7. Trả lời bằng tiếng Việt, trình bày dễ đọc.

Lưu ý: Chỉ sử dụng dữ liệu được cung cấp.
Không khẳng định rằng bạn đã đọc toàn bộ trang web.
"""

        result = generate_ai_response([
            {
                "role": "user",
                "content": prompt
            }
        ])

        success, answer = normalize_ai_result(result)

        if not success:
            return (
                "Đã tìm thấy kết quả nhưng AI "
                "không thể tổng hợp.\n\n"
                + "\n\n".join(
                    f"{item['title']}\n{item['url']}"
                    for item in results
                )
            )

        return (
            "🌐 JAN AI WEB RESEARCH\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            + answer
            + "\n\n📚 CÁC NGUỒN TÌM KIẾM:\n"
            + "\n".join(
                f"{i}. {item['title']}\n{item['url']}"
                for i, item in enumerate(results, 1)
            )
        )

    except Exception:
        logger.exception("Web Search AI failed")

        return (
            "❌ JAN AI không thể tìm kiếm Internet "
            "lúc này. Vui lòng thử lại sau."
        )



# =====================================================
# AI RESPONSE
# =====================================================

def normalize_ai_result(result):

    if isinstance(result, dict):

        success = result.get("success", True)

        answer = (
            result.get("answer")
            or result.get("content")
            or result.get("text")
            or ""
        )

        if not success:
            return False, str(
                answer or "AI provider gặp lỗi."
            )

        if not answer:
            return False, "AI không trả về nội dung."

        return True, str(answer)

    if isinstance(result, str):

        if result.strip():
            return True, result

    return False, "AI provider trả về dữ liệu không hợp lệ."


def ask_ai(user_id, prompt):

    mode = get_mode(user_id)

    instructions = {
        "chat": (
            "Bạn là JAN AI, trợ lý AI thông minh. "
            "Trả lời bằng tiếng Việt khi phù hợp, "
            "rõ ràng, chính xác và hữu ích."
        ),

        "coding": (
            "Bạn là chuyên gia lập trình cao cấp. "
            "Viết code hoàn chỉnh, dễ triển khai. "
            "Giải thích lỗi và cách sửa rõ ràng."
        ),

        "reasoning": (
            "Bạn là chuyên gia phân tích và suy luận. "
            "Phân tích dữ kiện, giả định và kết luận "
            "một cách logic."
        )
    }

    system_instruction = instructions.get(
        mode,
        instructions["chat"]
    )

    try:

        history = get_history(
            user_id,
            limit=Config.MAX_HISTORY
        )

        messages = [
            {
                "role": "user",
                "content": (
                    system_instruction
                    + "\n\nYÊU CẦU:\n"
                    + prompt
                )
            }
        ]

        if history:

            messages = []

            messages.append({
                "role": "user",
                "content": system_instruction
            })

            messages.extend(history)

            messages.append({
                "role": "user",
                "content": prompt
            })

        result = generate_ai_response(messages)

        success, answer = normalize_ai_result(result)

        if success:

            save_message(
                user_id,
                "user",
                prompt
            )

            save_message(
                user_id,
                "assistant",
                answer
            )

        return answer

    except Exception as error:

        logger.exception("AI response failed")

        return (
            "JAN AI đang gặp lỗi khi xử lý yêu cầu.\n"
            "Vui lòng thử lại sau."
        )


# =====================================================
# MULTI-AGENT
# =====================================================

def ask_multi_agent(user_id, prompt):

    try:

        send_typing(user_id)

        result = multi_agent(prompt)

        success, answer = normalize_ai_result(result)

        if not success:
            return answer

        save_message(
            user_id,
            "user",
            "[MULTI-AGENT] " + prompt
        )

        save_message(
            user_id,
            "assistant",
            answer
        )

        return (
            "🤖 JAN AI MULTI-AGENT\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            + answer
        )

    except Exception:

        logger.exception("Multi-Agent failed")

        return (
            "Multi-Agent đang gặp lỗi. "
            "Vui lòng thử lại sau."
        )


# =====================================================
# FILE AI
# =====================================================
# =========================
# FILE AI
# =========================
def download_telegram_file(file_id, extension):

    file_info = telegram_request(
        "getFile",
        data={
            "file_id": file_id
        }
    )

    if not file_info:
        raise RuntimeError(
            "Không thể lấy thông tin file từ Telegram."
        )

    file_path = file_info.get("file_path")

    if not file_path:
        raise RuntimeError(
            "Telegram không cung cấp đường dẫn file."
        )

    file_url = (
        f"https://api.telegram.org/file/bot"
        f"{BOT_TOKEN}/{file_path}"
    )

    response = requests.get(
        file_url,
        stream=True,
        timeout=60
    )

    response.raise_for_status()

    temp_file = tempfile.NamedTemporaryFile(
        suffix=extension,
        delete=False
    )

    total_size = 0

    try:

        for chunk in response.iter_content(
            chunk_size=8192
        ):

            if not chunk:
                continue

            total_size += len(chunk)

            if total_size > MAX_FILE_SIZE:

                raise ValueError(
                    "File vượt quá giới hạn 10 MB."
                )

            temp_file.write(chunk)

        temp_file.close()

        if total_size == 0:
            raise ValueError("File rỗng.")

        return temp_file.name

    except Exception:

        temp_file.close()

        if os.path.exists(temp_file.name):
            os.remove(temp_file.name)

        raise


def handle_document(message):

    chat_id = message["chat"]["id"]
    user = message["from"]

    document = message.get("document", {})

    filename = document.get(
        "file_name",
        "document"
    )

    extension = os.path.splitext(
        filename
    )[1].lower()

    file_size = document.get(
        "file_size",
        0
    )

    if extension not in SUPPORTED_FILES:

        send_message(
            chat_id,
            "❌ Định dạng file chưa được hỗ trợ.\n\n"
            "JAN AI hỗ trợ:\n"
            "• PDF\n"
            "• DOCX\n"
            "• XLSX\n"
            "• TXT"
        )

        return

    if file_size and file_size > MAX_FILE_SIZE:

        send_message(
            chat_id,
            "❌ File vượt quá giới hạn 10 MB."
        )

        return

    temp_path = None

    try:

        send_typing(chat_id)

        send_message(
            chat_id,
            "📂 JAN AI đang đọc file của bạn..."
        )

        temp_path = download_telegram_file(
            document["file_id"],
            extension
        )

        extracted_text = extract_file_text(
            temp_path
        )

        question = message.get("caption", "").strip()

        if not question:

            question = (
                "Hãy phân tích tài liệu dưới đây. "
                "Tóm tắt nội dung, chỉ ra các ý quan trọng "
                "và giải thích những phần cần thiết."
            )

        prompt = (
            "Bạn là JAN AI File Assistant.\n"
            "Hãy đọc và phân tích tài liệu được cung cấp.\n\n"
            f"TÊN FILE: {filename}\n\n"
            f"YÊU CẦU NGƯỜI DÙNG:\n{question}\n\n"
            "NỘI DUNG TÀI LIỆU:\n"
            f"{extracted_text}"
        )

        answer = ask_ai(
            user["id"],
            prompt
        )

        send_message(
            chat_id,
            "📄 JAN AI FILE ASSISTANT\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
            + answer
        )

    except Exception as error:

        logger.exception("File processing failed")

        send_message(
            chat_id,
            "❌ Không thể xử lý file.\n\n"
            f"Lý do: {str(error)}"
        )

    finally:

        if temp_path and os.path.exists(temp_path):

            try:
                os.remove(temp_path)

            except OSError:
                logger.warning(
                    "Could not remove temporary file."
                )


# =====================================================
# MENU HANDLER
# =====================================================

def handle_menu_button(chat_id, user_id, text):

    if text == "💬 Chat AI":

        set_mode(user_id, "chat")

        send_message(
            chat_id,
            "💬 Đã bật Chat AI. Hãy gửi câu hỏi!",
            main_menu()
        )

        return True

    if text == "💻 Coding AI":

        set_mode(user_id, "coding")

        send_message(
            chat_id,
            "💻 Coding AI đã sẵn sàng. "
            "Gửi code hoặc yêu cầu lập trình!",
            main_menu()
        )

        return True

    if text == "🧠 Reasoning AI":

        set_mode(user_id, "reasoning")

        send_message(
            chat_id,
            "🧠 Reasoning AI đã sẵn sàng!",
            main_menu()
        )

        return True

    if text == "🌐 Web Search":

        set_mode(user_id, "search")

        send_message(
            chat_id,
            "🌐 Web Search đã bật.\n"
            "Gửi từ khóa bạn muốn tìm kiếm.",
            main_menu()
        )

        return True

    if text == "🤖 Multi-Agent":

        set_mode(user_id, "agents")

        send_message(
            chat_id,
            "🤖 MULTI-AGENT ĐÃ BẬT!\n\n"
            "Nhiều chuyên gia AI sẽ cùng phân tích "
            "và tổng hợp câu trả lời cho bạn.\n\n"
            "Hãy gửi nhiệm vụ.",
            main_menu()
        )

        return True

    if text == "📂 File AI":

        set_mode(user_id, "file")

        send_message(
            chat_id,
            "📂 FILE AI ĐÃ BẬT!\n\n"
            "Gửi một file PDF, DOCX, XLSX hoặc TXT "
            "để JAN AI đọc và phân tích.\n\n"
            "Bạn cũng có thể ghi yêu cầu vào phần "
            "caption của file.",
            main_menu()
        )

        return True

    if text == "👤 Tài khoản":

        send_message(
            chat_id,
            account_message(user_id),
            main_menu()
        )

        return True

    if text == "⚙️ Chế độ":

        send_message(
            chat_id,
            "⚙️ Chọn chế độ AI:",
            mode_keyboard()
        )

        return True

    if text == "🗑 Xóa lịch sử":

        clear_history(user_id)

        send_message(
            chat_id,
            "🗑 Đã xóa lịch sử trò chuyện của bạn.",
            main_menu()
        )

        return True

    if text == "❓ Trợ giúp":

        send_message(
            chat_id,
            "❓ HƯỚNG DẪN JAN AI\n\n"
            "💬 Chat AI: Trò chuyện thông minh.\n"
            "💻 Coding AI: Viết và sửa code.\n"
            "🧠 Reasoning AI: Phân tích logic.\n"
            "🌐 Web Search: Tìm thông tin trên web.\n"
            "🤖 Multi-Agent: Nhiều AI cùng phân tích.\n"
            "📂 File AI: Đọc PDF, DOCX, XLSX, TXT.\n\n"
            "Chọn chức năng trong menu để sử dụng.",
            main_menu()
        )

        return True

    return False


# =====================================================
# MESSAGE HANDLER
# =====================================================

def handle_message(message):

    chat = message.get("chat", {})
    user = message.get("from", {})

    if not chat or not user:
        return

    chat_id = chat["id"]
    user_id = user["id"]

    save_user(user)

    # Document processing
    if message.get("document"):

        handle_document(message)

        return

    text = message.get("text", "").strip()

    if not text:
        return

    # Commands
    if text.startswith("/start"):

        set_mode(user_id, "chat")

        send_message(
            chat_id,
            "👋 Xin chào! Chào mừng đến với JAN AI.\n\n"
            "Trợ lý AI đa chức năng của bạn đã sẵn sàng.\n"
            "Hãy chọn chức năng bên dưới.",
            main_menu()
        )

        return

    if text.startswith("/help"):

        handle_menu_button(
            chat_id,
            user_id,
            "❓ Trợ giúp"
        )

        return

    if text.startswith("/account"):

        handle_menu_button(
            chat_id,
            user_id,
            "👤 Tài khoản"
        )

        return

    if text.startswith("/clear"):

        handle_menu_button(
            chat_id,
            user_id,
            "🗑 Xóa lịch sử"
        )

        return

    if text.startswith("/menu"):

        send_message(
            chat_id,
            "📋 MENU JAN AI",
            main_menu()
        )

        return

    # Menu buttons
    if handle_menu_button(
        chat_id,
        user_id,
        text
    ):

        return

    send_typing(chat_id)

    mode = get_mode(user_id)

    # Web Search
    if mode == "search":

        answer = web_search(text)

        send_message(
            chat_id,
            answer
        )

        save_message(
            user_id,
            "user",
            text
        )

        save_message(
            user_id,
            "assistant",
            answer
        )

        return

    # Multi-Agent
    if mode == "agents":

        answer = ask_multi_agent(
            user_id,
            text
        )

        send_message(
            chat_id,
            answer
        )

        return

    # File AI mode
    if mode == "file":

        send_message(
            chat_id,
            "📂 Bạn đang ở chế độ File AI.\n\n"
            "Hãy gửi file PDF, DOCX, XLSX hoặc TXT "
            "để mình phân tích."
        )

        return

    # Normal AI
    answer = ask_ai(
        user_id,
        text
    )

    send_message(
        chat_id,
        answer
    )


# =====================================================
# CALLBACK HANDLER
# =====================================================

def handle_callback(callback):

    callback_id = callback.get("id")

    data = callback.get("data", "")

    user = callback.get("from", {})

    user_id = user.get("id")

    message = callback.get("message", {})

    chat_id = message.get(
        "chat",
        {}
    ).get("id")

    if not user_id or not chat_id:
        answer_callback(
            callback_id,
            "Không thể xác định người dùng."
        )
        return

    if data.startswith("mode_"):

        mode = data.replace(
            "mode_",
            "",
            1
        )

        if set_mode(user_id, mode):

            answer_callback(
                callback_id,
                f"Đã chuyển sang {MODES[mode]}"
            )

            send_message(
                chat_id,
                f"✅ Đã bật {MODES[mode]}.",
                main_menu()
            )

        else:

            answer_callback(
                callback_id,
                "Chế độ không hợp lệ."
            )

        return

    answer_callback(
        callback_id,
        "Lệnh không được hỗ trợ."
    )


# =====================================================
# WEBHOOK
# =====================================================

@app.route("/", methods=["GET"])
def home():

    return jsonify({
        "status": "online",
        "bot": "JAN AI",
        "version": "3.0"
    })


@app.route("/health", methods=["GET"])
def health():

    return jsonify({
        "status": "healthy",
        "service": "JAN AI"
    })


@app.route("/webhook", methods=["POST"])
def webhook():

    if WEBHOOK_SECRET:

        incoming_secret = request.headers.get(
            "X-Telegram-Bot-Api-Secret-Token",
            ""
        )

        if incoming_secret != WEBHOOK_SECRET:

            return jsonify({
                "ok": False,
                "error": "Unauthorized"
            }), 403

    update = request.get_json(
        silent=True
    )

    if not update:

        return jsonify({
            "ok": False,
            "error": "Invalid update"
        }), 400

    update_id = update.get("update_id")

    if update_id is not None:

        with UPDATE_LOCK:

            if update_id in PROCESSED_UPDATES:

                return jsonify({
                    "ok": True,
                    "duplicate": True
                })

            PROCESSED_UPDATES.add(update_id)

            if len(PROCESSED_UPDATES) > 2000:

                PROCESSED_UPDATES.clear()

                PROCESSED_UPDATES.add(update_id)

    try:

        if "message" in update:

            handle_message(
                update["message"]
            )

        elif "callback_query" in update:

            handle_callback(
                update["callback_query"]
            )

        return jsonify({
            "ok": True
        })

    except Exception:

        logger.exception(
            "Webhook processing error"
        )

        return jsonify({
            "ok": False
        }), 500


# =====================================================
# DATABASE AND WEBHOOK SETUP
# =====================================================

def setup_webhook():

    if not BOT_TOKEN:

        logger.error(
            "BOT_TOKEN is missing. "
            "Check Render Environment."
        )

        return

    if not WEBHOOK_URL:

        logger.warning(
            "WEBHOOK_URL is missing. "
            "Webhook was not configured."
        )

        return

    webhook_url = (
        WEBHOOK_URL.rstrip("/")
        + "/webhook"
    )

    data = {
        "url": webhook_url
    }

    if WEBHOOK_SECRET:

        data["secret_token"] = WEBHOOK_SECRET

    try:

        result = telegram_request(
            "setWebhook",
            data=data
        )

        if result:

            logger.info(
                "Telegram webhook configured."
            )

        else:

            logger.error(
                "Could not configure Telegram webhook."
            )

    except Exception:

        logger.exception(
            "Webhook setup failed."
        )


try:

    init_db()

    logger.info(
        "JAN AI database initialized."
    )

except Exception:

    logger.exception(
        "Database initialization failed."
    )


if BOT_TOKEN and WEBHOOK_URL:

    setup_webhook()


# =====================================================
# START SERVER
# =====================================================

if __name__ == "__main__":

    port = int(
        os.getenv("PORT", "10000")
    )

    logger.info(
        "JAN AI Bot server started."
    )

    app.run(
        host="0.0.0.0",
        port=port
    )
