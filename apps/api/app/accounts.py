"""Users, credits and the list of each user's designs.

Credits are a ledger: every grant, charge and refund is a row, and the balance is their sum.
That keeps a full history and makes refunds trivial. SQLite locally; the same tables move to
Postgres (Supabase) when the app is deployed.
"""

import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

COSTS = {
    "design_option": int(os.getenv("ATELIER_CREDITS_DESIGN", "1")),
    "refine": int(os.getenv("ATELIER_CREDITS_REFINE", "1")),
    "items": int(os.getenv("ATELIER_CREDITS_ITEMS", "1")),
    "walkthrough": int(os.getenv("ATELIER_CREDITS_WALKTHROUGH", "10")),
}
STARTER_CREDITS = int(os.getenv("ATELIER_STARTER_CREDITS", "10"))


def _seconds_option(raw: str) -> list[int]:
    found = sorted({int(x) for x in raw.replace(" ", "").split(",") if x.isdigit() and int(x) > 0})
    return found or [4, 6, 8]


# Clip lengths a user can pick. Veo 3.1 only makes 4, 6 or 8 seconds; for a model that allows other
# lengths, change this list and FAL_VIDEO_DURATION_FORMAT together.
WALKTHROUGH_SECONDS = _seconds_option(os.getenv("ATELIER_WALKTHROUGH_SECONDS", "4,6,8"))
WALKTHROUGH_BASE_SECONDS = int(os.getenv("ATELIER_WALKTHROUGH_BASE_SECONDS", "8"))  # the length COSTS["walkthrough"] is for
WALKTHROUGH_DEFAULT_SECONDS = int(os.getenv("ATELIER_WALKTHROUGH_DEFAULT_SECONDS", "6"))
if WALKTHROUGH_DEFAULT_SECONDS not in WALKTHROUGH_SECONDS:
    WALKTHROUGH_DEFAULT_SECONDS = WALKTHROUGH_SECONDS[-1]


