import re
from collections import defaultdict
from rag.ingestion.text_cleaner import clean_page_text, collect_word_forms

MAIN_HEADINGS = {
    'abstract', 'introduction', 'literature review', 'background',
    'method', 'methods', 'methodology', 'materials and methods',
    'results', 'findings', 'discussion', 'general discussion',
    'conclusion', 'conclusions', 'discussion and conclusions',
    'appendix', 'appendices', 'limitations', 'limitations and future directions'
}

NON_CONTENT_HEADINGS = {
    'references', 'bibliography', 'acknowledgments', 'acknowledgements',
    'funding', 'disclosure statement', 'notes on contributors', 'orcid',
    'author contributions', 'credit authorship contribution statement',
    'declaration of competing interest', 'conflicts of interest',
    'declaration of generative ai and ai-assisted technologies in the writing process'
}


def heading_key(text: str) -> str:
    text = ' '.join(clean_page_text(text).casefold().split())
    text = re.sub(r'^\d+(?:\.\d+)*(?:\s*[.|]\s*|\s+)', '', text)
    if text.replace(' ', '') in {'abstract', 'references', 'orcid'}:
        text = text.replace(' ', '')
    return text


def block_lines(block: dict) -> list[str]:
    return [text for line in block['lines']
            if (text := ''.join(span['text'] for span in line['spans'])).strip()]


def block_text(block: dict) -> str:
    return clean_page_text('\n'.join(block_lines(block)))


def known_heading_length(lines: list[str], known: set[str]) -> int:
    for n in range(min(5, len(lines)), 0, -1):
        if heading_key(' '.join(lines[:n])) in known:
            return n
    return 0


def is_styled_heading(block: dict, text: str, page: dict) -> bool:
    if not 2 <= len(text) <= 135 or not text[0].isupper():
        return False
    if text.endswith(('.', '?', '!', ';')):
        return False
    if re.match(r'^(figure|fig\.|table|sequence)\b', text, re.I):
        return False
    if block['bbox'][1] < page['height'] * 0.08 or block['bbox'][3] > page['height'] * 0.93:
        return False
    spans = [s for line in block['lines'] for s in line['spans'] if s['text'].strip()]
    return bool(spans) and all(s['flags'] & 18 or re.search(r'bold|italic', s['font'], re.I) for s in spans)


def margin_key(block: dict, page: dict) -> str | None:
    _, y0, _, y1 = block['bbox']
    if not (y1 <= page['height'] * 0.10 or y0 >= page['height'] * 0.93):
        return None
    text = ' '.join(block_text(block).casefold().split())
    if not text or len(text) > 250:
        return None
    return re.sub(r'\d+', '#', text)


def find_repeated_margins(document: dict) -> set[str]:
    occurrences = defaultdict(set)
    for page in document['pages']:
        for block in page['blocks']:
            key = margin_key(block, page)
            if key:
                occurrences[key].add(page['page_number'])
    return {key for key, pages in occurrences.items() if len(pages) >= 3}


def is_publication_block(block: dict, page: dict) -> bool:
    text = ' '.join(block_text(block).casefold().split())
    patterns = [
        r'^\d[\d\s,]*downloaded from https?://',
        r'^this is an open access article (?:under|distributed under) the terms',
        r'^open access this article is licensed',
        r'^vol\.:\(\d+\)$',
        r'^full terms & conditions of access and use',
        r'^publisher.s note springer nature',
        r'^acknowledg(?:e)?ments?\s+(?:this|the authors|we)\b',
        r'^supplementary material associated with this article can be found',
        r'^additional supporting information can be found online',
        r'^\*?\s*(?:correspondence details|corresponding author|e-mail addresses|contact|correspondence)\b.*(?:@|university)',
        r'^contents lists available at sciencedirect$',
        r'^journal homepage:',
        r'^received:\s*\d',
        r'^available online\s+\d',
        r'^©\s*\d{4}\b',
              r'^\d{1,2}\s+of\s+\d{1,3}$',
        r'^https?://doi\.org/\S+(?:\s+received\b.*)?$',
        r'^\d{1,2}\s+(?:january|february|march|april|may|june|july|august|september|october|november|december)\s+\d{4}$'
    ]
    if page['page_number'] <= 2:
        patterns.extend([
            r'^(?:edited by|reviewed by|specialty section|citation):',
            r'^original research published:',
            r'^\*?\s*[\w .,’\-]+\s+[\w.+\-]+@[\w.-]+\.[a-z]{2,}$',
            r'^\d+\s+[\w .,’\-]+ university, [^.!?]+$',
            r'^\d[\d/\-]+\s+©\s*\d{4}',
            r'^r\s+\d{4} by the society for research in child development',
        ])
    return any(re.search(pattern, text) for pattern in patterns)


def find_abstract_start(document: dict) -> tuple[int, int] | None:
    for page in document['pages'][:2]:
        for i, block in enumerate(page['blocks']):
            if known_heading_length(block_lines(block), {'abstract'}):
                return page['page_number'], i
    return None


def parse_document(document: dict) -> list[dict]:
    word_forms = collect_word_forms(document['pages'])
    repeated_margins = find_repeated_margins(document)
    abstract_start = find_abstract_start(document)
    bookmarks = defaultdict(set)
    for _, title, page_number in document['bookmarks']:
        bookmarks[page_number].add(heading_key(title))

    blocks = []
    current_section = None
    for page in document['pages']:
        known = MAIN_HEADINGS | NON_CONTENT_HEADINGS | bookmarks[page['page_number']]
        for i, block in enumerate(page['blocks']):
            if abstract_start is not None and (page['page_number'], i) < abstract_start:
                continue
            if margin_key(block, page) in repeated_margins or is_publication_block(block, page):
                continue
            lines = block_lines(block)
            if not lines:
                continue
            heading_length = known_heading_length(lines, known)
            if (not heading_length and not document['bookmarks']
                    and heading_key(current_section or '') not in NON_CONTENT_HEADINGS):
                candidate = ' '.join(lines).strip()
                if is_styled_heading(block, candidate, page) and (page['page_number'] > 1 or current_section is not None):
                    heading_length = len(lines)
            if heading_length:
                current_section = clean_page_text(' '.join(lines[:heading_length]))
                lines = lines[heading_length:]
            if heading_key(current_section or '') in NON_CONTENT_HEADINGS:
                continue
            text = clean_page_text('\n'.join(lines), word_forms)
            if text:
                blocks.append({'text': text, 'file_name': document['file_name'],
                               'page_number': page['page_number'], 'section': current_section})
    return blocks