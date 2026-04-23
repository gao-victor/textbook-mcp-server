import os

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import (
    TextbookORM,
    ChapterORM,
    SubchapterORM,
    PageORM,
    TextbookUploadMetadata,
)
from pdf_processor import process_pdf_pages
from vector_store import upsert_page_chunks

router = APIRouter()

_API_KEY = os.getenv("MCP_API_KEY", "")


async def _require_api_key(authorization: str | None = Header(default=None)) -> None:
    if not _API_KEY:
        return  # auth disabled when MCP_API_KEY is not set
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    if authorization[7:] != _API_KEY:
        raise HTTPException(status_code=403, detail="Invalid API key")


@router.post("/upload", dependencies=[Depends(_require_api_key)])
async def upload_textbook(
    pdf_file: UploadFile = File(...),
    metadata: str = Form(...),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a textbook PDF together with its metadata (as a JSON string in the
    `metadata` form field).  The server processes every page, extracts text and
    images, and stores the results in the database.
    """
    # ── Validate inputs ──────────────────────────────────────────────────────
    if not pdf_file.filename or not pdf_file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Uploaded file must be a PDF.")

    try:
        meta = TextbookUploadMetadata.model_validate_json(metadata)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid metadata JSON: {exc}")

    if not meta.chapters:
        raise HTTPException(status_code=400, detail="At least one chapter is required.")

    if meta.pdfStartPage < 1:
        raise HTTPException(status_code=400, detail="pdfStartPage must be >= 1.")

    pdf_bytes = await pdf_file.read()

    # ── Persist textbook ─────────────────────────────────────────────────────
    textbook = TextbookORM(
        name=meta.name,
        author=meta.author,
        description=meta.description,
        page_count=meta.pageCount,
        num_of_chapters=len(meta.chapters),
    )
    db.add(textbook)
    await db.flush()  # populate textbook.id

    # ── Persist chapters & subchapters ───────────────────────────────────────
    for ch_in in meta.chapters:
        chapter = ChapterORM(
            textbook_id=textbook.id,
            chapter_number=ch_in.chapterNumber,
            name=ch_in.name,
        )
        db.add(chapter)
        await db.flush()  # populate chapter.id

        for sub_in in ch_in.subChapters:
            subchapter = SubchapterORM(
                chapter_id=chapter.id,
                textbook_id=textbook.id,
                subchapter_number=sub_in.subchapterNumber,
                name=sub_in.name,
                page_start_number=sub_in.pageStartNumber,
                page_end_number=sub_in.pageEndNumber,
            )
            db.add(subchapter)
        await db.flush()

    # ── Process PDF pages ────────────────────────────────────────────────────
    pages_data = await process_pdf_pages(
        pdf_bytes=pdf_bytes,
        pdf_start_page=meta.pdfStartPage,
        page_count=meta.pageCount,
        textbook_id=textbook.id,
    )

    for pd in pages_data:
        db.add(
            PageORM(
                textbook_id=textbook.id,
                page_number=pd["page_number"],
                text_content=pd["text_content"],
                page_image_url=pd["page_image_url"],
                embedded_image_urls=pd["embedded_image_urls"],
            )
        )

    await db.commit()

    # ── Embed pages and upsert to Pinecone ───────────────────────────────────
    vectors_upserted = await upsert_page_chunks(
        textbook_id=textbook.id,
        pages_data=pages_data,
    )

    return {
        "success": True,
        "textbook_id": textbook.id,
        "pages_processed": len(pages_data),
        "vectors_upserted": vectors_upserted,
        "message": f"Textbook '{meta.name}' uploaded successfully with {len(pages_data)} pages.",
    }


@router.get("/textbooks", dependencies=[Depends(_require_api_key)])
async def list_textbooks_admin(db: AsyncSession = Depends(get_db)):
    """Admin endpoint — lists all textbooks (same data as the MCP tool)."""
    result = await db.execute(select(TextbookORM))
    return [    
        {
            "id": t.id,
            "name": t.name,
            "author": t.author,
            "description": t.description,
            "pageCount": t.page_count,
            "numOfChapters": t.num_of_chapters,
        }
        for t in result.scalars().all()
    ]
