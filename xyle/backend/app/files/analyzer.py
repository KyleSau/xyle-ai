from __future__ import annotations

import base64
import mimetypes
from pathlib import Path

from app.db.models import IndexedFile, SessionLocal
from app.generation.config import XyleGenerationConfig
from app.rag.pipeline import RAGPipeline
from app.router.model_router import ModelRole, ModelRouter

IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
DOCUMENT_TYPES = {"pdf", "txt", "markdown"}


def _kind_for_record(record: IndexedFile) -> str:
    if record.source_type.startswith("image"):
        return "image"
    return "document"


def _default_question(kind: str, count: int) -> str:
    if count > 1:
        return "Describe what is in these files. Summarize key information from documents and describe photos clearly."
    if kind == "image":
        return "Describe this image in detail. Include visible text, objects, people, setting, and anything notable."
    return "Summarize this document and explain its key contents, structure, and important details."


async def analyze_files(
    file_ids: list[str],
    question: str | None = None,
    *,
    rag: RAGPipeline | None = None,
) -> dict:
    if not file_ids:
        raise ValueError("At least one file_id is required")

    rag = rag or RAGPipeline()
    router = ModelRouter()

    with SessionLocal() as db:
        records = [db.get(IndexedFile, file_id) for file_id in file_ids]
        if any(r is None for r in records):
            missing = [file_id for file_id, record in zip(file_ids, records) if record is None]
            raise FileNotFoundError(f"Unknown file(s): {', '.join(missing)}")
        records = [r for r in records if r is not None]

    prompt = (question or "").strip() or _default_question(_kind_for_record(records[0]), len(records))

    image_records = [r for r in records if _kind_for_record(r) == "image"]
    doc_records = [r for r in records if _kind_for_record(r) == "document"]

    sections: list[str] = []

    if doc_records:
        doc_section = await _analyze_documents(doc_records, prompt, rag)
        sections.append(doc_section)

    if image_records:
        image_section = await _analyze_images(image_records, prompt, router)
        sections.append(image_section)

    files = [
        {
            "id": r.id,
            "filename": r.filename,
            "source_type": r.source_type,
            "kind": _kind_for_record(r),
            "preview_url": f"/api/files/{r.id}/content",
        }
        for r in records
    ]

    return {
        "ok": True,
        "answer": "\n\n".join(sections).strip(),
        "question": prompt,
        "files": files,
    }


async def _analyze_documents(records: list[IndexedFile], question: str, rag: RAGPipeline) -> str:
    provider, model = ModelRouter().get_chat_provider(ModelRole.CHAT)
    context_parts: list[str] = []

    for record in records:
        path = Path(record.path)
        if not path.exists():
            context_parts.append(f"[{record.filename}] File missing on disk.")
            continue

        chunks = rag.search_file(record.id, question, top_k=8)
        if chunks:
            for chunk in chunks:
                page = f" (page {chunk['page_number']})" if chunk.get("page_number") else ""
                context_parts.append(f"From {record.filename}{page}:\n{chunk['text']}")
        else:
            parsed = rag.parse_file(path, record.source_type)
            excerpt = "\n\n".join(c["text"] for c in parsed[:6])
            if len(parsed) > 6:
                excerpt += f"\n\n[… {len(parsed) - 6} more sections not shown …]"
            context_parts.append(f"Full excerpt from {record.filename}:\n{excerpt or '[No extractable text]'}")

    context = "\n\n---\n\n".join(context_parts)
    messages = [
        {
            "role": "system",
            "content": (
                "You analyze uploaded documents for the user. "
                "Use only the provided excerpts. "
                "If text is incomplete, say so. Do not invent content not present in the excerpts."
            ),
        },
        {
            "role": "user",
            "content": f"Question:\n{question}\n\nDocument excerpts:\n{context}",
        },
    ]
    answer, _ = await provider.complete(messages, model=model, gen_config=XyleGenerationConfig(stream=False))
    return f"**Documents**\n\n{answer.strip()}"


async def _analyze_images(records: list[IndexedFile], question: str, router: ModelRouter) -> str:
    provider, model = router.get_chat_provider(ModelRole.VISION)
    images_b64: list[str] = []
    names: list[str] = []

    for record in records:
        path = Path(record.path)
        if not path.exists():
            continue
        images_b64.append(base64.b64encode(path.read_bytes()).decode("ascii"))
        names.append(record.filename)

    if not images_b64:
        return "**Photos**\n\nCould not read the uploaded image file(s)."

    user_content = question
    if len(names) > 1:
        user_content += f"\n\nAnalyzing {len(names)} images: {', '.join(names)}."

    messages = [
        {
            "role": "system",
            "content": (
                "You describe uploaded photos accurately. "
                "Mention visible text, objects, people, charts, and context. "
                "If something is unclear, say so instead of guessing."
            ),
        },
        {"role": "user", "content": user_content, "images": images_b64},
    ]

    try:
        answer, _ = await provider.complete(messages, model=model, gen_config=XyleGenerationConfig(stream=False))
    except Exception as exc:
        return (
            "**Photos**\n\n"
            f"Could not analyze image(s) with the configured vision model ({model}). "
            f"Use a vision-capable Ollama model (e.g. llava, moondream, qwen2-vl). Error: {exc}"
        )

    return f"**Photos**\n\n{answer.strip()}"


def detect_source_type(filename: str, content_type: str | None) -> tuple[str, str]:
    ext = Path(filename or "").suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        return "image/jpeg", "image"
    if ext == ".png":
        return "image/png", "image"
    if ext == ".webp":
        return "image/webp", "image"
    if ext == ".gif":
        return "image/gif", "image"
    if ext == ".pdf":
        return "pdf", "document"
    if ext in {".txt"}:
        return "txt", "document"
    if ext in {".md", ".markdown"}:
        return "markdown", "document"

    if content_type in IMAGE_TYPES:
        return content_type, "image"
    if content_type == "application/pdf":
        return "pdf", "document"
    if content_type and content_type.startswith("text/"):
        return "txt", "document"

    raise ValueError("Supported: JPG, PNG, WEBP, GIF, PDF, TXT, Markdown")


def content_type_for_record(record: IndexedFile) -> str:
    path = Path(record.path)
    guessed, _ = mimetypes.guess_type(path.name)
    if guessed:
        return guessed
    if record.source_type.startswith("image"):
        return record.source_type
    if record.source_type == "pdf":
        return "application/pdf"
    return "text/plain"
