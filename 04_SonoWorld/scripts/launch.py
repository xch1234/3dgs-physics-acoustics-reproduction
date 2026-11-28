"""Start the local demo, or reuse an already running instance."""
import argparse
from functools import partial
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import threading
import urllib.error
import urllib.request
import webbrowser
from serve import Handler, ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8767)
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--page', choices=['index.html', 'fall.html', 'fall-stage.html'], default='index.html')
    args = parser.parse_args()
    url = f'http://127.0.0.1:{args.port}/'
    page_url = url if args.page == 'index.html' else url + args.page
    existing = False
    try:
        with urllib.request.urlopen(url + 'health', timeout=2) as response:
            data = json.load(response)
            existing = data.get('app') == 'sonoworld-local-fountain' and data.get('ready')
    except (OSError, ValueError):
        pass
    if existing:
        print(f'Already running: {url}', flush=True)
        if not args.no_browser:
            webbrowser.open(page_url)
        return
    if not (ROOT / 'app' / args.page).exists():
        raise SystemExit(f'Missing app/{args.page}. See README.md for asset preparation.')
    try:
        server = ThreadingHTTPServer(('127.0.0.1', args.port), partial(Handler, directory=str(ROOT / 'app')))
    except OSError as error:
        raise SystemExit(f'Cannot start {url}: {error}. Use --port with another free port.')
    print(f'SonoWorld: {page_url}\nKeep this window open. Press Ctrl+C to stop.', flush=True)
    if not args.no_browser:
        timer = threading.Timer(0.5, webbrowser.open, args=(page_url,))
        timer.daemon = True
        timer.start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
