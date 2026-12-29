
import requests
from config import Config

TIMEOUT = 90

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
"""


def get_error(response):
    try:
        data = response.json()
        error = data.get("error", {})
        if isinstance(error, dict):
            return error.get("message", str(data))
        return str(data)
    except Exception:
        return response.text[:1000]


def call_gemini(messages):
    if not Config.GEMINI_API_KEY:
        raise RuntimeError("Chưa cấu hình GEMINI_API_KEY")

    model = Config.GEMINI_MODEL.strip()

    contents = []

    for msg in messages:
        role = msg.get("role")

        if role not in ("user", "assistant"):
            continue

        content = str(msg.get("content", "")).strip()

        if not content:
            continue

        contents.append({
            "role": "model" if role == "assistant" else "user",
            "parts": [{"text": content}]
        })

    if not contents:
        raise RuntimeError("Không có nội dung gửi đến Gemini")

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
            "maxOutputTokens": Config.MAX_OUTPUT_TOKENS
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
            f"Gemini HTTP {response.status_code}: {get_error(response)}"
        )

    data = response.json()

    candidates = data.get("candidates", [])

    if not candidates:
        raise RuntimeError(
            f"Gemini không trả về candidates: {data}"
        )

    parts = candidates[0].get("content", {}).get("parts", [])

    answer = "\n".join(
        part.get("text", "")
        for part in parts
        if part.get("text")
    ).strip()

    if not answer:
        raise RuntimeError("Gemini trả về nội dung trống")

    return answer


def call_groq(messages):
    if not Config.GROQ_API_KEY:
        raise RuntimeError("Chưa cấu hình GROQ_API_KEY")

    payload = [
        {
            "role": "system",
            "content": SYSTEM_PROMPT
        }
    ]

    for msg in messages:
        role = msg.get("role")

        if role not in ("user", "assistant"):
            continue

        content = str(msg.get("content", "")).strip()

        if content:
            payload.append({
                "role": role,
                "content": content
            })

    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {Config.GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": Config.GROQ_MODEL,
            "messages": payload,
            "max_completion_tokens": Config.MAX_OUTPUT_TOKENS
        },
        timeout=TIMEOUT
    )

    if not response.ok:
        raise RuntimeError(
            f"Groq HTTP {response.status_code}: {get_error(response)}"
        )

    data = response.json()

    choices = data.get("choices", [])

    if not choices:
        raise RuntimeError(f"Groq không trả về choices: {data}")

    answer = (
        choices[0]
        .get("message", {})
        .get("content", "")
    )

    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("Groq trả về nội dung trống")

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

        except Exception as exc:
            errors.append(
                f"{name}: {str(exc)[:700]}"
            )

    return {
        "success": False,
        "answer": (
            "JAN AI chưa kết nối được nhà cung cấp AI.\n\n"
            + "\n".join(errors)
        ),
        "provider": None
    }
