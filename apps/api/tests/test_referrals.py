"""Referral credits: off unless ATELIER_REFERRAL_CREDITS is set. Pure accounts tests, no web server needed."""

import pytest

from app import accounts


@pytest.fixture
def db(tmp_path, monkeypatch):
    previous = accounts._db_path
    accounts.init(tmp_path / "ref.db")
    monkeypatch.setattr(accounts, "REFERRAL_CREDITS", 5)
    for uid in ("ann", "bob", "cy"):
        accounts.ensure_user(uid, f"{uid}@x.com", starter=0)
    yield
    if previous is not None:
        accounts.init(previous)


def buy(user, order):
    accounts.create_order(order, user, "stripe", "starter", 50, 900, "GBP")
    return accounts.fulfil_order(order, 900, "GBP")


def test_both_people_are_paid_once_when_the_friend_first_buys(db):
    code = accounts.referral_code("ann")
    assert code == accounts.referral_code("ann") and len(code) == 8
    accounts.redeem_referral(code.lower(), "bob")
    assert accounts.balance("bob") == 0 and accounts.balance("ann") == 0     # nothing until a purchase
    assert buy("bob", "o1") == "paid"
    assert accounts.balance("bob") == 50 + 5 and accounts.balance("ann") == 5
    buy("bob", "o2")                                                          # a second purchase pays nothing more
    assert accounts.balance("bob") == 105 + 0 and accounts.balance("ann") == 5
    assert accounts.referral_status("ann")["rewarded_count"] == 1


def test_codes_are_refused_when_they_should_be(db):
    code = accounts.referral_code("ann")
    with pytest.raises(accounts.ReferralError):
        accounts.redeem_referral("NOPE1234", "bob")
    with pytest.raises(accounts.ReferralError):
        accounts.redeem_referral(code, "ann")                                 # your own code
    accounts.redeem_referral(code, "bob")
    with pytest.raises(accounts.ReferralError):
        accounts.redeem_referral(accounts.referral_code("cy"), "bob")         # one code per person
    buy("cy", "o3")
    with pytest.raises(accounts.ReferralError):
        accounts.redeem_referral(code, "cy")                                  # already bought


def test_old_accounts_cannot_enter_a_code(db, monkeypatch):
    code = accounts.referral_code("ann")
    real = accounts.time.time
    monkeypatch.setattr(accounts.time, "time", lambda: real() + (accounts.REFERRAL_WINDOW_DAYS + 1) * 86400)
    with pytest.raises(accounts.ReferralError):
        accounts.redeem_referral(code, "bob")


def test_the_referrer_stops_earning_at_the_limit_but_the_friend_is_still_paid(db, monkeypatch):
    monkeypatch.setattr(accounts, "REFERRAL_MAX_REWARDS", 1)
    code = accounts.referral_code("ann")
    accounts.redeem_referral(code, "bob")
    accounts.redeem_referral(code, "cy")
    buy("bob", "o1")
    buy("cy", "o2")
    assert accounts.balance("ann") == 5 and accounts.balance("cy") == 55


def test_referrals_do_nothing_when_switched_off(db, monkeypatch):
    monkeypatch.setattr(accounts, "REFERRAL_CREDITS", 0)
    assert accounts.referral_status("ann") == {"enabled": False, "credits": 0, "code": "", "redeemed": False,
                                               "rewarded_count": 0, "max": accounts.REFERRAL_MAX_REWARDS}
    with pytest.raises(accounts.ReferralError):
        accounts.redeem_referral("ANYTHING", "bob")
