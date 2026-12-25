"""Keep test data separate from the user's library during test collection."""
import os
import tempfile


_test_data = tempfile.TemporaryDirectory(prefix="mihon-tests-", ignore_cleanup_errors=True)
os.environ["XDG_DATA_HOME"] = _test_data.name
