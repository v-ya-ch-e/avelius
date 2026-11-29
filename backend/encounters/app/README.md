# App

Encounters API entry point is app.main:app. app.db supplies SQLAlchemy transactions and the startup probe.

`live.py` owns the private GPT-Live session. `live_stream.py` maps reflected audio, captions and client playout to revision-bound evidence. `archive.py` reads retained single-case attempts, reviews and turns.
