import sys
import os

import pytest

# Ensure the backend package root is on sys.path so `import app` works
# regardless of which directory pytest is invoked from.
sys.path.insert(0, os.path.dirname(__file__))


@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """
    Reset the shared slowapi in-memory rate-limit counters before every test.

    All routes (main.py and api/auth.py) use the single Limiter instance from
    app.core.limiter, so resetting its storage here clears counters for every
    endpoint.  Without this, TestClient requests accumulate against the same
    in-memory address and start returning 429 for unrelated tests.
    """
    from app.core.limiter import limiter  # noqa: PLC0415

    limiter._limiter.storage.reset()
    yield
    limiter._limiter.storage.reset()
