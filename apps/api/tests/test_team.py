"""Teams: staff who share one studio's data. Pure accounts tests, no web server needed."""

import pytest

from app import accounts


@pytest.fixture
def db(tmp_path):
    previous = accounts._db_path
    accounts.init(tmp_path / "team.db")
    for uid, email in (("owner", "o@x.com"), ("ann", "a@x.com"), ("bob", "b@x.com"), ("cy", "c@x.com")):
        accounts.ensure_user(uid, email)
    yield
    if previous is not None:
        accounts.init(previous)


def test_joining_with_a_code_shares_the_owners_workspace(db):
    assert accounts.workspace_of("ann") == "ann"
    code = accounts.create_invite("owner")
    assert accounts.redeem_invite(code, "ann") == "owner"
    assert accounts.workspace_of("ann") == "owner" and accounts.workspace_of("owner") == "owner"
    team = accounts.team_of("owner")
    assert [m["email"] for m in team["members"]] == ["a@x.com"] and team["invites"] == []


def test_a_code_works_once_and_can_be_cancelled(db):
    code = accounts.create_invite("owner")
    accounts.redeem_invite(code, "ann")
    with pytest.raises(accounts.TeamError):
        accounts.redeem_invite(code, "bob")
    other = accounts.create_invite("owner")
    accounts.revoke_invite("owner", other)
    with pytest.raises(accounts.TeamError):
        accounts.redeem_invite(other, "bob")
    with pytest.raises(accounts.TeamError):
        accounts.redeem_invite("nonsense", "bob")


def test_codes_expire(db, monkeypatch):
    code = accounts.create_invite("owner")
    real = accounts.time.time
    monkeypatch.setattr(accounts.time, "time", lambda: real() + (accounts.INVITE_DAYS + 1) * 86400)
    with pytest.raises(accounts.TeamError):
        accounts.redeem_invite(code, "ann")


def test_teams_cannot_nest_or_be_joined_twice(db):
    accounts.redeem_invite(accounts.create_invite("owner"), "ann")
    with pytest.raises(accounts.TeamError):
        accounts.create_invite("ann")                                 # a member can't run their own team
    with pytest.raises(accounts.TeamError):
        accounts.redeem_invite(accounts.create_invite("bob"), "ann")  # already in a team
    with pytest.raises(accounts.TeamError):
        accounts.redeem_invite(accounts.create_invite("owner"), "owner")  # your own invite
    accounts.redeem_invite(accounts.create_invite("cy"), "bob")
    with pytest.raises(accounts.TeamError):
        accounts.redeem_invite(accounts.create_invite("owner"), "cy")     # cy now has a member of their own


def test_the_team_has_a_size_limit_counting_open_invites(db, monkeypatch):
    monkeypatch.setattr(accounts, "TEAM_MAX", 2)
    accounts.redeem_invite(accounts.create_invite("owner"), "ann")
    accounts.create_invite("owner")
    with pytest.raises(accounts.TeamError):
        accounts.create_invite("owner")


def test_removing_a_member_gives_them_their_own_workspace_back(db):
    accounts.redeem_invite(accounts.create_invite("owner"), "ann")
    assert accounts.remove_member("owner", "ann") is True
    assert accounts.workspace_of("ann") == "ann"
    assert accounts.remove_member("owner", "ann") is False
    assert accounts.remove_member("bob", "ann") is False


def test_deleting_an_account_clears_its_team_links(db):
    accounts.redeem_invite(accounts.create_invite("owner"), "ann")
    accounts.create_invite("owner")
    accounts.erase_user("owner")
    assert accounts.workspace_of("ann") == "ann"
    assert accounts.team_of("owner")["invites"] == []
