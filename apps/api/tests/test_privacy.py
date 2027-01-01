"""Rate limiter and the account export and erase functions (no web server needed)."""

import pytest

from app import accounts
from app.ratelimit import RateLimiter


def test_limiter_allows_up_to_the_limit_then_says_how_long_to_wait():
    lim = RateLimiter()
    assert [lim.check("k", 3, 60, now=t) for t in (0, 1, 2)] == [None, None, None]
    wait = lim.check("k", 3, 60, now=10)
    assert wait == pytest.approx(50)
    assert lim.check("other", 3, 60, now=10) is None  # other keys are separate


def test_a_refused_attempt_is_not_counted_and_the_window_slides():
    lim = RateLimiter()
    for t in (0, 1, 2):
        lim.check("k", 3, 60, now=t)
    assert lim.check("k", 3, 60, now=30) is not None
    assert lim.check("k", 3, 60, now=60.5) is None  # the first hit (t=0) has aged out
    assert lim.check("k", 3, 60, now=61.5) is None  # and the second
    assert lim.check("k", 3, 60, now=61.9) is not None  # three hits are inside the window again


def test_reset_clears_everything():
    lim = RateLimiter()
    lim.check("k", 1, 60, now=0)
    assert lim.check("k", 1, 60, now=1) is not None
    lim.reset()
    assert lim.check("k", 1, 60, now=1) is None


@pytest.fixture
def db(tmp_path):
    previous = accounts._db_path
    accounts.init(tmp_path / "t.db")
    yield
    if previous is not None:
        accounts.init(previous)


def test_starter_credits_can_be_overridden_for_flagged_signups(db):
    accounts.ensure_user("a", "a@x.com")
    accounts.ensure_user("b", "b@x.com", starter=3)
    accounts.ensure_user("c", "c@x.com", starter=0)
    assert accounts.balance("a") == accounts.STARTER_CREDITS
    assert accounts.balance("b") == 3
    assert accounts.balance("c") == 0
    assert accounts.user_exists("a") and not accounts.user_exists("nobody")


def test_export_lists_everything_held_about_a_person(db):
    accounts.ensure_user("u", "u@x.com", starter=5)
    accounts.record_design({"id": "d1", "kind": "style", "mode": "interior", "style": "modern", "room": "bedroom",
                            "palette": "auto", "image_url": "/files/d1/design.png", "created_at": 1.0}, "u")
    accounts.create_order("o1", "u", "stripe", "starter", 50, 900, "GBP")
    data = accounts.export_user("u")
    assert data["account"]["email"] == "u@x.com"
    assert [r["reason"] for r in data["credit_history"]] == ["starter"]
    assert [o["id"] for o in data["orders"]] == ["o1"]
    assert [d["id"] for d in data["designs"]] == ["d1"]
    assert "provider_ref" not in data["orders"][0]  # payment provider references stay internal


def test_erasing_removes_designs_and_email_but_keeps_payment_records_and_the_user_shell(db):
    accounts.ensure_user("u", "u@x.com", starter=5)
    accounts.record_design({"id": "d1", "kind": "style", "mode": "interior", "style": "modern", "room": "bedroom",
                            "palette": "auto", "image_url": "/x.png", "created_at": 1.0}, "u")
    accounts.create_order("o1", "u", "stripe", "starter", 50, 900, "GBP")
    before = accounts.balance("u")
    accounts.erase_user("u")
    assert accounts.list_designs("u") == []
    assert accounts.export_user("u")["account"]["email"] == ""
    assert [o["id"] for o in accounts.export_user("u")["orders"]] == ["o1"]
    assert accounts.balance("u") == before
    accounts.ensure_user("u", "u@x.com")  # signing in again must not hand out starter credits a second time
    assert accounts.balance("u") == before