def walkthrough_cost(seconds: int) -> int:
    """Credits for a clip of this length: the base price scaled by length, rounded up."""
    return max(1, -(-COSTS["walkthrough"] * seconds // WALKTHROUGH_BASE_SECONDS))


def walkthrough_options() -> dict:
    return {
        "options": [{"seconds": s, "cost": walkthrough_cost(s)} for s in WALKTHROUGH_SECONDS],
        "default": WALKTHROUGH_DEFAULT_SECONDS,
    }

_db_path: Path | None = None


class InsufficientCredits(Exception):
    def __init__(self, needed: int, balance: int):
        self.needed, self.balance = needed, balance
        super().__init__(f"This needs {needed} credit{'s' if needed != 1 else ''} and you have {balance}.")


def init(path: Path) -> None:
    global _db_path
    _db_path = path
    with _connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY, email TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, delta INTEGER NOT NULL,
                reason TEXT NOT NULL, ref TEXT, created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ledger_user ON ledger(user_id);
            CREATE TABLE IF NOT EXISTS designs (
                id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, kind TEXT, mode TEXT, style TEXT,
                room TEXT, palette TEXT, instruction TEXT, image_url TEXT, created_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS designs_owner ON designs(owner_id, created_at);
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY, user_id TEXT NOT NULL, provider TEXT NOT NULL, pack TEXT NOT NULL,
                credits INTEGER NOT NULL, amount_minor INTEGER NOT NULL, currency TEXT NOT NULL,
                status TEXT NOT NULL, provider_ref TEXT, created_at REAL NOT NULL, paid_at REAL
            );
            CREATE INDEX IF NOT EXISTS orders_user ON orders(user_id, created_at);
            """
        )
        columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
        if "deleted_at" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN deleted_at REAL")
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS team_members (
                member_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, joined_at REAL NOT NULL
            );
            CREATE INDEX IF NOT EXISTS team_owner ON team_members(owner_id);
            CREATE TABLE IF NOT EXISTS team_invites (
                code TEXT PRIMARY KEY, owner_id TEXT NOT NULL, created_at REAL NOT NULL, used_by TEXT
            );
            """
        )
        if "referral_code" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN referral_code TEXT")
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_referral ON users(referral_code)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS referrals ("
            " referee_id TEXT PRIMARY KEY, referrer_id TEXT NOT NULL, created_at REAL NOT NULL, rewarded_at REAL)"
        )
        design_columns = {row["name"] for row in db.execute("PRAGMA table_info(designs)")}
        if "batch_id" not in design_columns:
            db.execute("ALTER TABLE designs ADD COLUMN batch_id TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS designs_batch ON designs(batch_id)")


@contextmanager
def _connect():
    if _db_path is None:
        raise RuntimeError("accounts.init() has not been called")
    db = sqlite3.connect(_db_path, timeout=10, isolation_level=None)  # we manage transactions
    db.row_factory = sqlite3.Row
    try:
        yield db
    finally:
        db.close()


def _balance(db, user_id: str) -> int:
    return db.execute("SELECT COALESCE(SUM(delta), 0) FROM ledger WHERE user_id = ?", (user_id,)).fetchone()[0]


def user_exists(user_id: str) -> bool:
    with _connect() as db:
        return db.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is not None


def ensure_user(user_id: str, email: str, starter: int | None = None) -> None:
    """First time we see someone, create them and give them starter credits (`starter` overrides the usual
    amount, for example when many accounts are being made from one place)."""
    grant = STARTER_CREDITS if starter is None else starter
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is None:
            now = time.time()
            db.execute("INSERT INTO users (id, email, created_at) VALUES (?, ?, ?)", (user_id, email, now))
            if grant:
                db.execute(
                    "INSERT INTO ledger (user_id, delta, reason, created_at) VALUES (?, ?, 'starter', ?)",
                    (user_id, grant, now),
                )
        elif email:
            db.execute("UPDATE users SET email = ? WHERE id = ? AND email != ?", (email, user_id, email))
        db.execute("COMMIT")


def balance(user_id: str) -> int:
    with _connect() as db:
        return _balance(db, user_id)


def charge(user_id: str, amount: int, reason: str, ref: str | None = None) -> int:
    """Take credits before doing paid work. Locked so two quick clicks can't overspend."""
    if amount <= 0:
        return balance(user_id)
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        current = _balance(db, user_id)
        if current < amount:
            db.execute("ROLLBACK")
            raise InsufficientCredits(amount, current)
        db.execute(
            "INSERT INTO ledger (user_id, delta, reason, ref, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, -amount, reason, ref, time.time()),
        )
        db.execute("COMMIT")
        return current - amount


def credit(user_id: str, amount: int, reason: str, ref: str | None = None) -> int:
    """Add credits: refunds, purchases and grants."""
    with _connect() as db:
        db.execute(
            "INSERT INTO ledger (user_id, delta, reason, ref, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, amount, reason, ref, time.time()),
        )
        return _balance(db, user_id)


def record_design(record: dict, owner_id: str) -> None:
    with _connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO designs (id, owner_id, kind, mode, style, room, palette, instruction, image_url,"
            " created_at, batch_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (record["id"], owner_id, record.get("kind"), record.get("mode"), record.get("style"), record.get("room"),
             record.get("palette"), record.get("instruction"), record.get("image_url"), record.get("created_at", time.time()),
             record.get("batch_id")),
        )


