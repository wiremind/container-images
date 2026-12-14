"""Tests of blocklist.py. No test reaches the Internet: fetch is faked, or served by a local HTTP server."""

import http.server
import io
import ipaddress
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import blocklist

PLAIN = "\n".join(f"10.{i}.{j}.0/24" for i in range(4) for j in range(0, 256, 2)).encode()
PLAIN_URLS = [feed.url for feed in blocklist.FEEDS if feed.parse is blocklist.parse_plain]
ISC_URL = next(feed.url for feed in blocklist.FEEDS if feed.name == "isc-sans")
FEODO_URL = next(feed.url for feed in blocklist.FEEDS if feed.name == "feodotracker")


def merged(networks: blocklist.Networks) -> list[str]:
    return [str(n) for n in ipaddress.collapse_addresses(networks)]


def answers(**overrides: bytes | Exception) -> dict[str, bytes | Exception]:
    """What every feed of a healthy run answers, with some of them replaced."""
    urls: dict[str, bytes | Exception] = dict.fromkeys(PLAIN_URLS, PLAIN)
    urls |= {ISC_URL: b"192.0.2.0\t192.0.2.255\t24\n", FEODO_URL: b'[{"ip_address":"198.51.100.7"}]'}
    return urls | overrides


def fake_fetch(urls: dict[str, bytes | Exception]) -> mock._patch:
    def fetch(url: str) -> bytes:
        answer = urls[url]
        if isinstance(answer, Exception):
            raise answer
        return answer

    return mock.patch.object(blocklist, "fetch", fetch)


class Feeds(unittest.TestCase):
    def test_the_list_of_feeds(self) -> None:
        self.assertEqual(len(blocklist.FEEDS), 11)
        self.assertEqual(len({feed.url for feed in blocklist.FEEDS}), 11)
        self.assertEqual(len({feed.name for feed in blocklist.FEEDS}), 11)
        for feed in blocklist.FEEDS:
            self.assertTrue(feed.url.startswith("https://"), feed.url)


class ParsePlain(unittest.TestCase):
    def test_comments_counts_ipv6_and_junk(self) -> None:
        text = "# c\n; c\n1.2.3.4 # c\n192.0.2.7\t12\n2001:db8::/32\nnot-an-ip\n1.2.3\n\n"
        self.assertEqual(merged(blocklist.parse_plain(text)), ["1.2.3.4/32", "192.0.2.7/32"])

    def test_host_bits_are_masked(self) -> None:
        self.assertEqual(merged(blocklist.parse_plain("10.0.0.77/24")), ["10.0.0.0/24"])

    def test_windows_line_endings(self) -> None:
        self.assertEqual(merged(blocklist.parse_plain("1.2.3.4\r\n5.6.7.8\r\n")), ["1.2.3.4/32", "5.6.7.8/32"])

    def test_merge(self) -> None:
        # A merged list wider than its entries would block addresses no feed listed.
        cases = {
            "10.0.0.0\n10.0.0.1": ["10.0.0.0/31"],
            "10.0.0.1\n10.0.0.2": ["10.0.0.1/32", "10.0.0.2/32"],
            "10.0.0.0/8\n10.1.2.3\n10.9.0.0/16": ["10.0.0.0/8"],
            "10.0.0.128/25\n10.0.0.0/25": ["10.0.0.0/24"],
            "1.1.1.1\n1.1.1.1": ["1.1.1.1/32"],
            "1.1.1.1\n1.1.1.3": ["1.1.1.1/32", "1.1.1.3/32"],
            "255.255.255.254\n255.255.255.255": ["255.255.255.254/31"],
        }
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(merged(blocklist.parse_plain(text)), want)

    def test_merge_covers_exactly_the_entries(self) -> None:
        entries = [f"10.0.{i}.{j}" for i in range(3) for j in range(1, 255, 3)] + ["10.0.1.0/26", "10.0.2.128/25"]
        want = {a for e in entries for a in ipaddress.ip_network(e)}
        got = {a for n in ipaddress.collapse_addresses(blocklist.parse_plain("\n".join(entries))) for a in n}
        self.assertEqual(got, want)


class OtherFormats(unittest.TestCase):
    def test_isc(self) -> None:
        text = "# header\nStart\tEnd\tNetmask\n192.0.2.0\t192.0.2.255\t24\t100\n198.51.100.9\t198.51.100.1\t24\nalone\n"
        # A range that ends before it starts is dropped, like the header and a line with one field.
        self.assertEqual(merged(blocklist.parse_isc(text)), ["192.0.2.0/24"])

    def test_feodo(self) -> None:
        text = '[{"ip_address":"192.0.2.1","port":443},{"ip_address":"bad"},{"port":1}]'
        self.assertEqual(merged(blocklist.parse_feodo(text)), ["192.0.2.1/32"])

    def test_feodo_html_error_page(self) -> None:
        with self.assertRaises(ValueError):
            blocklist.parse_feodo("<html>down</html>")


