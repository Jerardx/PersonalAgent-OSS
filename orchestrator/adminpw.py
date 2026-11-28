"""Set / reset the admin-panel password.

    python -m orchestrator.adminpw            # interactive (prompts twice)
    python -m orchestrator.adminpw <password> # non-interactive (scripts)

Forgot the password? Just run this again — it overwrites it and invalidates any
existing logins. The password is stored only as a scrypt hash in config.db.
"""

from __future__ import annotations

import getpass
import sys

from . import auth, config_db

MIN_LEN = 6


def main() -> int:
    config_db.init_db()
    if auth.password_set():
        print("An admin password is already set — this will replace it.")

    if len(sys.argv) > 1:
        pw = sys.argv[1]
    else:
        pw = getpass.getpass("New admin password: ")
        if pw != getpass.getpass("Confirm password: "):
            print("Passwords don't match.")
            return 1

    if len(pw) < MIN_LEN:
        print(f"Password too short (min {MIN_LEN} characters).")
        return 1

    auth.set_password(pw)
    print("Admin password set. Existing sessions are now invalidated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
