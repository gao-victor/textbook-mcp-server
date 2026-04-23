"""One-time script to index existing textbooks from the DB into Pinecone."""
import asyncio
from dotenv import load_dotenv

load_dotenv()

from database import AsyncSessionLocal, init_db
from models import TextbookORM, PageORM
from vector_store import ensure_index, upsert_page_chunks
from sqlalchemy import select


async def main():
    await init_db()
    await ensure_index()

    async with AsyncSessionLocal() as db:
        textbooks = (await db.execute(select(TextbookORM))).scalars().all()
        for tb in textbooks:
            pages = (
                await db.execute(
                    select(PageORM)
                    .where(PageORM.textbook_id == tb.id)
                    .order_by(PageORM.page_number)
                )
            ).scalars().all()

            pages_data = [
                {"page_number": p.page_number, "text_content": p.text_content}
                for p in pages
            ]

            print(f"Indexing '{tb.name}' (id={tb.id}, {len(pages_data)} pages)...")
            count = await upsert_page_chunks(tb.id, pages_data)
            print(f"  Done — {count} vectors upserted.")


asyncio.run(main())
