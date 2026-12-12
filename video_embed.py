"""Normalize supported YouTube links without accepting arbitrary embed hosts."""
import re
from urllib.parse import urlparse, parse_qs


def youtube_embed(value):
    try:
        parsed = urlparse((value or '').strip())
        if parsed.scheme not in ('http', 'https') or parsed.username or parsed.password:
            return None
        host = (parsed.hostname or '').lower()
        parts = parsed.path.strip('/').split('/')
        if host == 'youtu.be' and len(parts) == 1:
            video = parts[0]
        elif host in ('youtube.com', 'www.youtube.com', 'm.youtube.com',
                      'youtube-nocookie.com', 'www.youtube-nocookie.com'):
            if parsed.path.rstrip('/') == '/watch' and 'nocookie' not in host:
                video = parse_qs(parsed.query).get('v', [''])[0]
            elif len(parts) == 2 and parts[0] in ('embed', 'shorts', 'live'):
                video = parts[1]
            else:
                return None
        else:
            return None
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', video):
            return 'https://www.youtube-nocookie.com/embed/' + video
    except (ValueError, TypeError):
        pass
    return None
