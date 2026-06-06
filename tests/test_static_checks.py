"""Static check: ensure the public repo contains no real internal identifiers.

This file uses entirely fictitious sentinel values for documentation. The shape-based
patterns catch leaks of any matching format without naming specific real values.
"""
import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---- Fictitious sentinel values (must NOT appear in non-test files) ----
# RFC 2606 / RFC 5737 / RFC 6761 reserved-for-documentation tokens.
SENTINEL_CUSTOMER = "ACME-PRIVATE-CUSTOMER-001"
SENTINEL_EMAIL_DOMAIN = "internal.example.invalid"
SENTINEL_DOC_IPV4 = "192.0.2.10"          # TEST-NET-1
SENTINEL_PATH = "/srv/example/private/path"

# ---- Shape-based regexes (catch real leaks without naming them) ----
# Each tuple: (compiled-regex, human description, allow-in-files-matching-this-regex-or-None)
PATTERNS = [
    # IPv4 in private/reserved ranges (10/8, 172.16/12, 192.168/16) — likely internal
    (re.compile(r"\b(?:10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3})\b"),
     "private/reserved IPv4 address", None),

    # IPv4 in CGNAT range (100.64/10) — used by Tailscale
    (re.compile(r"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"),
     "CGNAT IPv4 address", None),

    # Absolute /home/ paths
    (re.compile(r"/home/[a-zA-Z0-9_\-]+"),
     "absolute /home path", None),

    # GSTIN format (15 alphanumerics: 2 digits state code + 10 PAN + 1 entity + Z + 1 check)
    (re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z]\d[A-Z]\d\b"),
     "GSTIN format", None),

    # Email domain ending in something other than allowlist
    # Allowlist: example.com, example.org, example.invalid, example.net, *.invalid
    (re.compile(r"@[A-Za-z0-9.\-]+\.(?!example\.|invalid\b|test\b|localhost\b)(?:in|com|org|net|io|co)\b"),
     "non-allowlisted email domain", None),
]

# ---- Sentinel canary checks (test passes IF sentinels appear nowhere outside this file) ----
SENTINELS = [SENTINEL_CUSTOMER, SENTINEL_EMAIL_DOMAIN, SENTINEL_DOC_IPV4, SENTINEL_PATH]

SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache"}
SKIP_FILE_SUFFIXES = (".pyc", ".png", ".jpg", ".jpeg", ".gif", ".pdf", ".ico", ".woff", ".woff2")

def _iter_repo_files():
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for fname in files:
            if fname.endswith(SKIP_FILE_SUFFIXES):
                continue
            yield os.path.join(root, fname)

THIS_FILE = os.path.abspath(__file__)


class TestNoRealIdentifiers(unittest.TestCase):
    def test_shape_patterns_find_no_matches(self):
        """No file (except this one) may contain a shape-matching string."""
        offenders = []
        for path in _iter_repo_files():
            if os.path.abspath(path) == THIS_FILE:
                continue
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    content = f.read()
            except OSError:
                continue
            for rgx, desc, _ in PATTERNS:
                for m in rgx.finditer(content):
                    offenders.append(f"{path}: {desc} match {m.group()!r} at offset {m.start()}")
        self.assertEqual(offenders, [], "Shape-based PII matches found:\n" + "\n".join(offenders))

    def test_sentinels_appear_only_in_test_file(self):
        """Sentinels are defined here and must not leak into runtime code."""
        offenders = []
        for path in _iter_repo_files():
            if os.path.abspath(path) == THIS_FILE:
                continue
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    content = f.read()
            except OSError:
                continue
            for sentinel in SENTINELS:
                if sentinel in content:
                    offenders.append(f"{path}: sentinel {sentinel!r} leaked outside test file")
        self.assertEqual(offenders, [])

    def test_no_secrets_or_env_files_committed(self):
        """No .env, *.creds, *.key, *.pem files anywhere."""
        forbidden_exact = {".env"}
        forbidden_suffixes = (".env", ".creds", ".key", ".pem", ".secret")
        offenders = []
        for path in _iter_repo_files():
            base = os.path.basename(path)
            if base in forbidden_exact or any(base.endswith(s) for s in forbidden_suffixes):
                offenders.append(path)
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
