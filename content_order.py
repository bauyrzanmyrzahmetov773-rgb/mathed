"""Natural numeric ordering shared by catalogues and previous/next navigation."""
import re


def title_order(title, identity=0):
    text = str(title or '').strip().casefold()
    match = re.search(r'(\d+(?:\.\d+)*)\s*(?:[-–—]\s*)?(?:ші|шы)?\s*(?:[-–—]\s*)?(?:сабақ|дәріс|тақырып|тест|нұсқа|слайд)\b', text)
    if not match:
        match = re.match(r'(?:сабақ|дәріс|тақырып|тест|нұсқа|слайд)\s*[№#:]?\s*(\d+(?:\.\d+)*)', text)
    if not match:
        match = re.match(r'\s*(\d+(?:\.\d+)*)', text)
    return (0, tuple(map(int, match.group(1).split('.'))), text, identity) if match else (1, (), text, identity)


def content_order(item):
    return title_order(item.title, item.id)
