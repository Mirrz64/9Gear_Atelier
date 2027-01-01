"""Run the API tests against throwaway folders and a test sign-in secret,
never your real designs, studio settings or accounts."""

import os
import tempfile

os.environ["ATELIER_STORAGE_DIR"] = tempfile.mkdtemp(prefix="atelier-test-storage-")
os.environ["ATELIER_DATA_DIR"] = tempfile.mkdtemp(prefix="atelier-test-data-")
os.environ["ATELIER_AUTH_MODE"] = "supabase"
os.environ["SUPABASE_JWT_SECRET"] = "test-secret-for-pytest-only-0123456789"
os.environ["ATELIER_STARTER_CREDITS"] = "1000"
os.environ["ATELIER_RATE_IP_PER_MIN"] = "1000000"
os.environ["ATELIER_RATE_AI_PER_MIN"] = "1000000"
os.environ["ATELIER_RATE_AI_PER_HOUR"] = "1000000"
os.environ["ATELIER_SIGNUPS_PER_IP_PER_DAY"] = "1000000"


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    from app.ratelimit import limiter

    limiter.reset()
    yield
    limiter.reset()
