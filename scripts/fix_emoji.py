"""Fix emoji/unicode in scrape_gem_live_slow.py for Windows cp1252 terminals."""
import pathlib

f = pathlib.Path('scripts/scrape_gem_live_slow.py')
text = f.read_text(encoding='utf-8')

# Map every non-ASCII character we've used to a safe ASCII replacement
replacements = {
    '\U0001f50d': '[SEARCH]',
    '\U0001f3af': '[API-HIT]',
    '\u2705': '[OK]',
    '\u274c': '[FAIL]',
    '\u26a0': '[WARN]',
    '\u2139': '[INFO]',
    '\u2714': '[+]',
    '\U0001f4be': '[SAVE]',
    '\u23f3': '[WAIT]',
    '\U0001f4e1': '[NET]',
    '\U0001f4cb': '[LIST]',
    '\U0001f680': '[START]',
    '\u2014': '--',          # em dash
    '\u2013': '-',           # en dash
    '\u2192': '->',          # right arrow
    '\u2190': '<-',          # left arrow
    '\u2018': "'",           # left single quote
    '\u2019': "'",           # right single quote
    '\u201c': '"',           # left double quote
    '\u201d': '"',           # right double quote
}

for old, new in replacements.items():
    text = text.replace(old, new)

f.write_text(text, encoding='utf-8')

# Verify no problematic chars remain
problem_chars = []
for i, ch in enumerate(text):
    try:
        ch.encode('cp1252')
    except (UnicodeEncodeError, UnicodeDecodeError):
        problem_chars.append((i, repr(ch)))

if problem_chars:
    print(f"Still {len(problem_chars)} non-cp1252 chars remaining:")
    for pos, ch in problem_chars[:10]:
        print(f"  pos {pos}: {ch} context: {repr(text[max(0,pos-10):pos+10])}")
else:
    print("SUCCESS: All characters are now cp1252-safe!")
    print(f"File size: {len(text)} chars, {len(text.splitlines())} lines")
