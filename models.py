from datetime import datetime
from typing import Optional
from sqlalchemy import Integer, String, Text, ForeignKey, DateTime, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pydantic import BaseModel
from database import Base


# ── SQLAlchemy ORM Models ──────────────────────────────────────────────────────

class TextbookORM(Base):
    __tablename__ = "textbooks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False)
    num_of_chapters: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    chapters: Mapped[list["ChapterORM"]] = relationship(
        "ChapterORM", back_populates="textbook", cascade="all, delete-orphan"
    )
    pages: Mapped[list["PageORM"]] = relationship(
        "PageORM", back_populates="textbook", cascade="all, delete-orphan"
    )


class ChapterORM(Base):
    __tablename__ = "chapters"
    __table_args__ = (UniqueConstraint("textbook_id", "chapter_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    textbook_id: Mapped[int] = mapped_column(Integer, ForeignKey("textbooks.id"), nullable=False)
    chapter_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)

    textbook: Mapped["TextbookORM"] = relationship("TextbookORM", back_populates="chapters")
    subchapters: Mapped[list["SubchapterORM"]] = relationship(
        "SubchapterORM", back_populates="chapter", cascade="all, delete-orphan"
    )


class SubchapterORM(Base):
    __tablename__ = "subchapters"
    __table_args__ = (UniqueConstraint("chapter_id", "subchapter_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chapter_id: Mapped[int] = mapped_column(Integer, ForeignKey("chapters.id"), nullable=False)
    # Denormalized for efficient page-range queries without extra joins
    textbook_id: Mapped[int] = mapped_column(Integer, ForeignKey("textbooks.id"), nullable=False)
    subchapter_number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    page_start_number: Mapped[int] = mapped_column(Integer, nullable=False)
    page_end_number: Mapped[int] = mapped_column(Integer, nullable=False)

    chapter: Mapped["ChapterORM"] = relationship("ChapterORM", back_populates="subchapters")


class PageORM(Base):
    __tablename__ = "pages"
    __table_args__ = (UniqueConstraint("textbook_id", "page_number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    textbook_id: Mapped[int] = mapped_column(Integer, ForeignKey("textbooks.id"), nullable=False)
    # Textbook page number (not PDF page index — users define the mapping via pdfStartPage)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    text_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # URL to a full-page PNG render — useful for vision-capable AI tutors
    page_image_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    # URLs to individual images embedded within this PDF page
    embedded_image_urls: Mapped[list] = mapped_column(JSON, default=list)

    textbook: Mapped["TextbookORM"] = relationship("TextbookORM", back_populates="pages")


# ── Pydantic Schemas (MCP responses) ─────────────────────────────────────────

class TextbookInfo(BaseModel):
    id: int
    name: str
    author: str
    description: Optional[str]
    pageCount: int
    numOfChapters: int


class SubChapter(BaseModel):
    name: str
    subchapterNumber: int
    pageStartNumber: int
    pageEndNumber: int


class Chapter(BaseModel):
    name: str
    chapterNumber: int
    subChapters: list[SubChapter]


class PageContent(BaseModel):
    text: str
    pageImageUrl: Optional[str]
    embeddedImageUrls: list[str]


class PageObject(BaseModel):
    pageNumber: int
    content: PageContent


class ContentChunk(BaseModel):
    pageNumber: int
    snippet: str


class FindContentResult(BaseModel):
    textbookId: int
    results: list[ContentChunk]


# ── Pydantic Schemas (upload API) ────────────────────────────────────────────

class SubchapterInput(BaseModel):
    name: str
    subchapterNumber: int
    pageStartNumber: int
    pageEndNumber: int


class ChapterInput(BaseModel):
    name: str
    chapterNumber: int
    subChapters: list[SubchapterInput]


class TextbookUploadMetadata(BaseModel):
    name: str
    author: str
    description: Optional[str] = None
    pageCount: int
    # Which 1-indexed PDF page maps to textbook page 1 (handles cover/TOC offsets)
    pdfStartPage: int = 1
    chapters: list[ChapterInput]
