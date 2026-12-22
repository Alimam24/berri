from pathlib import Path
import pymupdf


def extract_pdf(pdf_path: str | Path) -> dict:

    pdf_path = Path(pdf_path)

    if not pdf_path.is_file():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    if pdf_path.suffix.lower() != ".pdf":
        raise ValueError(f"Expected a PDF file: {pdf_path}")

    pages = []

    with pymupdf.open(pdf_path) as document:

        if document.needs_pass:
            raise ValueError(f"Encrypted PDF: {pdf_path}")

        metadata = document.metadata
        bookmarks = document.get_toc()

        for page_number, page in enumerate(document, start=1):

            text = page.get_text("text", sort=False)

            layout = page.get_text(
                "dict",
                flags=(
                    pymupdf.TEXTFLAGS_DICT
                    & ~pymupdf.TEXT_PRESERVE_IMAGES
                ),
                sort=False
            )

            pages.append({
                "page_number": page_number,
                "width": layout["width"],
                "height": layout["height"],
                "rotation": page.rotation,
                "text": text,
                "blocks": [
                    block for block in layout["blocks"]
                    if block["type"] == 0
                ]
            })

        return {
            "file_name": pdf_path.name,
            "page_count": len(document),
            "metadata": metadata,
            "bookmarks": bookmarks,
            "pages": pages
        }