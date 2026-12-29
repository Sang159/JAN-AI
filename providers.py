
import requests
from config import Config

TIMEOUT = 90

# Giới hạn để tránh vượt TPM của API miễn phí.
MAX_INPUT_CHARS = 10000
MAX_MESSAGE_CHARS = 8000
MAX_OUTPUT_TOKENS = 1024
MAX_HISTORY_MESSAGES = 6

SYSTEM_PROMPT = """
Bạn là JAN AI, một trợ lý trí tuệ nhân tạo đa năng.

Năng lực:
- Lập trình và kiến trúc phần mềm.
- Phân tích, suy luận và giải quyết vấn đề.
- Viết nội dung và sáng tạo.
- Toán học và khoa học.
- Phân tích dữ liệu và tài liệu.
- Hướng dẫn công nghệ.

Quy tắc:
1. Trả lời bằng ngôn ngữ người dùng sử dụng.
2. Rõ ràng, chính xác, có cấu trúc.
3. Khi viết code, cung cấp mã hoàn chỉnh theo yêu cầu.
4. Không tự nhận đã thực hiện hành động khi chưa thực hiện.
5. Nói rõ nếu thiếu dữ liệu.
6. Ưu tiên câu trả lời hữu ích và không lan man.
"""


def get_error(response):
    try:
        data = response.json()
        error = data.get("error", {})

        if isinstance(error, dict):
            return str(error.get("message", data))[:700]

        return str(data)[:700]

    except Exception:
        return response.text[:700]


def get_output_limit():
    try:
        configured = int(Config.MAX_OUTPUT_TOKENS)
        return max(256, min(configured, MAX_OUTPUT_TOKENS))
    except (TypeError, ValueError, AttributeError):
        return MAX_OUTPUT_TOKENS


def compact_messages(messages):
    """
    Giữ các tin nhắn gần nhất và giới hạn tổng nội dung.
    Ưu tiên câu hỏi mới nhất của người dùng.
    """

    if not isinstance(messages, list):
        messages = []

    cleaned = []

    for msg in messages:
        if not isinstance(msg, dict):
            continue

        role = msg.get("role")

        if role not in ("user", "assistant"):
            continue

        content = str(msg.get("content", "")).strip()

        if not content:
            continue

        cleaned.append({
            "role": role,
            "content": content
        })

    cleaned = cleaned[-MAX_HISTORY_MESSAGES:]

    if not cleaned:
        raise RuntimeError("Không có nội dung gửi đến AI.")

    result = []
    remaining = MAX_INPUT_CHARS

    # Ưu tiên nội dung mới nhất.
    for msg in reversed(cleaned):
        content = msg["content"]

        if remaining <= 0:
            break

        limit = min(
            MAX_MESSAGE_CHARS,
            remaining
        )

        if len(content) > limit:
            content = (
                "[Nội dung đã được rút gọn để tiết kiệm token]\n\n"
                + content[-max(0, limit - 65):]
            )

        if not content.strip():
            continue

        result.append({
            "role": msg["role"],
            "content": content
        })

        remaining -= len(content)

    result.reverse()

    if not result:
        raise RuntimeError("Nội dung gửi đến AI quá dài.")

    return result


def call_gemini(messages):
    if not Config.GEMINI_API_KEY:
        raise RuntimeError("Chưa cấu hình GEMINI_API_KEY.")

    model = Config.GEMINI_MODEL.strip()

    if not model:
        raise RuntimeError("Chưa cấu hình GEMINI_MODEL.")

    compacted = compact_messages(messages)

    contents = []

    for msg in compacted:
        contents.append({
            "role": (
                "model"
                if msg["role"] == "assistant"
                else "user"
            ),
            "parts": [
                {"text": msg["content"]}
            ]
        })

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{model}:generateContent"
    )

    payload = {
        "systemInstruction": {
            "parts": [{"text": SYSTEM_PROMPT}]
        },
        "contents": contents,
        "generationConfig": {
            "maxOutputTokens": get_output_limit()
        }
    }

    response = requests.post(
        url,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": Config.GEMINI_API_KEY
        },
        json=payload,
        timeout=TIMEOUT
    )

    if not response.ok:
        raise RuntimeError(
            f"Gemini HTTP {response.status_code}: "
            f"{get_error(response)}"
        )

    data = response.json()
    candidates = data.get("candidates", [])

    if not candidates:
        raise RuntimeError(
            "Gemini không trả về nội dung."
        )

    parts = candidates[0].get(
        "content", {}
    ).get("parts", [])

    answer = "\n".join(
        part.get("text", "")
        for part in parts
        if isinstance(part, dict) and part.get("text")
    ).strip()

    if not answer:
        raise RuntimeError(
            "Gemini trả về nội dung trống."
        )

    return answer


def call_groq(messages):
    if not Config.GROQ_API_KEY:
        raise RuntimeError("Chưa cấu hình GROQ_API_KEY.")

    model = Config.GROQ_MODEL.strip()

    if not model:
        raise RuntimeError("Chưa cấu hình GROQ_MODEL.")

    compacted = compact_messages(messages)

    payload_messages = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    payload_messages.extend(compacted)

    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {Config.GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": model,
            "messages": payload_messages,
            "max_completion_tokens": get_output_limit()
        },
        timeout=TIMEOUT
    )

    if not response.ok:
        raise RuntimeError(
            f"Groq HTTP {response.status_code}: "
            f"{get_error(response)}"
        )

    data = response.json()
    choices = data.get("choices", [])

    if not choices:
        raise RuntimeError(
            "Groq không trả về nội dung."
        )

    answer = (
        choices[0]
        .get("message", {})
        .get("content", "")
    )

    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError(
            "Groq trả về nội dung trống."
        )

    return answer.strip()


def generate_ai_response(messages):
    providers = [
        ("Gemini", call_gemini),
        ("Groq", call_groq)
    ]

    errors = []

    for name, provider in providers:
        try:
            answer = provider(messages)

            return {
                "success": True,
                "answer": answer,
                "provider": name
            }

        except requests.exceptions.Timeout:
            errors.append(
                f"{name}: Hết thời gian chờ phản hồi."
            )

        except requests.exceptions.RequestException:
            errors.append(
                f"{name}: Lỗi kết nối nhà cung cấp AI."
            )

        except Exception as exc:
            errors.append(
                f"{name}: {str(exc)[:500]}"
            )

    return {
        "success": False,
        "answer": (
            "JAN AI hiện chưa thể tạo câu trả lời.\n\n"
            + "\n".join(errors)
        ),
        "provider": None
    }
