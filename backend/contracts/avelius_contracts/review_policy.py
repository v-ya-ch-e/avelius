"""Configuration shared by publication and assessment."""
import os

REVIEW_POLICY_VERSION = "communication-v2"


def allowed_review_models() -> tuple[str, ...]:
    models = (item.strip() for item in os.getenv("AVELIUS_REVIEW_MODELS", "").split(","))
    return tuple(dict.fromkeys(model for model in models if model))
