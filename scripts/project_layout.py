"""Keep historical report generators compatible with the organized project."""
import json
import posixpath
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit, urlunsplit

MOVES = json.loads(Path(__file__).with_suffix('.json').read_text(encoding='utf8'))


def relocated(relative):
    relative = relative.replace('\\', '/')
    if relative.startswith('_publication/github/'):
        return '_publication/github/' + relocated(relative[len('_publication/github/'):])
    if relative in MOVES:
        return MOVES[relative]
    for old, new in MOVES.items():
        if old.endswith('/') and relative.startswith(old):
            return new + relative[len(old):]
    return relative


def project_path(root, relative):
    return Path(root) / relocated(relative)


def rewrite_links(text, original, destination=None):
    """Rebase Markdown links without changing their resolved project targets."""
    destination = destination or relocated(original)
    def replace(match):
        raw = match.group(1)
        url = urlsplit(raw.strip('<>'))
        if url.scheme or url.netloc or not url.path:
            return match.group(0)
        target = posixpath.normpath(posixpath.join(posixpath.dirname(original), unquote(url.path)))
        target = relocated(target)
        path = posixpath.relpath(target, posixpath.dirname(destination) or '.')
        if url.path.endswith('/'):
            path += '/'
        return '](' + urlunsplit(('', '', path, url.query, url.fragment)) + ')'
    return re.sub(r'\]\(([^)]+)\)', replace, text)


def write_report(root, relative, text, *, append=False):
    """Write at the new location and keep generated relative links valid."""
    path = project_path(root, relative)
    path.parent.mkdir(parents=True, exist_ok=True)
    content = rewrite_links(text.strip() + '\n', relative)
    if append:
        content = path.read_text(encoding='utf-8-sig') + '\n' + content
    path.write_text(content, encoding='utf8')
    return path
