import uuid
import fitz  # PyMuPDF
from storage import save_image


async def process_pdf_pages(
    pdf_bytes: bytes,
    pdf_start_page: int,
    page_count: int,
    textbook_id: int,
) -> list[dict]:
    """
    Extract content from PDF pages and return structured page data.

    Maps textbook page numbers to PDF pages using the pdfStartPage offset:
        pdf_page_index = (pdf_start_page - 1) + (textbook_page_number - 1)

    Args:
        pdf_bytes:      Raw bytes of the uploaded PDF.
        pdf_start_page: 1-indexed PDF page that corresponds to textbook page 1.
        page_count:     Number of textbook pages to extract.
        textbook_id:    Used to namespace stored image filenames.

    Returns:
        List of dicts: {page_number, text_content, page_image_url, embedded_image_urls}
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages_data = []

    pdf_start_idx = pdf_start_page - 1  # convert to 0-indexed

    for textbook_page_num in range(1, page_count + 1):
        pdf_page_idx = pdf_start_idx + (textbook_page_num - 1)

        if pdf_page_idx >= len(doc):
            break

        page = doc[pdf_page_idx]

        # ── Text extraction ──────────────────────────────────────────────────
        text_content = page.get_text("text").strip()

        # ── Full-page render (2× zoom for legibility) ────────────────────────
        mat = fitz.Matrix(2, 2)
        pix = page.get_pixmap(matrix=mat)
        page_image_bytes = pix.tobytes("png")
        page_image_filename = (
            f"tb{textbook_id}_p{textbook_page_num}_{uuid.uuid4().hex[:8]}.png"
        )
        page_image_url = await save_image(page_image_bytes, page_image_filename)

        # ── Embedded image extraction ────────────────────────────────────────
        embedded_image_urls: list[str] = []
        for img_idx, img_ref in enumerate(page.get_images()):
            xref = img_ref[0]
            try:
                base_image = doc.extract_image(xref)
                img_bytes = base_image["image"]
                img_ext = base_image.get("ext", "png")
                img_filename = (
                    f"tb{textbook_id}_p{textbook_page_num}_img{img_idx}"
                    f"_{uuid.uuid4().hex[:8]}.{img_ext}"
                )
                url = await save_image(img_bytes, img_filename, f"image/{img_ext}")
                embedded_image_urls.append(url)
            except Exception:
                continue

        pages_data.append(
            {
                "page_number": textbook_page_num,
                "text_content": text_content,
                "page_image_url": page_image_url,
                "embedded_image_urls": embedded_image_urls,
            }
        )

    doc.close()
    return pages_data
