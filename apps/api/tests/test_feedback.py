import pytest

from app import feedback


def test_comments_are_cleaned_capped_and_marked_seen(tmp_path):
    c = feedback.add_comment(tmp_path, "client", "  Ada   ", "  hello\r\nthere  ")
    assert c["name"] == "Ada" and c["text"] == "hello\nthere" and not c["seen"]
    assert feedback.summary(tmp_path) == {"approved": False, "comments": 1, "unread": 1}
    feedback.mark_seen(tmp_path)
    assert feedback.summary(tmp_path)["unread"] == 0
    with pytest.raises(feedback.FeedbackError):
        feedback.add_comment(tmp_path, "client", "Ada", "   ")
    long = feedback.add_comment(tmp_path, "client", "x" * 500, "y" * 5000)
    assert len(long["name"]) == feedback.MAX_NAME and len(long["text"]) == feedback.MAX_TEXT


def test_the_comment_limit_and_approval_rules(tmp_path):
    for _ in range(feedback.MAX_COMMENTS):
        feedback.add_comment(tmp_path, "client", "Ada", "hi")
    with pytest.raises(feedback.FeedbackError) as err:
        feedback.add_comment(tmp_path, "client", "Ada", "one more")
    assert err.value.status == 409

    with pytest.raises(feedback.FeedbackError):
        feedback.approve(tmp_path, " ", "")
    feedback.approve(tmp_path, "Ada", "yes")
    with pytest.raises(feedback.FeedbackError) as err:
        feedback.approve(tmp_path, "Ada", "again")
    assert err.value.status == 409
    feedback.reopen(tmp_path)
    assert feedback.load(tmp_path)["approval"] is None


def test_a_missing_or_broken_file_reads_as_empty(tmp_path):
    assert feedback.load(tmp_path) == {"approval": None, "comments": []}
    (tmp_path / "feedback.json").write_text("{not json", encoding="utf-8")
    assert feedback.load(tmp_path) == {"approval": None, "comments": []}
