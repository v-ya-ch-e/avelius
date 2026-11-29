# Native client

AveliusApp owns navigation and routes Universal Links to LearnerAccount, which presents sign-in, registration and enrollment. LearnerInviteLink loads the service hostname and validates shared links and pasted codes. Learn, Call and Review implement the practice journey. Session owns the learner account, pinned attempt, retries and visible-screen polling. Voice handles calls and captions. LiveMedia owns the v2 ticketed socket, native PCM capture, playback and delivery receipts. PatientSpeech meters decoded agent output and plays bundled fictional lines with amplitude indexed to their playhead. API uses the account and course access contract to load the selected publication and progress from the configured host. Design loads the common resources and tokens.

Use `LearnerInput` for form fields. It supplies the visible label, themed surface and focus outline. Configure the native field's accessibility label, keyboard type, AutoFill and submit action at the call site.