class Fetch(unittest.TestCase):
    """fetch against a local server that fails the way a feed does."""

    def setUp(self) -> None:
        calls: dict[str, int] = {}
        self.calls = calls

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                calls[self.path] = calls.get(self.path, 0) + 1
                status = {"/gone": 404, "/limited": 429, "/down": 503}.get(self.path, 200)
                if self.path == "/flaky" and calls[self.path] < 3:
                    status = 503
                if self.path == "/moved":
                    self.send_response(302)
                    self.send_header("Location", "/ok")
                    self.end_headers()
                    return
                self.send_response(status)
                self.end_headers()
                self.wfile.write(f"1.2.3.4 {self.headers['User-Agent']}\n".encode())

            def log_message(self, *args: object) -> None:
                pass

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def fetch(self, path: str) -> bytes:
        with redirect_stdout(io.StringIO()):
            return blocklist.fetch(self.url + path, attempts=4, delay=0)

    def test_ok_with_a_user_agent_feeds_accept(self) -> None:
        self.assertEqual(self.fetch("/ok"), b"1.2.3.4 curl/8\n")
        self.assertEqual(self.calls["/ok"], 1)

    def test_redirect_is_followed(self) -> None:
        self.assertEqual(self.fetch("/moved"), b"1.2.3.4 curl/8\n")

    def test_503_then_success(self) -> None:
        self.assertEqual(self.fetch("/flaky"), b"1.2.3.4 curl/8\n")
        self.assertEqual(self.calls["/flaky"], 3)

    def test_404_is_not_retried(self) -> None:
        with self.assertRaisesRegex(blocklist.ListError, "HTTP 404"):
            self.fetch("/gone")
        self.assertEqual(self.calls["/gone"], 1)

    def test_503_and_429_give_up_after_every_attempt(self) -> None:
        for path, code in {"/down": 503, "/limited": 429}.items():
            with self.subTest(path), self.assertRaisesRegex(blocklist.ListError, f"HTTP {code} .after 4 attempts"):
                self.fetch(path)
            self.assertEqual(self.calls[path], 4)

    def test_connection_refused_gives_up(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        with self.assertRaisesRegex(blocklist.ListError, "after 4 attempts"):
            self.fetch("/ok")


class Run(unittest.TestCase):
    """The whole run, with every feed faked."""

    def run_blocklist(
        self, urls: dict[str, bytes | Exception], min_feeds: int = 9, min_cidrs: int = 400
    ) -> tuple[Path, str]:
        out = Path(self.enterContext(tempfile.TemporaryDirectory())) / "ip-blocklist" / "consolidated.lst"
        self.out = out
        log = io.StringIO()
        with fake_fetch(urls), redirect_stdout(log):
            try:
                blocklist.run(out, min_feeds, min_cidrs)
            finally:
                self.log = log.getvalue()
        return out, self.log

    def test_healthy_run(self) -> None:
        out, log = self.run_blocklist(answers())
        cidrs = out.read_text().splitlines()
        # 9 identical plain feeds, the ISC range and the Feodo address, merged.
        self.assertEqual(len(cidrs), 4 * 128 + 2)
        self.assertIn("192.0.2.0/24", cidrs)
        self.assertIn("198.51.100.7/32", cidrs)
        self.assertTrue(out.read_text().endswith("\n"))
        self.assertIn("11 of 11 feeds", log)
        self.assertNotIn("WARNING", log)

    def test_two_feeds_down_is_a_warning(self) -> None:
        down = dict.fromkeys(PLAIN_URLS[:2], blocklist.ListError("HTTP 503"))
        out, log = self.run_blocklist(answers(**down))
        self.assertTrue(out.exists())
        self.assertEqual(log.count("WARNING"), 2)
        self.assertIn("9 of 11 feeds", log)

    def test_three_feeds_down_fails_and_writes_nothing(self) -> None:
        down = dict.fromkeys(PLAIN_URLS[:3], blocklist.ListError("HTTP 503"))
        with self.assertRaisesRegex(blocklist.ListError, "only 8 of 11 feeds answered, want 9"):
            self.run_blocklist(answers(**down))
        self.assertFalse(self.out.exists())

    def test_a_feed_that_answers_an_html_page_counts_as_down(self) -> None:
        html = dict.fromkeys(PLAIN_URLS[:3], b"<html>blocked</html>")
        with self.assertRaisesRegex(blocklist.ListError, "only 8 of 11 feeds"):
            self.run_blocklist(answers(**html))
        self.assertIn("no entry", self.log)

    def test_broken_feodo_json_counts_as_down(self) -> None:
        _, log = self.run_blocklist(answers(**{FEODO_URL: b"<html>"}))
        self.assertIn("WARNING feodotracker", log)
        self.assertIn("10 of 11 feeds", log)

    def test_list_too_small_fails(self) -> None:
        with self.assertRaisesRegex(blocklist.ListError, "514 CIDRs, want at least 50000"):
            self.run_blocklist(answers(), min_cidrs=50000)

    def test_main_exits_with_the_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, fake_fetch(answers()), redirect_stdout(io.StringIO()):
            with mock.patch("sys.argv", ["blocklist.py", "--out", f"{tmp}/list"]):
                with self.assertRaises(SystemExit) as exit_:
                    blocklist.main()
            self.assertFalse(Path(tmp, "list").exists())
        self.assertEqual(exit_.exception.code, "FAILED: 514 CIDRs, want at least 50000")


if __name__ == "__main__":
    unittest.main()
