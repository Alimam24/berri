import re
import unicodedata


def normalize_unicode(text: str) -> str:
    text = unicodedata.normalize('NFC', text)
    text = text.translate(str.maketrans({'\u00a0': ' ', '\u202f': ' ', '\u200b': ''}))
    return re.sub(r'[\ufb00-\ufb06]', lambda m: unicodedata.normalize('NFKC', m.group()), text)


def normalize_hyphens(text: str) -> str:
    return text.replace('\u2010', '-')


def fix_hyphenated_words(text: str, word_forms: set[str] | None = None) -> str:
    # A soft hyphen is a discretionary line-break marker.
    text = re.sub(r'(?<=\w)\u00ad[ \t]*(?:\r?\n[ \t]*)?(?=\w)', '', text)
    text = text.replace('\u00ad', '')
    if word_forms is None:
        return text

    def repair(match):
        left, right = match.groups()
        joined = left + right
        hyphenated = left + '-' + right
        if joined.casefold() in word_forms and hyphenated.casefold() not in word_forms:
            return joined
        if hyphenated.casefold() in word_forms:
            return hyphenated
        return match.group()  # ambiguous: preserve source

    return re.sub(r'\b([A-Za-z]+)-[ \t]*\r?\n[ \t]*([A-Za-z]+)\b', repair, text)


def collect_word_forms(pages: list[dict]) -> set[str]:
    forms = set()
    for page in pages:
        text = fix_hyphenated_words(normalize_hyphens(normalize_unicode(page['text'])))
        forms.update(re.findall(r'(?<![A-Za-z-])[A-Za-z]+(?:-[A-Za-z]+)*(?![A-Za-z-])', text.casefold()))
    return forms


def normalize_whitespace(text: str) -> str:
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r' *\n *', '\n', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def clean_page_text(text: str, word_forms: set[str] | None = None) -> str:
    text = normalize_unicode(text)
    text = normalize_hyphens(text)
    text = fix_hyphenated_words(text, word_forms)
    return normalize_whitespace(text)


def clean_pages(pages: list[dict]) -> list[dict]:
    word_forms = collect_word_forms(pages)
    return [{**page, 'text': clean_page_text(page['text'], word_forms)} for page in pages]
