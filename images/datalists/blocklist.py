"""Build the IP blocklist HAProxy denies: public threat feeds, merged.

Runs when the image is built, the only time the feeds are downloaded.

One feed that is down does not fail the build. It fails only when too few
feeds answer or when the merged list is too small to be trusted.

Standard library only, on purpose: with no dependency there is no package to
pin, and the only thing to trust is the Python image, pinned by digest.
"""

import argparse
import http.client
import ipaddress
import json
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

type Networks = list[ipaddress.IPv4Network]


class ListError(Exception):
    """The blocklist is missing or cannot be trusted: the build must fail."""


def fetch(url: str, attempts: int = 5, delay: int = 5) -> bytes:
    """GET a URL, with retries: one feed answering 503 must not fail the build.

    A 4xx is final: the feed has moved and someone must fix its URL.
    """
    error = "no attempt made"
    for attempt in range(1, attempts + 1):
        try:
            # Some feeds refuse the default User-Agent of urllib.
            request = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
            with urllib.request.urlopen(request, timeout=120) as response:
                body: bytes = response.read()
                return body
        except urllib.error.HTTPError as err:
            if err.code < 500 and err.code != 429:
                raise ListError(f"GET {url}: HTTP {err.code}") from err
            error = f"HTTP {err.code}"
        except (OSError, http.client.HTTPException) as err:
            error = str(err)
        if attempt < attempts:
            print(f"  retry {attempt}/{attempts - 1} in {delay}s: {error}", flush=True)
            time.sleep(delay)
            delay *= 2
    raise ListError(f"GET {url}: {error} (after {attempts} attempts)")


def parse_entry(text: str) -> ipaddress.IPv4Network | None:
    """Read an IPv4 address or CIDR. Anything else, IPv6 included, is None."""
    try:
        network = ipaddress.ip_network(text, strict=False)
    except ValueError:
        return None
    return network if isinstance(network, ipaddress.IPv4Network) else None


def parse_plain(text: str) -> Networks:
    """Read a plaintext feed: one address or CIDR per line, `#` or `;` comments.

    Only the first field of a line counts: IPsum, for one, writes
    "address<TAB>count".
    """
    networks: Networks = []
    for line in text.splitlines():
        fields = line.split("#")[0].split(";")[0].split()
        if fields and (network := parse_entry(fields[0])):
            networks.append(network)
    return networks


def parse_isc(text: str) -> Networks:
    """Read the DShield block list: "start<TAB>end<TAB>..." per line."""
    networks: Networks = []
    for line in text.splitlines():
        fields = line.split()
        try:
            start, end = (ipaddress.IPv4Address(f) for f in fields[:2])
            networks.extend(ipaddress.summarize_address_range(start, end))
        except ValueError:
            # A header, a comment, or a range that ends before it starts.
            continue
    return networks


def parse_feodo(text: str) -> Networks:
    """Read the Feodo Tracker botnet C2 list."""
    entries = json.loads(text)
    return [n for e in entries if (n := parse_entry(str(e.get("ip_address", "")).strip()))]


class Feed(NamedTuple):
    name: str
    url: str
    parse: Callable[[str], Networks] = parse_plain


# A new feed is one line here. Do not add broad lists such as
# bitwire-it/ipblocklist: they block real users.
FEEDS = [
    # AbuseIPDB, 100 % confidence score, last 24 h
    Feed(
        "abuseipdb",
        "https://raw.githubusercontent.com/borestad/blocklist-abuseipdb/refs/heads/main/abuseipdb-s100-1d.ipv4",
    ),
    # FireHOL level 1: aggregated worst netsets
    Feed("firehol-level1", "https://iplists.firehol.org/files/firehol_level1.netset"),
    # IPsum level 5: on 5 blacklists or more
    Feed("ipsum-level5", "https://raw.githubusercontent.com/stamparm/ipsum/refs/heads/master/levels/5.txt"),
    # Binary Defense ban list: active attackers
    Feed("binarydefense", "https://binarydefense.com/banlist.txt"),
    # Spamhaus DROP: hijacked or leased netblocks
    Feed("spamhaus-drop", "https://www.spamhaus.org/drop/drop.txt"),
    # Romain Marcoux: aggregated malicious IPs
    Feed("malicious-ip", "https://raw.githubusercontent.com/romainmarcoux/malicious-ip/refs/heads/main/full-40k.txt"),
    # CINS Army: top attackers by CINS score
    Feed("cinsscore", "https://cinsscore.com/list/ci-badguys.txt"),
    # blocklist.de: fail2ban reports
    Feed("blocklist-de", "https://lists.blocklist.de/lists/all.txt"),
    # Emerging Threats: known compromised IPs
    Feed("emerging-threats", "https://rules.emergingthreats.net/blockrules/compromised-ips.txt"),
    # DShield: the 20 most attacking /24
    Feed("isc-sans", "https://isc.sans.edu/block.txt", parse_isc),
    # Feodo Tracker: botnet C2 servers
    Feed("feodotracker", "https://feodotracker.abuse.ch/downloads/ipblocklist.json", parse_feodo),
]


def merge_feeds(min_feeds: int) -> list[str]:
    """Download every feed and return the merged list as CIDRs."""
    networks: Networks = []
    answered = 0
    for feed in FEEDS:
        try:
            found = feed.parse(fetch(feed.url).decode("utf-8", errors="replace"))
            if not found:
                raise ListError("no entry")
        except (ListError, ValueError, AttributeError) as err:
            print(f"  WARNING {feed.name}: {err}", flush=True)
            continue
        print(f"  {feed.name}: {len(found)} entries", flush=True)
        networks += found
        answered += 1
    if answered < min_feeds:
        raise ListError(f"only {answered} of {len(FEEDS)} feeds answered, want {min_feeds}")
    # Joins the networks that overlap or touch, into the fewest CIDRs.
    merged = [str(n) for n in ipaddress.collapse_addresses(networks)]
    print(f"  {len(merged)} CIDRs from {len(networks)} entries, {answered} of {len(FEEDS)} feeds", flush=True)
    return merged


def run(out: Path, min_feeds: int, min_cidrs: int) -> None:
    """Write the merged list, one CIDR per line."""
    cidrs = merge_feeds(min_feeds)
    if len(cidrs) < min_cidrs:
        raise ListError(f"{len(cidrs)} CIDRs, want at least {min_cidrs}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(f"{cidr}\n" for cidr in cidrs))


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the IP blocklist HAProxy denies.")
    parser.add_argument("--out", type=Path, required=True, help="file to write the list to")
    parser.add_argument("--min-feeds", type=int, default=9, help=f"feeds, out of {len(FEEDS)}, that must answer")
    parser.add_argument("--min-cidrs", type=int, default=50000, help="smallest merged list to accept")
    args = parser.parse_args()
    try:
        run(args.out, args.min_feeds, args.min_cidrs)
    except ListError as err:
        sys.exit(f"FAILED: {err}")


if __name__ == "__main__":
    main()