def batch_all(batch_id: str, owner_id: str, limit: int = 60) -> list[dict]:
    """Everything made from one photo in one go: the options and every change made to them."""
    if not batch_id:
        return []
    with _connect() as db:
        rows = db.execute(
            "SELECT id, created_at FROM designs WHERE batch_id = ? AND owner_id = ? ORDER BY created_at, id LIMIT ?",
            (batch_id, owner_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def batch_designs(batch_id: str, owner_id: str) -> list[dict]:
    """The options made together in one go (same batch), in the order they were made."""
    if not batch_id:
        return []
    with _connect() as db:
        rows = db.execute(
            "SELECT id, image_url, created_at FROM designs WHERE batch_id = ? AND owner_id = ? AND kind = 'style'"
            " ORDER BY created_at, id",
            (batch_id, owner_id),
        ).fetchall()
        return [dict(r) for r in rows]


def list_designs(owner_id: str, limit: int = 60, before: float | None = None) -> list[dict]:
    with _connect() as db:
        rows = db.execute(
            "SELECT * FROM designs WHERE owner_id = ? AND created_at < ? ORDER BY created_at DESC LIMIT ?",
            (owner_id, before or 1e12, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def find_user(email_or_id: str) -> dict | None:
    with _connect() as db:
        row = db.execute("SELECT * FROM users WHERE id = ? OR lower(email) = lower(?)", (email_or_id, email_or_id)).fetchone()
        return dict(row) if row else None


def all_users() -> list[dict]:
    with _connect() as db:
        rows = db.execute(
            "SELECT u.id, u.email, COALESCE(SUM(l.delta), 0) AS credits FROM users u"
            " LEFT JOIN ledger l ON l.user_id = u.id GROUP BY u.id ORDER BY u.created_at"
        ).fetchall()
        return [dict(r) for r in rows]


# ---------- orders (buying credits) ----------


def create_order(order_id: str, user_id: str, provider: str, pack: str, credits: int,
                 amount_minor: int, currency: str) -> dict:
    with _connect() as db:
        db.execute(
            "INSERT INTO orders (id, user_id, provider, pack, credits, amount_minor, currency, status, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)",
            (order_id, user_id, provider, pack, credits, amount_minor, currency.upper(), time.time()),
        )
    return get_order(order_id)


def set_provider_ref(order_id: str, ref: str) -> None:
    with _connect() as db:
        db.execute("UPDATE orders SET provider_ref = ? WHERE id = ?", (ref, order_id))


def get_order(order_id: str) -> dict | None:
    with _connect() as db:
        row = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return dict(row) if row else None


def list_orders(user_id: str, limit: int = 30) -> list[dict]:
    with _connect() as db:
        rows = db.execute(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT ?", (user_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]


def fulfil_order(order_id: str, paid_minor: int, currency: str) -> str:
    """Add an order's credits exactly once. Returns the order's status afterwards.

    Called from the checkout return page and from provider webhooks, possibly at the same moment,
    so the check and the credit happen in one locked transaction. The amount actually paid must
    match the order, so a tampered or partial payment never adds credits."""
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        if row is None:
            db.execute("ROLLBACK")
            return "unknown"
        # "failed" is only our guess (an expired page, a cancelled tab). If the provider later confirms
        # a real payment, it must still be honoured. "paid" and "mismatch" are final.
        if row["status"] not in ("pending", "failed"):
            db.execute("ROLLBACK")
            return row["status"]
        if int(paid_minor) != row["amount_minor"] or currency.upper() != row["currency"]:
            db.execute("UPDATE orders SET status = 'mismatch' WHERE id = ?", (order_id,))
            db.execute("COMMIT")
            return "mismatch"
        now = time.time()
        db.execute("UPDATE orders SET status = 'paid', paid_at = ? WHERE id = ?", (now, order_id))
        db.execute(
            "INSERT INTO ledger (user_id, delta, reason, ref, created_at) VALUES (?, ?, 'purchase', ?, ?)",
            (row["user_id"], row["credits"], order_id, now),
        )
        _reward_referral(db, row["user_id"], order_id, now)
        db.execute("COMMIT")
        return "paid"


def mark_order(order_id: str, status: str) -> None:
    """Record a failed or abandoned payment, without touching credits. Paid orders are never changed."""
    with _connect() as db:
        db.execute("UPDATE orders SET status = ? WHERE id = ? AND status = 'pending'", (status, order_id))


# ---------- a person's own data: export and deletion ----------


def export_user(user_id: str) -> dict:
    """Everything the database holds about one person (files are handled by the caller)."""
    with _connect() as db:
        user = db.execute("SELECT id, email, created_at FROM users WHERE id = ?", (user_id,)).fetchone()
        ledger = db.execute(
            "SELECT delta, reason, ref, created_at FROM ledger WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
        orders = db.execute(
            "SELECT id, provider, pack, credits, amount_minor, currency, status, created_at, paid_at"
            " FROM orders WHERE user_id = ? ORDER BY created_at", (user_id,)
        ).fetchall()
        designs = db.execute(
            "SELECT * FROM designs WHERE owner_id = ? ORDER BY created_at", (user_id,)
        ).fetchall()
    return {
        "account": dict(user) if user else None,
        "credit_history": [dict(r) for r in ledger],
        "orders": [dict(r) for r in orders],
        "designs": [dict(r) for r in designs],
    }


def erase_user(user_id: str) -> None:
    """Remove a person's designs list and email. The user row stays as an empty shell (no email), and the
    credit ledger and orders stay, because payment records must be kept. Keeping the shell also stops the same
    sign-in from being handed fresh starter credits again."""
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("DELETE FROM designs WHERE owner_id = ?", (user_id,))
        db.execute("DELETE FROM team_members WHERE member_id = ? OR owner_id = ?", (user_id, user_id))
        db.execute("DELETE FROM team_invites WHERE owner_id = ?", (user_id,))
        db.execute("UPDATE users SET email = '', referral_code = NULL, deleted_at = ? WHERE id = ?", (time.time(), user_id))
        db.execute("COMMIT")


# ---------- teams: staff who share one studio's designs, plans, credits and settings ----------

TEAM_MAX = int(os.getenv("ATELIER_TEAM_MAX", "5"))        # people besides the owner
INVITE_DAYS = 7


class TeamError(Exception):
    """A team request that can't be done; the message is safe to show."""

    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def workspace_of(user_id: str) -> str:
    """Whose data this person works on: their studio owner's id if they joined a team, otherwise their own."""
    with _connect() as db:
        row = db.execute("SELECT owner_id FROM team_members WHERE member_id = ?", (user_id,)).fetchone()
        return row["owner_id"] if row else user_id


def team_of(owner_id: str) -> dict:
    with _connect() as db:
        members = db.execute(
            "SELECT t.member_id AS id, COALESCE(u.email, '') AS email, t.joined_at FROM team_members t"
            " LEFT JOIN users u ON u.id = t.member_id WHERE t.owner_id = ? ORDER BY t.joined_at",
            (owner_id,),
        ).fetchall()
        invites = db.execute(
            "SELECT code, created_at FROM team_invites WHERE owner_id = ? AND used_by IS NULL AND created_at > ?"
            " ORDER BY created_at",
            (owner_id, time.time() - INVITE_DAYS * 86400),
        ).fetchall()
        return {"members": [dict(m) for m in members], "invites": [dict(i) for i in invites], "max": TEAM_MAX}


def create_invite(owner_id: str) -> str:
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM team_members WHERE member_id = ?", (owner_id,)).fetchone():
            db.execute("ROLLBACK")
            raise TeamError("You're a member of another studio's team. Leave it before inviting people to your own.")
        count = db.execute("SELECT COUNT(*) FROM team_members WHERE owner_id = ?", (owner_id,)).fetchone()[0]
        open_invites = db.execute(
            "SELECT COUNT(*) FROM team_invites WHERE owner_id = ? AND used_by IS NULL AND created_at > ?",
            (owner_id, time.time() - INVITE_DAYS * 86400),
        ).fetchone()[0]
        if count + open_invites >= TEAM_MAX:
            db.execute("ROLLBACK")
            raise TeamError(f"A team can have up to {TEAM_MAX} other people, counting open invites.")
        code = secrets.token_urlsafe(8)
        db.execute("INSERT INTO team_invites (code, owner_id, created_at) VALUES (?, ?, ?)", (code, owner_id, time.time()))
        db.execute("COMMIT")
        return code


def revoke_invite(owner_id: str, code: str) -> None:
    with _connect() as db:
        db.execute("DELETE FROM team_invites WHERE code = ? AND owner_id = ? AND used_by IS NULL", (code, owner_id))


def redeem_invite(code: str, member_id: str) -> str:
    """Join the team the code belongs to. Returns the owner's id."""
    code = (code or "").strip()
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM team_invites WHERE code = ?", (code,)).fetchone()
        if row is None or row["used_by"] is not None or row["created_at"] < time.time() - INVITE_DAYS * 86400:
            db.execute("ROLLBACK")
            raise TeamError("That invite isn't valid any more. Ask for a new one.", 404)
        owner_id = row["owner_id"]
        problem = None
        if owner_id == member_id:
            problem = "That's your own invite."
        elif db.execute("SELECT 1 FROM team_members WHERE member_id = ?", (member_id,)).fetchone():
            problem = "You're already in a team. Leave it first."
        elif db.execute("SELECT 1 FROM team_members WHERE owner_id = ?", (member_id,)).fetchone():
            problem = "You have people on your own team. Remove them before joining another studio."
        elif db.execute("SELECT 1 FROM team_members WHERE member_id = ?", (owner_id,)).fetchone():
            problem = "That invite is from someone who is no longer a studio owner."
        if problem:
            db.execute("ROLLBACK")
            raise TeamError(problem)
        db.execute("INSERT INTO team_members (member_id, owner_id, joined_at) VALUES (?, ?, ?)", (member_id, owner_id, time.time()))
        db.execute("UPDATE team_invites SET used_by = ? WHERE code = ?", (member_id, code))
        db.execute("COMMIT")
        return owner_id


def remove_member(owner_id: str, member_id: str) -> bool:
    with _connect() as db:
        cur = db.execute("DELETE FROM team_members WHERE member_id = ? AND owner_id = ?", (member_id, owner_id))
        return cur.rowcount > 0


# ---------- referrals: a friend enters your code, and when they first buy credits you both get some ----------

REFERRAL_CREDITS = int(os.getenv("ATELIER_REFERRAL_CREDITS", "0"))   # 0 switches referrals off
REFERRAL_MAX_REWARDS = int(os.getenv("ATELIER_REFERRAL_MAX_PER_PERSON", "20"))
REFERRAL_WINDOW_DAYS = 14                                            # a code can only be entered by fairly new accounts


class ReferralError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def referral_code(user_id: str) -> str:
    """This person's code, made the first time it is asked for."""
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT referral_code FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            db.execute("ROLLBACK")
            raise ReferralError("Account not found.", 404)
        code = row["referral_code"]
        if not code:
            code = secrets.token_urlsafe(6).replace("_", "x").replace("-", "y")[:8].upper()
            db.execute("UPDATE users SET referral_code = ? WHERE id = ?", (code, user_id))
        db.execute("COMMIT")
        return code


def referral_status(user_id: str) -> dict:
    with _connect() as db:
        mine = db.execute("SELECT referrer_id, rewarded_at FROM referrals WHERE referee_id = ?", (user_id,)).fetchone()
        rewarded = db.execute(
            "SELECT COUNT(*) FROM referrals WHERE referrer_id = ? AND rewarded_at IS NOT NULL", (user_id,)
        ).fetchone()[0]
    return {
        "enabled": REFERRAL_CREDITS > 0,
        "credits": REFERRAL_CREDITS,
        "code": referral_code(user_id) if REFERRAL_CREDITS > 0 else "",
        "redeemed": mine is not None,
        "rewarded_count": rewarded,
        "max": REFERRAL_MAX_REWARDS,
    }


def redeem_referral(code: str, user_id: str) -> None:
    if REFERRAL_CREDITS <= 0:
        raise ReferralError("Referrals aren't open right now.", 404)
    code = (code or "").strip().upper()
    with _connect() as db:
        db.execute("BEGIN IMMEDIATE")
        referrer = db.execute("SELECT id FROM users WHERE referral_code = ? AND deleted_at IS NULL", (code,)).fetchone() if code else None
        me = db.execute("SELECT created_at FROM users WHERE id = ?", (user_id,)).fetchone()
        problem = None
        if referrer is None:
            problem = "That code isn't valid."
        elif me is None:
            problem = "Account not found."
        elif referrer["id"] == user_id:
            problem = "That's your own code."
        elif db.execute("SELECT 1 FROM referrals WHERE referee_id = ?", (user_id,)).fetchone():
            problem = "You've already entered a code."
        elif me["created_at"] < time.time() - REFERRAL_WINDOW_DAYS * 86400:
            problem = f"Codes can only be entered in the first {REFERRAL_WINDOW_DAYS} days of an account."
        elif db.execute("SELECT 1 FROM ledger WHERE user_id = ? AND reason = 'purchase'", (user_id,)).fetchone():
            problem = "Codes can only be entered before your first purchase."
        if problem:
            db.execute("ROLLBACK")
            raise ReferralError(problem, 404 if referrer is None else 409)
        db.execute("INSERT INTO referrals (referee_id, referrer_id, created_at) VALUES (?, ?, ?)", (user_id, referrer["id"], time.time()))
        db.execute("COMMIT")


def _reward_referral(db, buyer_id: str, order_id: str, now: float) -> None:
    """Inside fulfil_order's transaction: a referred person's first purchase pays both of them, once."""
    if REFERRAL_CREDITS <= 0:
        return
    row = db.execute("SELECT referrer_id FROM referrals WHERE referee_id = ? AND rewarded_at IS NULL", (buyer_id,)).fetchone()
    if row is None:
        return
    earlier = db.execute("SELECT COUNT(*) FROM ledger WHERE user_id = ? AND reason = 'purchase' AND ref != ?", (buyer_id, order_id)).fetchone()[0]
    if earlier:
        return
    given = db.execute("SELECT COUNT(*) FROM referrals WHERE referrer_id = ? AND rewarded_at IS NOT NULL", (row["referrer_id"],)).fetchone()[0]
    db.execute("UPDATE referrals SET rewarded_at = ? WHERE referee_id = ?", (now, buyer_id))
    for person in (buyer_id, row["referrer_id"]) if given < REFERRAL_MAX_REWARDS else (buyer_id,):
        db.execute(
            "INSERT INTO ledger (user_id, delta, reason, ref, created_at) VALUES (?, ?, 'referral', ?, ?)",
            (person, REFERRAL_CREDITS, order_id, now),
        )
