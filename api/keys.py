"""Make access keys. The key is shown once; only its hash goes on the server.

    python -m api.keys new ossicor     # prints a new key and the WISHSIM_API_KEYS entry
    python -m api.keys hash            # reads a key from stdin, prints its hash

Several keys: join entries with commas, e.g. WISHSIM_API_KEYS="ossicor:<hash>,friend:<hash>".
Revoke a key by deleting its entry and restarting the server.
"""
from __future__ import annotations

import re
import secrets
import sys

from .security import hash_key


def main(argv: list[str]) -> int:
    if len(argv) == 2 and argv[0] == "new":
        name = argv[1]
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", name):
            print("Name: letters, digits, _ . - (up to 40)", file=sys.stderr)
            return 2
        key = "wsk_" + secrets.token_urlsafe(32)
        print(f"Access key for {name} (shown once, store it in a password manager):\n\n  {key}\n")
        print(f"Server setting (add to the environment, not to the repo):\n\n  WISHSIM_API_KEYS={name}:{hash_key(key)}\n")
        return 0
    if argv == ["hash"]:
        key = sys.stdin.readline().strip()
        if not key:
            print("Paste the key on stdin.", file=sys.stderr)
            return 2
        print(hash_key(key))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
