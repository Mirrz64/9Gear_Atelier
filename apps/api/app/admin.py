"""Small admin commands, run from apps/api with the venv active.

    python -m app.admin users                      list everyone and their credits
    python -m app.admin grant someone@email.com 50 give a beta tester 50 credits
    python -m app.admin claim you@email.com        give designs made before accounts existed to you
"""

import json

import sys

from app.main import STORAGE_DIR, accounts


def main(argv: list[str]) -> int:
    if len(argv) >= 1 and argv[0] == "users":
        for u in accounts.all_users():
            print(f"{u['credits']:>6}  {u['email'] or '(no email)'}  {u['id']}")
        return 0
    if len(argv) == 3 and argv[0] == "grant":
        user = accounts.find_user(argv[1])
        if not user:
            print("No user with that email or id. They need to sign in once first.")
            return 1
        try:
            amount = int(argv[2])
        except ValueError:
            print("Amount must be a whole number.")
            return 1
        print(f"{user['email']} now has {accounts.credit(user['id'], amount, 'grant')} credits.")
        return 0
    if len(argv) == 2 and argv[0] == "claim":
        user = accounts.find_user(argv[1])
        if not user:
            print("No user with that email or id. Sign in once first.")
            return 1
        claimed = 0
        for path in STORAGE_DIR.glob("*/design.json"):
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("owner_id"):
                continue
            record["owner_id"] = user["id"]
            record.setdefault("created_at", path.stat().st_mtime)
            path.write_text(json.dumps(record, indent=2), encoding="utf-8")
            accounts.record_design(record, user["id"])
            claimed += 1
        print(f"{claimed} earlier design{'s' if claimed != 1 else ''} now belong to {user['email']}.")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
