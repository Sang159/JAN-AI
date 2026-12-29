
import requests
from config import Config

TIMEOUT = 90

SYSTEM_PROMPT = """
Bạn là JAN AI, một trợ lý trí tuệ nhân tạo đa năng.
Bạn có năng lực chuyên sâu về:
- Lập trình và kiến trúc phần mềm.
- Phân tích, suy luận và giải quyết vấn đề.
- Viết nội dung và sáng tạo.
- Toán học và khoa học.
- Phân tích dữ liệu và tài liệu.
- Hướng dẫn sử dụng công nghệ.

Quy tắc:
1. Trả lời bằng ngôn ngữ người dùng sử dụng.
2. Viết câu trả lời rõ ràng, chính xác và có cấu trúc.
3. Khi viết code, cung cấp mã hoàn chỉnh trong phạm vi yêu cầu.
4. Không tự nhận đã chạy code hoặc thực hiện hành động
   khi chưa thực sự thực hiện.
5. Nếu thiếu dữ liệu, nói rõ phần dữ liệu còn thiếu.
"""

def call_gemini(messages):
    if not Config.GEMINI_API_KEY:
        raise RuntimeError("Gemini API key chưa được cấu hình")

    contents = []

    for msg in messages:
        if msg["role"] == "system":
            continue

        role = "model" if msg["role"] == "assistant" else "user"

        contents.append({
            "role": role,
            "parts": [{"text": msg["content"]}]
        })

    url = (
        "https://generativelanguage.googleapis.com/"
        f"v1beta/models/{Config.GEMINI_MODEL}:generateContent"
    )

    response = requests.post(
        url,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": Config.GEMINI_API_KEY
        },
        json={
            "systemInstruction": {
                "parts": [{"text": SYSTEM_PROMPT}]
            },
            "contents": contents,
            "generationConfig": {
                "temperature": 0.7,
                "maxOutputTokens": Config.MAX_OUTPUT_TOKENS
            }
        },
        timeout=TIMEOUT
    )

    response.raise_for_status()
    data = response.json()

    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini không trả về nội dung")

    parts = candidates[0].get("content", {}).get("parts", [])
    answer = "\n".join(
        p.get("text", "") for p in parts if p.get("text")
    )

    if not answer.strip():
        raise RuntimeError("Gemini trả về nội dung trống")

    return answer

def call_groq(messages):
    if not Config.GROQ_API_KEY:
        raise RuntimeError("Groq API key chưa được cấu hình")

    payload = [
        {"role": "system", "content": SYSTEM_PROMPT}
    ]

    payload.extend(
        {"role": m["role"], "content": m["content"]}
        for m in messages if m["role"] != "system"
    )

    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {Config.GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": Config.GROQ_MODEL,
            "messages": payload,
            "temperature": 0.7,
            "max_completion_tokens": Config.MAX_OUTPUT_TOKENS
        },
        timeout=TIMEOUT
    )

    response.raise_for_status()
    data = response.json()

    answer = data["choices"][0]["message"]["content"]

    if not answer:
        raise RuntimeError("Groq trả về nội dung trống")

    return answer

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
            errors.append(f"{name}: {str(exc)[:300]}")

    return {
        "success": False,
        "answer": (
            "JAN AI hiện không kết nối được nhà cung cấp AI.\n"
            + "\n".join(errors)
        ),
        "provider": None
    }
