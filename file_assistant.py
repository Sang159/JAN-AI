
import os

MAX_FILE_SIZE = 10 * 1024 * 1024
MAX_TEXT_LENGTH = 10000


def extract_file_text(file_path):
    if not os.path.isfile(file_path):
        raise FileNotFoundError("Không tìm thấy file.")

    if os.path.getsize(file_path) > MAX_FILE_SIZE:
        raise ValueError("File vượt quá giới hạn 10 MB.")

    extension = os.path.splitext(file_path)[1].lower()

    if extension == ".txt":
        with open(file_path, "r", encoding="utf-8", errors="replace") as file:
            text = file.read()

    elif extension == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(file_path)

        if reader.is_encrypted:
            raise ValueError("PDF đang được bảo vệ bằng mật khẩu.")

        pages = []

        for page in reader.pages[:100]:
            pages.append(page.extract_text() or "")

        text = "\n".join(pages)

    elif extension == ".docx":
        from docx import Document

        document = Document(file_path)

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
        ]

        for table in document.tables:
            for row in table.rows:
                paragraphs.append(
                    " | ".join(cell.text for cell in row.cells)
                )

        text = "\n".join(paragraphs)

    elif extension == ".xlsx":
        from openpyxl import load_workbook

        workbook = load_workbook(
            file_path,
            read_only=True,
            data_only=True
        )

        lines = []

        for sheet in workbook.worksheets:
            lines.append(f"WORKSHEET: {sheet.title}")

            for row in sheet.iter_rows(values_only=True):
                values = [
                    str(value) if value is not None else ""
                    for value in row
                ]

                if any(values):
                    lines.append(" | ".join(values))

                if len(lines) >= 5000:
                    break

        workbook.close()
        text = "\n".join(lines)

    else:
        raise ValueError(
            "Định dạng chưa hỗ trợ. "
            "Chỉ nhận PDF, DOCX, XLSX và TXT."
        )

    text = text.strip()

    if not text:
        raise ValueError(
            "Không trích xuất được nội dung văn bản từ file."
        )

    return text[:MAX_TEXT_LENGTH]
