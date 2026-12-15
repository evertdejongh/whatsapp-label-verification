"""
Cleans up spec titles transcribed from the blue title block on page 1 of
each spec-sheet PDF (see extract_title_block.py).

The OCR step returns one string per *printed line*, and those lines used to
be joined with " | " as-is. That breaks in three ways:

  1. A name that wraps onto two lines becomes two segments:
       "KINGDOM OF | SAUDI ARABIA | 4.5 kg"  ->  "KINGDOM OF SAUDI ARABIA | 4.5 kg"
       "EDEKA | NETTO | 10x500g ..."         ->  "EDEKA NETTO | 10x500g ..."
  2. Two lines merged into one lose their separator:
       "KINGDOM OF SAUDI ARABIA 4.5 kg"      ->  "KINGDOM OF SAUDI ARABIA | 4.5 kg"
  3. Umlauts come back as look-alikes or in the wrong case:
       "Herzstűcke" -> "Herzstücke",  "GUT & GüNSTIG" -> "GUT & GÜNSTIG"

normalize_title() is idempotent, so it is safe to run over titles that are
already clean.
"""
import re
import unicodedata

# Hungarian double-acute look-alikes never occur in these (German/English)
# spec titles; the OCR returns them in place of the German umlauts.
LOOKALIKE_CHARS = str.maketrans({
    'ű': 'ü', 'Ű': 'Ü',
    'ő': 'ö', 'Ő': 'Ö',
    'ǖ': 'ü', 'ǘ': 'ü', 'ǚ': 'ü', 'ǜ': 'ü',
})

# A segment ending in one of these words is the first half of a wrapped name.
DANGLING_WORDS = {'OF', 'FOR', 'AND', '&', 'DE', 'DU', 'DES', 'LA', 'THE', 'VAN', 'VON'}

# A pack size ("4.5 kg", "10x500g", "6 x 1.36 kg", "11 x 400 g") always starts
# its own segment.
PACK_SIZE_RE = re.compile(
    r'(?P<before>[^\s|/])\s+'
    r'(?P<size>\d+(?:[.,]\d+)?\s*(?:x\s*\d+(?:[.,]\d+)?\s*)?(?:kg|g)\b)',
    re.IGNORECASE,
)

SINGLE_CAPS_WORD_RE = re.compile(r'^[A-ZÄÖÜ]{2,}$')


def _fix_word_case(word):
    """GüNSTIG -> GÜNSTIG: an all-caps word with a stray lowercase letter."""
    letters = [c for c in word if c.isalpha()]
    if len(letters) < 3:
        return word
    lower = [c for c in letters if c.islower()]
    if len(lower) == 1 and len(letters) - len(lower) >= 2:
        return word.upper()
    return word


def _fix_chars(text):
    text = unicodedata.normalize('NFC', text).translate(LOOKALIKE_CHARS)
    return ' '.join(_fix_word_case(w) for w in text.split())


def _split_pack_sizes(segment):
    def repl(m):
        # "11 x 500 g": don't split between "x" and the unit weight.
        prev_word = segment[:m.end('before')].split()[-1]
        if prev_word.lower() == 'x' or prev_word[-1].isdigit():
            return m.group(0)
        return f"{m.group('before')} | {m.group('size')}"
    return [p.strip() for p in PACK_SIZE_RE.sub(repl, segment).split('|')]


def _merge_wrapped(segments):
    merged = []
    for seg in segments:
        if merged:
            prev = merged[-1]
            prev_last = prev.split()[-1].upper()
            wrapped_name = prev_last in DANGLING_WORDS
            two_banner_words = (
                len(merged) == 1
                and SINGLE_CAPS_WORD_RE.match(prev)
                and SINGLE_CAPS_WORD_RE.match(seg)
            )
            if wrapped_name or two_banner_words:
                merged[-1] = f'{prev} {seg}'
                continue
        merged.append(seg)
    return merged


def normalize_segments(lines):
    """Turns OCR'd title-block lines into clean " | "-ready segments."""
    segments = []
    for line in lines:
        for part in str(line).split('|'):
            part = _fix_chars(part).strip().rstrip(':').strip()
            if part:
                segments.extend(s for s in _split_pack_sizes(part) if s)
    return _merge_wrapped(segments)


def normalize_title(title):
    """Cleans an already-joined " | " title (e.g. an existing description)."""
    return ' | '.join(normalize_segments([title]))
