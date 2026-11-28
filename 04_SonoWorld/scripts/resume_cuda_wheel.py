"""Resume a public PyTorch wheel via official CDN ranges; verify index SHA256."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path
import hashlib
import json
import shutil
import time
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
NAME = 'torch-2.11.0+cu128-cp312-cp312-win_amd64.whl'
INDEX = 'https://download.pytorch.org/whl/cu128/torch/'
URL = 'https://download.pytorch.org/whl/cu128/' + urllib.parse.quote(NAME)
TOTAL = 2753189216


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.links.extend(v for k, v in attrs if k == 'href')


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('partial', type=Path)
    args = parser.parse_args()
    destination = ROOT / '.tools/downloads' / NAME
    destination.parent.mkdir(parents=True, exist_ok=True)
    links = Links()
    with urllib.request.urlopen(INDEX, timeout=30) as response:
        links.feed(response.read().decode())
    matching = [link for link in links.links if urllib.parse.unquote(urllib.parse.urlparse(link).path).endswith('/' + NAME)]
    assert len(matching) == 1, matching
    expected = urllib.parse.parse_qs(urllib.parse.urlparse(matching[0]).fragment)['sha256'][0]
    if not destination.exists():
        shutil.copyfile(args.partial, destination)
    start = destination.stat().st_size
    assert 0 < start <= TOTAL
    print(f'Resuming {start:,} / {TOTAL:,} bytes from official CDN.', flush=True)
    started = time.monotonic()
    chunk_size = 8 * 1024 * 1024
    chunks = [(offset, min(offset + chunk_size, TOTAL) - 1) for offset in range(start, TOTAL, chunk_size)]
    def fetch(bounds):
        lo, hi = bounds
        for attempt in range(4):
            try:
                request = urllib.request.Request(URL, headers={'Range': f'bytes={lo}-{hi}'})
                with urllib.request.urlopen(request, timeout=30) as response:
                    assert response.status == 206
                    assert response.headers['Content-Range'] == f'bytes {lo}-{hi}/{TOTAL}'
                    payload = response.read(hi - lo + 2)
                if len(payload) != hi - lo + 1:
                    raise IOError(f'Truncated range {lo}: {len(payload)} bytes')
                with destination.open('r+b') as stream:
                    stream.seek(lo)
                    stream.write(payload)
                return len(payload)
            except Exception:
                if attempt == 3:
                    raise
        raise AssertionError('Unreachable')
    done = start
    with ThreadPoolExecutor(max_workers=4) as pool:
        for future in as_completed([pool.submit(fetch, chunk) for chunk in chunks]):
            done += future.result()
            print(f'Complete ranges: {done/TOTAL:.1%}', flush=True)
    digest = hashlib.sha256()
    with destination.open('rb') as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            digest.update(chunk)
    actual = digest.hexdigest()
    report = {'url': URL, 'index': INDEX, 'bytes': destination.stat().st_size,
              'expected_sha256': expected, 'actual_sha256': actual,
              'verified': expected == actual and destination.stat().st_size == TOTAL,
              'resumed_from_bytes': start, 'seconds': time.monotonic() - started}
    (ROOT / 'evidence/cuda-wheel-download.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    print(json.dumps(report, indent=2), flush=True)
    assert report['verified'], 'Do not install an unverified wheel.'


if __name__ == '__main__':
    main()
