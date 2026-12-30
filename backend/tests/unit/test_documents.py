"""文档 / 幻灯片生成工具的单元测试。"""

from pathlib import Path

from docx import Document
from pptx import Presentation

from chatbot.services.documents import export_document, parse_markdown

CONTENT = """# 项目简介
- 一句话定位：带可观测 Agent 的聊天机器人
- 技术栈：FastAPI + Vue 3

# 关键能力
- 联网搜索
- 安全计算器
普通段落也可以写在要点后面。
"""


def test_parse_markdown_sections():
    sections = parse_markdown(CONTENT)

    assert [section["heading"] for section in sections] == ["项目简介", "关键能力"]
    assert sections[0]["blocks"][0] == ("一句话定位：带可观测 Agent 的聊天机器人", True)
    assert sections[1]["blocks"][-1] == ("普通段落也可以写在要点后面。", False)


def test_export_docx_creates_readable_file(tmp_path: Path):
    result = export_document("docx", "项目文档", CONTENT, tmp_path)

    assert "error" not in result[0]
    assert result[0]["url"].startswith("/files/")
    path = tmp_path / result[0]["url"].removeprefix("/files/")
    assert path.is_file() and path.stat().st_size > 0

    text = "\n".join(p.text for p in Document(str(path)).paragraphs)
    assert "项目简介" in text and "联网搜索" in text


def test_export_pptx_has_cover_and_one_slide_per_section(tmp_path: Path):
    result = export_document("pptx", "项目汇报", CONTENT, tmp_path)

    assert "error" not in result[0]
    path = tmp_path / result[0]["url"].removeprefix("/files/")
    presentation = Presentation(str(path))
    assert len(presentation.slides) == 3
    assert presentation.slides[0].shapes.title.text == "项目汇报"
    assert presentation.slides[1].shapes.title.text == "项目简介"


def test_export_document_rejects_unknown_format_and_empty_content(tmp_path: Path):
    assert "error" in export_document("pdf", "标题", CONTENT, tmp_path)[0]
    assert "error" in export_document("docx", "标题", "   ", tmp_path)[0]
