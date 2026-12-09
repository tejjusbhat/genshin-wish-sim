import os
import tempfile

# Keep the result cache out of the repo and fresh for every test session.
os.environ.setdefault("WISHSIM_CACHE_DIR", tempfile.mkdtemp(prefix="wishsim-cache-"))
# The open-mode API still rate-limits by address; tests post many times from one client.
os.environ.setdefault("WISHSIM_RATE_PER_MIN", "100000")
