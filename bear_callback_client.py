"""Bear x-callback-url client and its temporary localhost callback page."""

from __future__ import annotations

import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import NewType
from urllib.parse import parse_qs, quote, urlparse

BearNoteId = NewType("BearNoteId", str)
BearCallbackResult = dict[str, str]


def render_bear_callback_html() -> str:
    """Render the callback page that closes after Bear redirects to localhost."""
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Bear callback</title>
  <script>
    window.open("", "_self");
    window.close();
    setTimeout(function () {
      document.body.textContent = "Bear callback complete. You can close this tab.";
      location.replace("about:blank");
    }, 80);
  </script>
</head>
<body></body>
</html>
"""


class BearCallbackClient:
    """Create, read, and replace Bear notes through macOS x-callback-url requests."""

    def __init__(self, opener=subprocess.run):
        self._opener = opener

    def call_bear_callback(
        self, url: str, *, timeout_seconds: int = 8
    ) -> BearCallbackResult | None:
        """Open a Bear callback URL and wait up to timeout_seconds for success parameters."""
        result: BearCallbackResult = {}
        callback_html = render_bear_callback_html()

        class BearCallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                params = parse_qs(urlparse(self.path).query)
                result.update({key: values[0] for key, values in params.items()})
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(callback_html.encode("utf-8"))
                threading.Thread(target=self.server.shutdown, daemon=True).start()

            def log_message(self, *args) -> None:
                pass

        try:
            server = HTTPServer(("localhost", 0), BearCallbackHandler)
            port = server.server_address[1]
            server_thread = threading.Thread(target=server.serve_forever, daemon=True)
            server_thread.start()
            self._opener(
                ["open", f"{url}&x-success={quote(f'http://localhost:{port}/')}"],
                check=True,
            )
            server_thread.join(timeout=timeout_seconds)
            server.shutdown()
            server.server_close()
            return result or None
        except Exception as exc:
            print(f"Bear callback failed: {exc}", file=sys.stderr)
            return None

    def create_bear_note(
        self, *, title: str, text: str, tags: str
    ) -> BearCallbackResult | None:
        """Create a Bear note and return callback parameters containing its identifier."""
        return self.call_bear_callback(
            "bear://x-callback-url/create"
            f"?title={quote(title)}"
            f"&text={quote(text)}"
            f"&tags={quote(tags)}"
        )

    def open_bear_note(self, note_id: BearNoteId) -> BearCallbackResult | None:
        """Open a Bear note without showing its window and return its callback fields."""
        return self.call_bear_callback(
            f"bear://x-callback-url/open-note?id={quote(note_id)}&show_window=no"
        )

    def replace_bear_note_text(self, note_id: BearNoteId, *, text: str) -> None:
        """Replace all text in the Bear note identified by note_id."""
        self._opener(
            [
                "open",
                "bear://x-callback-url/add-text"
                f"?id={quote(note_id)}"
                f"&text={quote(text)}"
                "&mode=replace_all",
            ],
            check=True,
        )
