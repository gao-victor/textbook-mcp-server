import os
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from database import AsyncSessionLocal
from models import (
    TextbookORM,
    ChapterORM,
    SubchapterORM,
    PageORM,
    TextbookInfo,
    Chapter,
    SubChapter,
    PageObject,
    PageContent,
    ContentChunk,
    FindContentResult,
)

from vector_store import query_content

_CLOUD_RUN_HOST = os.getenv("CLOUD_RUN_HOST", "")
_BASE_URL = os.getenv("BASE_URL", "http://localhost:8080")

# Allow localhost (dev) + the Cloud Run hostname (prod).
# DNS rebinding is irrelevant here: this is an API-only server accessed by MCP clients,
# not a browser app, and Cloud Run already terminates TLS via Google's infra.
_allowed_hosts = ["127.0.0.1:*", "localhost:*", "[::1]:*"]
if _CLOUD_RUN_HOST:
    _allowed_hosts.append(_CLOUD_RUN_HOST)


class _APIKeyVerifier(TokenVerifier):
    """Validates a static pre-shared API key supplied as a Bearer token."""

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    async def verify_token(self, token: str) -> AccessToken | None:
        if token != self._api_key:
            return None
        return AccessToken(token=token, client_id="api-client", scopes=["read"])


_api_key = os.getenv("MCP_API_KEY", "")
_auth_settings: AuthSettings | None = None
_token_verifier: _APIKeyVerifier | None = None

if _api_key:
    _auth_settings = AuthSettings(
        issuer_url=_BASE_URL,  # type: ignore[arg-type]
        resource_server_url=_BASE_URL,  # type: ignore[arg-type]
        required_scopes=["read"],
    )
    _token_verifier = _APIKeyVerifier(_api_key)

mcp = FastMCP(
    "Textbook MCP Server",
    stateless_http=True,  # no session state; safe for Cloud Run horizontal scaling
    streamable_http_path="/",  # route lives at "/" inside the sub-app, so full path = /mcp
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=bool(_CLOUD_RUN_HOST),
        allowed_hosts=_allowed_hosts,
    ),
    auth=_auth_settings,
    token_verifier=_token_verifier,
    instructions=(
        "This server provides structured access to educational textbooks for AI tutors.\n\n"
        "Typical workflow:\n"
        "1. Call list_textbooks to discover available books.\n"
        "2. Call get_table_of_contents(textbook_id) to understand chapter/subchapter structure "
        "and page ranges.\n"
        "3. Retrieve pages via get_pages_by_subchapter (returns the full subchapter) or "
        "get_pages_directly (specific page range, max 10 pages per call).\n\n"
        "Each page object contains extracted text AND a rendered PNG image URL so vision-capable "
        "models can inspect diagrams and figures."
    ),
)


