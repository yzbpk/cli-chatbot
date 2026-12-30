"""文档与幻灯片生成工具。

Agent 的 ``generate_document`` 工具实现：把模型给出的 Markdown 结构渲染成
Word（.docx）或 PowerPoint（.pptx），落盘到可下载目录并返回相对链接。

生成完全在本地完成，不依赖第三方文档服务，断网也能用；失败时不抛异常，
返回 ``[{"error": "..."}]``，由模型自己向用户解释。
"""

import re
import time
from pathlib import Path
from typing import Any

from docx import Document
from pptx import Presentation

# 单次生成的上限，避免模型塞进几百页内容
MAX_SECTIONS = 12
MAX_BLOCKS_PER_SECTION = 8

SUPPORTED_FORMATS = ("docx", "pptx")


def parse_markdown(content: str) -> list[dict[str, Any]]:
    """把 Markdown 拆成小节：``#`` 开头为小节标题，``-`` 开头为要点。

    返回 ``[{"heading": str, "blocks": [(text, is_bullet)]}]``。
    """
    sections: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for raw in (content or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            current = {"heading": line.lstrip("#").strip(), "blocks": []}
            sections.append(current)
            continue
        if current is None:
            current = {"heading": "", "blocks": []}
            sections.append(current)
        is_bullet = line[:2] in {"- ", "* ", "• "}
        text = line[2:].strip() if is_bullet else line
        if text:
            current["blocks"].append((text, is_bullet))

    result = []
    for section in sections[:MAX_SECTIONS]:
        result.append(
            {
                "heading": section["heading"],
                "blocks": section["blocks"][:MAX_BLOCKS_PER_SECTION],
            }
        )
    return [section for section in result if section["heading"] or section["blocks"]]


def _build_docx(title: str, sections: list[dict[str, Any]], path: Path) -> None:
    document = Document()
    document.add_heading(title, level=0)
    for section in sections:
        if section["heading"]:
            document.add_heading(section["heading"], level=1)
        for text, is_bullet in section["blocks"]:
            if is_bullet:
                document.add_paragraph(text, style="List Bullet")
            else:
                document.add_paragraph(text)
    document.save(str(path))


def _build_pptx(title: str, sections: list[dict[str, Any]], path: Path) -> None:
    presentation = Presentation()

    cover = presentation.slides.add_slide(presentation.slide_layouts[0])
    cover.shapes.title.text = title
    cover.placeholders[1].text = "由智能式 AI 对话机器人生成"

    for section in sections:
        slide = presentation.slides.add_slide(presentation.slide_layouts[1])
        slide.shapes.title.text = section["heading"] or title
        frame = slide.placeholders[1].text_frame
        frame.clear()
        for index, (text, _is_bullet) in enumerate(section["blocks"]):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = text
            paragraph.level = 0

    presentation.save(str(path))


def export_document(
    file_format: str, title: str, content: str, files_dir: str | Path
) -> list[dict[str, str]]:
    """生成文件并返回 ``[{"title", "url", "summary"}]``。

    ``url`` 是 ``/files/<文件名>``，由后端静态挂载直接下载。
    """
    fmt = (file_format or "docx").strip().lower().lstrip(".")
    if fmt == "ppt":
        fmt = "pptx"
    if fmt not in SUPPORTED_FORMATS:
        return [{"error": f"不支持的格式：{file_format}，只能是 docx 或 pptx"}]

    sections = parse_markdown(content)
    if not sections:
        return [{"error": "内容为空，无法生成文件"}]

    heading = (title or "").strip() or sections[0]["heading"] or "AI 生成文档"
    directory = Path(files_dir)
    try:
        directory.mkdir(parents=True, exist_ok=True)
        # 文件名只用 ASCII：中文标题在部分浏览器/系统上下载会被转义出错
        slug = re.sub(r"[^A-Za-z0-9_-]+", "", heading)[:30].strip("-_")
        prefix = slug or ("slides" if fmt == "pptx" else "document")
        filename = f"{prefix}-{time.strftime('%Y%m%d-%H%M%S')}.{fmt}"
        path = directory / filename
        if fmt == "docx":
            _build_docx(heading, sections, path)
        else:
            _build_pptx(heading, sections, path)
    except Exception as exc:  # 文件系统异常也要降级成工具错误，而不是 500
        return [{"error": f"{type(exc).__name__}: {exc}"}]

    label = "Word 文档" if fmt == "docx" else "PPT 演示文稿"
    return [
        {
            "title": f"{heading}（{label}）",
            "url": f"/files/{filename}",
            "summary": f"{len(sections)} 个小节，已生成 {fmt.upper()}",
        }
    ]
