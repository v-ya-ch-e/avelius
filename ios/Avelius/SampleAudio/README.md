# Offline patient voice

These AAC clips contain the scripted patient turns in OfflinePreview.swift. Each filename is the stable turn ID. The app decodes short amplitude windows and reads them at the player’s current position during playback. Live calls use the remote audio renderer.

To update a fictional line, render its new text with macOS say at 164 words per minute, then encode the AIFF using afconvert with m4af, AAC and 64000 bits per second. Daniel and Jonas use Daniel, Leyla uses Karen, Mara uses Samantha and Eva uses Moira. Regenerate a clip whenever its script changes.