@mcp.tool()
async def list_textbooks() -> list[TextbookInfo]:
    """List all available textbooks with their metadata."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(TextbookORM))
        textbooks = result.scalars().all()
        return [
            TextbookInfo(
                id=t.id,
                name=t.name,
                author=t.author,
                description=t.description,
                pageCount=t.page_count,
                numOfChapters=t.num_of_chapters,
            )
            for t in textbooks
        ]


@mcp.tool()
async def get_table_of_contents(textbook_id: int) -> list[Chapter]:
    """
    Get the full table of contents for a textbook.

    Args:
        textbook_id: The unique integer ID of the textbook.

    Returns:
        Ordered list of chapters, each containing its subchapters and their page ranges.
    """
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(ChapterORM)
            .where(ChapterORM.textbook_id == textbook_id)
            .options(selectinload(ChapterORM.subchapters))
            .order_by(ChapterORM.chapter_number)
        )
        chapters = result.scalars().all()

        if not chapters:
            tb = await db.get(TextbookORM, textbook_id)
            if tb is None:
                raise ValueError(f"Textbook with ID {textbook_id} not found.")

        return [
            Chapter(
                name=ch.name,
                chapterNumber=ch.chapter_number,
                subChapters=[
                    SubChapter(
                        name=sub.name,
                        subchapterNumber=sub.subchapter_number,
                        pageStartNumber=sub.page_start_number,
                        pageEndNumber=sub.page_end_number,
                    )
                    for sub in sorted(ch.subchapters, key=lambda s: s.subchapter_number)
                ],
            )
            for ch in chapters
        ]


@mcp.tool()
async def get_pages_by_subchapter(
    textbook_id: int,
    chapter_number: int,
    subchapter_number: int,
) -> list[PageObject]:
    """
    Retrieve all pages for a specific subchapter.

    Args:
        textbook_id:        The unique integer ID of the textbook.
        chapter_number:     The chapter number (as listed in the table of contents).
        subchapter_number:  The subchapter number within the chapter.

    Returns:
        Ordered list of page objects covering [subchapter.pageStartNumber, subchapter.pageEndNumber].
        Each page includes extracted text, a full-page image URL, and embedded image URLs.
    """
    async with AsyncSessionLocal() as db:
        chapter_result = await db.execute(
            select(ChapterORM).where(
                ChapterORM.textbook_id == textbook_id,
                ChapterORM.chapter_number == chapter_number,
            )
        )
        chapter = chapter_result.scalar_one_or_none()
        if chapter is None:
            raise ValueError(
                f"Chapter {chapter_number} not found in textbook {textbook_id}."
            )

        sub_result = await db.execute(
            select(SubchapterORM).where(
                SubchapterORM.chapter_id == chapter.id,
                SubchapterORM.subchapter_number == subchapter_number,
            )
        )
        subchapter = sub_result.scalar_one_or_none()
        if subchapter is None:
            raise ValueError(
                f"Subchapter {subchapter_number} not found in chapter {chapter_number}."
            )

        pages_result = await db.execute(
            select(PageORM)
            .where(
                PageORM.textbook_id == textbook_id,
                PageORM.page_number >= subchapter.page_start_number,
                PageORM.page_number <= subchapter.page_end_number,
            )
            .order_by(PageORM.page_number)
        )
        pages = pages_result.scalars().all()

        return [_to_page_object(p) for p in pages]


@mcp.tool()
async def get_pages_directly(
    textbook_id: int,
    page_start_number: int,
    page_end_number: int,
) -> list[PageObject]:
    """
    Retrieve pages by direct page range. Maximum 10 pages per request.

    Args:
        textbook_id:       The unique integer ID of the textbook.
        page_start_number: Starting textbook page number (inclusive).
        page_end_number:   Ending textbook page number (inclusive).

    Returns:
        Ordered list of page objects for the requested range.
        Each page includes extracted text, a full-page image URL, and embedded image URLs.
    """
    if page_end_number < page_start_number:
        raise ValueError("page_end_number must be >= page_start_number.")
    if page_end_number - page_start_number + 1 > 10:
        raise ValueError(
            "Cannot retrieve more than 10 pages at a time. "
            "Narrow your page range or use get_pages_by_subchapter."
        )

    async with AsyncSessionLocal() as db:
        pages_result = await db.execute(
            select(PageORM)
            .where(
                PageORM.textbook_id == textbook_id,
                PageORM.page_number >= page_start_number,
                PageORM.page_number <= page_end_number,
            )
            .order_by(PageORM.page_number)
        )
        pages = pages_result.scalars().all()

        if not pages:
            tb = await db.get(TextbookORM, textbook_id)
            if tb is None:
                raise ValueError(f"Textbook with ID {textbook_id} not found.")

        return [_to_page_object(p) for p in pages]


@mcp.tool()
async def find_content(
    textbook_id: int,
    query: str,
    top_k: int = 5,
) -> FindContentResult:
    """
    Semantically search a textbook for content relevant to a question or topic.

    Use this when you need to locate specific explanations, theorems, examples,
    or definitions without knowing the exact chapter or page.  Returns the most
    relevant text passages and the textbook page numbers where they appear, so
    you can follow up with get_pages_directly to read the full page.

    Args:
        textbook_id: The unique integer ID of the textbook (from list_textbooks).
        query:       The question, topic, or concept to search for
                     (e.g. "how to apply the chain rule to composite functions").
        top_k:       Number of passages to return (1–10, default 5).

    Returns:
        Up to top_k passages ranked by relevance, each with the textbook page number.
    """
    if not 1 <= top_k <= 10:
        raise ValueError("top_k must be between 1 and 10.")

    matches = await query_content(textbook_id=textbook_id, query=query, top_k=top_k)

    return FindContentResult(
        textbookId=textbook_id,
        results=[
            ContentChunk(
                pageNumber=m["page_number"],
                snippet=m["chunk_text"],
            )
            for m in matches
        ],
    )


def _to_page_object(p: PageORM) -> PageObject:
    return PageObject(
        pageNumber=p.page_number,
        content=PageContent(
            text=p.text_content or "",
            pageImageUrl=p.page_image_url,
            embeddedImageUrls=p.embedded_image_urls or [],
        ),
    )
