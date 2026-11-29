"""Only supply disposable credentials to host pytest."""
import os

os.environ.setdefault("LOCAL_HTTP", "1")
os.environ.setdefault("SERVICE_TOKEN", "local-service-aaaaaaaaaaaaaaaaaaaaaaaa")
os.environ.setdefault("JOIN_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
