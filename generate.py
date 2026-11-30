#!/usr/bin/env python3
"""Generate per-platform rule files from the block rule sources.

Reads ``rules.json`` at the repository root, downloads every URL in the
``block`` map, automatically detects the source format (a hosts file or a
plain domain list with one bare domain per line), parses the domain names, and
writes one converted file per (rule, platform) pair under ``rules/block/``.

Output naming: ``rules/block/<rule-name>-<service>.<ext>``, where ``<rule-name>``
is the key of the ``block`` entry and ``<service>`` is derived from the platform.

Supported platforms (see ``PLATFORM_OUTPUT``):
  - ``sing-box`` -> ``<rule>-singbox.json``
        ``{"version": 3, "rules": [{"domain": [...]}]}`` (sing-box rule-set
        source format) and ``<rule>-singbox.srs`` (binary rule-set compiled
        natively by :mod:`srs`; no external binary required).
  - ``hosts``    -> ``<rule>-hosts.txt``
        one ``0.0.0.0 <domain>`` line per domain

Only the platform types present in ``rules.json["platforms"]`` are generated.

In addition to the per-rule files, a merged ``all_in_one`` rule is generated from
the union of every ``block`` source (``rules/block/all_in_one-<service>.<ext>``).

``rules.json`` may also contain a ``rule`` map.  It is processed by the same
pipeline but written to ``rules/rule/``; entries there never produce hosts files
(the ``hosts`` platform is ignored for that folder), and they get their own
independent ``all_in_one``.
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

import srs

REPO_ROOT = Path(__file__).resolve().parent

# platform name (as listed in rules.json) -> (filename service suffix, extension)
PLATFORM_OUTPUT = {
    "sing-box": ("singbox", ".json"),
    "hosts": ("hosts", ".txt"),
}

# Rule name used for the merged "all in one" output.
ALL_IN_ONE = "all_in_one"

IPV4_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}$")

# Standard hosts-file entries that are never ad domains.
IGNORED_DOMAINS = {
    "localhost",
    "localhost.localdomain",
    "local",
    "broadcasthost",
    "ip6-localhost",
    "ip6-loopback",
    "ip6-localnet",
    "ip6-mcastprefix",
    "ip6-allnodes",
    "ip6-allrouters",
    "ip6-allhosts",
}


def fetch(url: str) -> str:
    req = urllib.request.Request(
        url, headers={"User-Agent": "sing-box-hosts-updater"}
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read().decode("utf-8-sig", errors="replace")


def detect_format(text: str) -> str:
    """Auto-detect whether ``text`` is a hosts file or a plain domain list.

    ``hosts`` lines look like ``<ip> <domain> [<domain> ...]``; ``domain-list``
    lines hold a single bare domain each. Comment and blank lines are ignored.
    """
    hosts_lines = 0
    domain_lines = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "!")):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
        tokens = line.split()
        if not tokens:
            continue
        if IPV4_RE.match(tokens[0]) or ":" in tokens[0]:
            hosts_lines += 1
        else:
            domain_lines += 1
    if hosts_lines and hosts_lines >= domain_lines:
        return "hosts"
    return "domain-list"


def parse_domains(text: str) -> list[str]:
    """Extract a sorted, de-duplicated list of domains.

    Handles both hosts files (``0.0.0.0 example.com``) and plain domain lists
    (``example.com``, one domain per line).
    """
    domains = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", "!")):
            continue
        if "#" in line:
            line = line.split("#", 1)[0].strip()
        for token in line.split():
            token = token.strip().rstrip(".")
            if not token:
                continue
            # Skip IPv4 / IPv6 addresses.
            if IPV4_RE.match(token) or ":" in token:
                continue
            # Domains in these lists always contain a dot.
            if "." not in token:
                continue
            token = token.lower()
            if token in IGNORED_DOMAINS:
                continue
            domains.add(token)
    return sorted(domains)


def to_singbox(domains: list[str]) -> dict:
    return {"version": 3, "rules": [{"domain": domains}]}


def to_hosts(domains: list[str]) -> str:
    return "".join(f"0.0.0.0 {d}\n" for d in domains)


CONVERTERS = {
    "sing-box": to_singbox,
    "hosts": to_hosts,
}


def write_rule_files(
    name: str,
    domains: list[str],
    platforms: list[str],
    out_dir: Path,
) -> None:
    """Write every platform conversion of ``domains`` under ``out_dir``."""
    for platform in platforms:
        if platform not in CONVERTERS:
            print(f"[{name}] skip unsupported platform: {platform}")
            continue
        service, ext = PLATFORM_OUTPUT[platform]
        payload = CONVERTERS[platform](domains)
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
        out_path = out_dir / f"{name}-{service}{ext}"
        out_path.write_text(payload, encoding="utf-8")
        print(f"[{name}] wrote {out_path.relative_to(REPO_ROOT)}")

        if platform == "sing-box" and domains:
            srs_path = out_path.with_suffix(".srs")
            srs_path.write_bytes(srs.build_srs(domains))
            print(f"[{name}] wrote {srs_path.relative_to(REPO_ROOT)}")


def process_section(
    section: str,
    sources: dict,
    platforms: list[str],
    out_dir: Path,
) -> tuple[int, int]:
    """Generate one rule folder. Returns ``(failures, source_count)``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    failures = 0
    all_domains: set[str] = set()
    for name, url in sources.items():
        print(f"[{section}/{name}] fetching {url}")
        try:
            content = fetch(url)
        except Exception as exc:  # noqa: BLE001 - keep going on a bad source
            print(f"[{section}/{name}] FAILED: {exc}", file=sys.stderr)
            failures += 1
            continue

        fmt = detect_format(content)
        domains = parse_domains(content)
        print(f"[{section}/{name}] detected {fmt}: {len(domains)} domains")
        write_rule_files(name, domains, platforms, out_dir)
        all_domains.update(domains)

    if all_domains:
        merged = sorted(all_domains)
        print(f"[{section}/{ALL_IN_ONE}] {len(merged)} domains (merged)")
        write_rule_files(ALL_IN_ONE, merged, platforms, out_dir)
    else:
        print(f"[{section}/{ALL_IN_ONE}] no domains; skipping", file=sys.stderr)
    return failures, len(sources)


def main() -> int:
    rules_path = REPO_ROOT / "rules.json"
    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    platforms = rules.get("platforms", [])

    # ``block`` rules are converted to every configured platform.  ``rule``
    # rules share the same pipeline but never emit hosts files, so the
    # ``hosts`` platform is dropped for that folder.
    rule_platforms = [p for p in platforms if p != "hosts"]

    sections = [
        ("block", rules.get("block", {}), platforms),  # -> rules/block
        ("rule", rules.get("rule", {}), rule_platforms),  # -> rules/rule
    ]

    total_sources = 0
    total_failures = 0
    for section, sources, section_platforms in sections:
        out_dir = REPO_ROOT / "rules" / section
        failures, count = process_section(
            section, sources, section_platforms, out_dir
        )
        total_sources += count
        total_failures += failures

    if total_sources and total_failures == total_sources:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
