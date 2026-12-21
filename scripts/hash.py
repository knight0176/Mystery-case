"""Print the SHA-256 hash of a file (cross-platform replacement for sha256sum).

Usage:
    python3 hash.py <file>
"""
import hashlib
import sys

if len(sys.argv) != 2:
    sys.exit("usage: python3 hash.py <file>")

with open(sys.argv[1], "rb") as f:
    print(hashlib.sha256(f.read()).hexdigest())
