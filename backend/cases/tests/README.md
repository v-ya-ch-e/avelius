# Tests

Run uv run --frozen pytest -q from the service directory. These tests use a disposable PostgreSQL database.

`test_account_auth.py` uses fictional accounts, isolated keys and a controlled clock to exercise real cookie and learner session endpoints, refresh serialization, expiry, revocation and private principal resolution.
