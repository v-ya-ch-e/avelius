"""Only supply disposable credentials to host pytest."""
import os

os.environ.setdefault("ADAPTER_MODE", "fixture")
os.environ.setdefault("LOCAL_HTTP", "1")
os.environ.setdefault("SERVICE_TOKEN", "local-service-aaaaaaaaaaaaaaaaaaaaaaaa")
os.environ.setdefault("ADAPTER_TOKEN", "local-adapter-aaaaaaaaaaaaaaaaaaaaaaaa")
os.environ.setdefault("WEBHOOK_SECRET", "local-webhook-aaaaaaaaaaaaaaaaaaaaaaaa")
os.environ.setdefault("JOIN_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
