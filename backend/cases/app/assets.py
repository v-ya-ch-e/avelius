"""Immutable version-one media keys. Provider identifiers stay in the voice adapter."""
from pathlib import Path

MEDIA = Path(__file__).with_name("assets_v1")
PORTRAITS = {"mara-v1": {"key": "mara-v1", "label": "Mara Weber", "url": "/assets/mara-v1.svg"}}
VOICES = {"mara-en-v1": {"key": "mara-en-v1", "label": "Mara · English (fixture sample)",
                        "language": "en", "sample_url": "/assets/mara-en-v1.mp3"}}
