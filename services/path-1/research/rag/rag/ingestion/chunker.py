from hashlib import sha256
import json
from .pdf_loader import extract_pdf
from .document_parser import parse_document

from itertools import groupby

from transformers import AutoTokenizer
from langchain_text_splitters import RecursiveCharacterTextSplitter


class Chunker:

    def __init__(
        self,
        max_tokens: int = 500,
        overlap_tokens: int = 50,
        tokenizer_name: str = "BAAI/bge-base-en-v1.5"
    ):

        self.max_tokens = max_tokens

        self.tokenizer = AutoTokenizer.from_pretrained(
            tokenizer_name
        )

        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=max_tokens,
            chunk_overlap=overlap_tokens,
            length_function=self.count_tokens,
            separators=["\n\n", "\n", ". ", " ", ""],
            keep_separator=True,
            strip_whitespace=False
        )

    def count_tokens(self, text: str) -> int:

        return len(
            self.tokenizer.encode(
                text,
                add_special_tokens=False,
                truncation=False,
                verbose=False
            )
        )

    def chunk(self, blocks: list[dict]) -> list[dict]:

        chunks = []

        for (file_name, section), group in groupby(
            blocks,
            key=lambda b: (b["file_name"], b["section"])
        ):

            section_blocks = list(group)

            text = "\n\n".join(
                block["text"]
                for block in section_blocks
            )

            # Preserve page positions
            spans = []
            offset = 0

            for block in section_blocks:

                end = offset + len(block["text"])

                spans.append((
                    offset,
                    end,
                    block["page_number"]
                ))

                offset = end + 2

            previous_start = -1
            previous_end = 0

            for part in self.splitter.split_text(text):

                part = part.strip()

                if not part:
                    continue

                token_count = self.count_tokens(part)

                if token_count > self.max_tokens:
                    raise ValueError("Chunk exceeds token limit")

                start = text.find(
                    part,
                    max(
                        0,
                        previous_start + 1,
                        previous_end - len(part) + 1
                    )
                )

                if start == -1:
                    raise ValueError("Chunk position not found")

                end = start + len(part)

                if text[previous_end:start].strip():
                    raise ValueError("Text skipped during chunking")

                pages = [
                    page for left, right, page in spans
                    if left < end and right > start
                ]

                chunks.append({
                    "text": part,
                    "file_name": file_name,
                    "section": section,
                    "page_start": min(pages),
                    "page_end": max(pages),
                    "token_count": token_count
                })

                previous_start = start
                previous_end = end

            if text[previous_end:].strip():
                raise ValueError("Remaining text was not chunked")

        return chunks

def build(skill, raw_dir, processed_dir):
    source_dir = raw_dir / skill
    output_path = processed_dir / (
        f"{skill}_chunks.json"
    )
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite existing corpus: {output_path}")

    pdf_files = sorted(source_dir.rglob("*.pdf"))

    if not pdf_files:
        raise FileNotFoundError("No PDF files found")

    for pdf_path in pdf_files:
        if pdf_path.parent.parent != source_dir or pdf_path.parent.name not in {"C1", "C2", "C3"}:
            raise ValueError(f"Unexpected component folder: {pdf_path}")

    existing_ids = set()
    if skill == "SK2":
        with (processed_dir / "SK1_chunks.json").open(encoding="utf-8") as file:
            existing_ids = {chunk["chunk_id"] for chunk in json.load(file)}

    chunker = Chunker(
        max_tokens=500,
        overlap_tokens=50
    )

    tokenizers = [
        chunker.tokenizer,
        AutoTokenizer.from_pretrained("intfloat/e5-base-v2"),
        AutoTokenizer.from_pretrained("thenlper/gte-base")
    ]

    all_chunks = []
    seen_hashes = set()

    for doc_number, pdf_path in enumerate(pdf_files, start=1):

        file_hash = sha256(pdf_path.read_bytes()).hexdigest()

        if file_hash in seen_hashes:
            raise ValueError(f"Duplicate PDF: {pdf_path}")

        seen_hashes.add(file_hash)

        document_id = f"P{doc_number:02d}"
        if skill == "SK2":
            document_id = f"SK2_{document_id}"

        component_id = pdf_path.parent.name
        skill_id = pdf_path.parent.parent.name

        document = extract_pdf(pdf_path)
        blocks = parse_document(document)
        chunks = chunker.chunk(blocks)

        if not chunks:
            raise ValueError(f"No content chunks extracted: {pdf_path}")

        for chunk_number, chunk in enumerate(chunks, start=1):

            if not chunk["text"].strip():
                raise ValueError(f"Empty chunk: {document_id}")
            if not 1 <= chunk["page_start"] <= chunk["page_end"] <= document["page_count"]:
                raise ValueError(f"Invalid page provenance: {document_id}")

            for tokenizer in tokenizers:

                token_count = len(tokenizer.encode(
                    chunk["text"],
                    add_special_tokens=True,
                    truncation=False,
                    verbose=False
                ))

                if token_count > 512:
                    raise ValueError(
                        f"{document_id}: Chunk exceeds model limit"
                    )

            all_chunks.append({
                "chunk_id": f"{document_id}_CH{chunk_number:03d}",
                "text": chunk["text"],
                "metadata": {
                    "document_id": document_id,
                    "document_name": pdf_path.name,
                    "skill_id": skill_id,
                    "component_ids": [component_id],
                    "section": chunk["section"],
                    "page_start": chunk["page_start"],
                    "page_end": chunk["page_end"],
                    "token_count": chunk["token_count"]
                }
            })

        print(f"{document_id} | {component_id} | {len(chunks)} chunks")

    chunk_ids = [chunk["chunk_id"] for chunk in all_chunks]
    if len(set(chunk_ids)) != len(chunk_ids) or existing_ids.intersection(chunk_ids):
        raise ValueError("Duplicate chunk IDs or collision with the existing SK1 corpus")

    processed_dir.mkdir(parents=True, exist_ok=True)

    with output_path.open("x", encoding="utf-8") as file:
        json.dump(all_chunks, file, ensure_ascii=False, indent=2)

    print(f"\nTotal documents: {len(pdf_files)}")
    print(f"Total chunks: {len(all_chunks)}")
    print(f"Saved to: {output_path}")


