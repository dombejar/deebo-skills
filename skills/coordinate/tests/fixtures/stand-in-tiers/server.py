"""The stand-in server: serves site/ on a local port. Made-up data only."""
import functools
import http.server
from pathlib import Path

if __name__ == "__main__":
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(Path(__file__).parent / "site"))
    http.server.ThreadingHTTPServer(("127.0.0.1", 8765), handler).serve_forever()
