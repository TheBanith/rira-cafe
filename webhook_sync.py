#!/usr/bin/env python3
# Webhook hook: VPS calls POST http://127.0.0.1:8765/sync after a price change.
# Runs sync_prices.py (fetches router API, rewrites menu-data.js, wrangler deploys).
import http.server, subprocess, sys, os, threading

SYNC_SCRIPT = r"G:\cafe-rira\sync_prices.py"
PORT = 8765

class Handler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/sync":
            self.send_response(404); self.end_headers(); return
        # Run sync in a thread so the HTTP response returns immediately;
        # the VPS doesn't need to wait for wrangler deploy to finish.
        def run():
            r = subprocess.run(
                [sys.executable, SYNC_SCRIPT],
                capture_output=True, text=True, timeout=900
            )
            print(f"[sync] exit={r.returncode}")
            print(r.stdout)
            if r.stderr:
                print(r.stderr)
        threading.Thread(target=run, daemon=True).start()
        self.send_response(202)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"sync queued\n")

    def log_message(self, fmt, *args):
        pass  # silence access logs

if __name__ == "__main__":
    http.server.HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
