"""Run the API tests against a throwaway storage folder, never your real designs or studio settings."""

import os
import tempfile

os.environ["ATELIER_STORAGE_DIR"] = tempfile.mkdtemp(prefix="atelier-test-")
