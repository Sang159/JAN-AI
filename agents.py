
from providers import generate_ai_response


AGENTS = {
    "general": {
        "name": "General AI",
        "prompt": (
            "Bạn là chuyên gia AI tổng quát. "
            "Trả lời rõ ràng, chính xác và hữu ích."
        )
    },
    "coding": {
        "name": "Coding Expert",
        "prompt": (
            "Bạn là kỹ sư phần mềm cao cấp. "
            "Phân tích code, tìm lỗi và viết mã nguồn "
            "hoàn chỉnh, an toàn, dễ triển khai."
        )
    },
    "reasoning": {
        "name": "Reasoning Expert",
        "prompt": (
            "Bạn là chuyên gia phân tích logic. "
            "Đánh giá dữ kiện, giả định và các phương án "
            "trước khi đưa ra kết luận."
        )
    },
    "creative": {
        "name": "Creative Expert",
        "prompt": (
            "Bạn là chuyên gia sáng tạo nội dung. "
            "Hãy tạo nội dung hấp dẫn, tự nhiên và phù hợp "
            "với mục tiêu người dùng."
        )
    }
}


def run_agent(agent_key, task):
    agent = AGENTS.get(agent_key)

    if not agent:
        return {
            "success": False,
            "answer": "Không tìm thấy AI chuyên gia."
        }

    messages = [
        {
            "role": "user",
            "content": (
                f"{agent['prompt']}\n\n"
                f"NHIỆM VỤ:\n{task}"
            )
        }
    ]

    try:
        result = generate_ai_response(messages)

        if not isinstance(result, dict):
            raise RuntimeError("AI provider trả về dữ liệu không hợp lệ.")

        return result

    except Exception as error:
        return {
            "success": False,
            "answer": f"AI chuyên gia gặp lỗi: {error}"
        }


def multi_agent(task):
    """
    Ba chuyên gia phân tích độc lập,
    sau đó một lượt tổng hợp kết quả.
    """

    selected_agents = [
        "general",
        "coding",
        "reasoning"
    ]

    reports = []

    for key in selected_agents:
        result = run_agent(key, task)

        if result.get("success"):
            reports.append(
                f"### {AGENTS[key]['name']}\n"
                f"{result.get('answer', '')}"
            )
        else:
            reports.append(
                f"### {AGENTS[key]['name']}\n"
                f"Không thể hoàn thành phân tích."
            )

    combined = "\n\n".join(reports)

    final_result = run_agent(
        "general",
        (
            "Hãy tổng hợp các phân tích dưới đây thành "
            "một câu trả lời thống nhất, dễ hiểu. "
            "Chỉ rõ điểm chưa chắc chắn nếu có.\n\n"
            f"YÊU CẦU:\n{task}\n\n"
            f"CÁC PHÂN TÍCH:\n{combined}"
        )
    )

    return final_result
