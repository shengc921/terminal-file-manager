"""Web tabs, with a small web server on this computer instead of the internet."""

import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import web_page
from helper import AppTest
from web_tab import to_url


class Addresses(unittest.TestCase):
    def test_what_is_typed(self):
        for typed, opens in {
                "cyberchef": "https://gchq.github.io/CyberChef/",
                "example.com": "https://example.com",
                "localhost:8000": "http://localhost:8000",
                "what is rot13": "https://www.google.com/search?q=what+is+rot13"}.items():
            self.assertEqual(to_url(typed), opens)


class Pages(BaseHTTPRequestHandler):
    def do_GET(self):                             # pylint: disable=invalid-name
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(f"<title>page {self.path}</title>".encode())

    def log_message(self, *_args):                # pylint: disable=arguments-differ
        pass


class WebTabs(AppTest):
    def setUp(self):
        super().setUp()
        self.root.deiconify()
        server = ThreadingHTTPServer(("127.0.0.1", 0), Pages)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.address = f"127.0.0.1:{server.server_port}"

    def title(self):
        return self.app.result_tabs[-1]["button"].label.cget("text")

    def test_open_go_and_back(self):
        self.run_command(f"web {self.address}/one")
        self.wait_for(lambda: self.title() == "page /one", "the page")
        page = self.app.result_tabs[-1]["frame"].page
        page.go(f"http://{self.address}/two")
        self.wait_for(lambda: self.title() == "page /two", "the second page")
        page.back()
        self.wait_for(lambda: self.title() == "page /one", "the first page again")

    def test_says_so_when_the_loader_is_missing(self):
        loader, environment = web_page.LOADER, web_page.WebPage._environment
        web_page.LOADER, web_page.WebPage._environment = loader.with_name("no.dll"), None
        try:
            self.assertIn("no.dll", self.app.open_web("about:blank"))
        finally:
            web_page.LOADER, web_page.WebPage._environment = loader, environment


if __name__ == "__main__":
    unittest.main()
