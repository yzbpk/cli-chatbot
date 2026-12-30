"""项目知识库检索：不依赖向量库，用关键词打分从 Markdown 中找相关段落。

这是一个轻量 RAG：把项目文档按空行切成段落，用查询词（中文按二元组）打分，
返回最相关的若干段，并带上 ``notes://文件名`` 作为可追溯引用。
"""

import re
from pathlib import Path

# services/notes.py -> services -> chatbot -> src -> backend
KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / "knowledge"
MAX_SUMMARY_CHARS = 500
MAX_RESULTS = 3


def _tokens(query: str) -> list[str]:
    """把查询拆成英文单词与中文二元组，兼顾中英文。"""
    lowered = query.lower()
    tokens = re.findall(r"[a-z0-9_]+", lowered)
    for run in re.findall(r"[\u4e00-\u9fff]+", lowered):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    # 去重但保持顺序
    return list(dict.fromkeys(tokens)) or [lowered]


def _title_of(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("#"):
            return line.lstrip("#").strip() or fallback
    return fallback


def search_notes(
    query: str,
    limit: int = MAX_RESULTS,
    root: Path | None = None,
) -> list[dict[str, str]]:
    """检索项目知识库，返回 ``[{title, url, summary}]`` 或 ``[{error}]``。"""
    keyword = query.strip()
    if not keyword:
        return [{"error": "知识库查询为空"}]

    base = root or KNOWLEDGE_DIR
    if not base.is_dir():
        return [{"error": "项目知识库为空"}]

    tokens = _tokens(keyword)
    best_by_file: dict[str, tuple[int, str, str]] = {}
    for path in sorted(base.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        title = _title_of(text, path.stem)
        for paragraph in re.split(r"\n\s*\n", text):
            content = " ".join(paragraph.split())
            if len(content) < 12:
                continue
            score = sum(content.lower().count(token) for token in tokens)
            if keyword.lower() in content.lower():
                score += 5
            if score <= 0:
                continue
            current = best_by_file.get(path.name)
            if current is None or score > current[0]:
                best_by_file[path.name] = (score, title, content[:MAX_SUMMARY_CHARS])

    if not best_by_file:
        return [{"error": "知识库中没有找到相关内容"}]

    ranked = sorted(best_by_file.items(), key=lambda item: (-item[1][0], item[0]))
    return [
        {
            "title": f"项目知识库 · {title}",
            "url": f"notes://{name}",
            "summary": summary,
        }
        for name, (_, title, summary) in ranked[: max(1, limit)]
    ]
