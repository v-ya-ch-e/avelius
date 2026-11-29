"""Stage and cut over explicitly reviewed legacy identities from the Cases host."""
import argparse
import json
from getpass import getpass
from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID, uuid4

from pydantic import Field, StringConstraints, ValidationError
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from avelius_contracts.access import SafeError
from avelius_contracts.accounts import EmailInput, Role
from avelius_contracts.models import Wire
from avelius_contracts.v2 import Label

from .account_auth import accounts_enabled
from .account_credentials import hash_password, normalize_email, normalize_name
from .account_models import AccountRow
from .db import transaction
from .models import CharacterHead, PathHead


class Mapping(Wire):
    legacy_subject: Annotated[str, StringConstraints(min_length=1, max_length=256)]
    role: Role
    display_name: Label
    email: EmailInput
    owned_paths: list[UUID] = Field(default_factory=list)
    enrolled_paths: list[UUID] = Field(default_factory=list)
    character_grants: list[UUID] = Field(default_factory=list)
    archive_grants: list[UUID] = Field(default_factory=list)


class Manifest(Wire):
    version: Literal[1]
    mappings: Annotated[list[Mapping], Field(min_length=1, max_length=500)]


def plan_import(session, manifest):
    planned, subjects, emails, owners = [], set(), set(), {}
    for entry in manifest.mappings:
        email, normalized = normalize_email(entry.email)
        profile = entry.model_copy(update={"display_name": normalize_name(entry.display_name), "email": email})
        if profile.legacy_subject in subjects or normalized in emails:
            raise ValueError("The manifest repeats a subject or normalized email.")
        subjects.add(profile.legacy_subject)
        emails.add(normalized)
        if (profile.role == "learner" and (profile.owned_paths or profile.character_grants)
                or profile.role == "educator" and profile.enrolled_paths):
            raise ValueError("The manifest grants a relationship outside its account role.")
        for field in ("owned_paths", "enrolled_paths", "character_grants", "archive_grants"):
            values = getattr(profile, field)
            if len(values) != len(set(values)):
                raise ValueError("The manifest repeats a relationship.")
            setattr(profile, field, sorted(values))
        for path_id in profile.owned_paths:
            if path_id in owners:
                raise ValueError("More than one owner is listed for the same course.")
            owners[path_id] = profile.legacy_subject
        fingerprint = sha256(profile.model_dump_json().encode()).digest()
        saved = session.execute(text("""
            SELECT account_id, manifest_digest, cutover_at FROM legacy_account_mappings
            WHERE legacy_subject = :subject AND role = :role
        """), {"subject": profile.legacy_subject, "role": profile.role}).one_or_none()
        if saved and saved.manifest_digest != fingerprint:
            raise ValueError("A staged mapping differs from the reviewed manifest.")
        if not saved and session.scalar(select(AccountRow.id).where(
                (AccountRow.subject == profile.legacy_subject) | (AccountRow.normalized_email == normalized))):
            raise ValueError("An existing account conflicts with a legacy subject or email. Review the mapping.")
        planned.append((profile, normalized, fingerprint, saved))

    for profile, _, _, saved in planned:
        for path_id in profile.owned_paths:
            if session.get(PathHead, path_id) is None:
                raise ValueError("A course to be assigned does not exist.")
            owner = existing_owner(session, path_id)
            if owner is not None and (not saved or owner != saved.account_id):
                raise ValueError("A course already has a different account owner.")
        for path_id in profile.enrolled_paths:
            if path_id not in owners and existing_owner(session, path_id) is None:
                raise ValueError("Import a course owner before importing enrollments.")
        for character_id in profile.character_grants:
            if session.get(CharacterHead, character_id) is None:
                raise ValueError("A character in the manifest does not exist.")
    return planned


def existing_owner(session, path_id):
    return session.scalar(text("SELECT account_id FROM course_owners WHERE path_id = :path"), {"path": path_id})


def stage_import(session, planned, password_for):
    for number, (profile, normalized, fingerprint, saved) in enumerate(planned, start=1):
        if saved:
            continue
        account_id = uuid4()
        account = AccountRow(id=account_id, subject=profile.legacy_subject, role=profile.role,
                             display_name=profile.display_name, email=profile.email, normalized_email=normalized,
                             password_hash=hash_password(password_for(number), registration=False))
        session.add(account)
        session.flush()
        session.execute(text("""
            INSERT INTO legacy_account_mappings (legacy_subject, role, account_id, manifest_digest)
            VALUES (:subject, :role, :account, :digest)
        """), {"subject": profile.legacy_subject, "role": profile.role, "account": account_id, "digest": fingerprint})


def cutover_import(session, planned):
    if any(saved is None for _, _, _, saved in planned):
        raise ValueError("Stage every mapping before cutting over.")
    pending = [(profile, saved.account_id) for profile, _, _, saved in planned if saved.cutover_at is None]
    # Courses must have account owners before enrollment can reference them.
    for profile, account_id in pending:
        for path_id in profile.owned_paths:
            session.execute(text("INSERT INTO course_owners (path_id, account_id) VALUES (:path, :account)"),
                            {"path": path_id, "account": account_id})
    for profile, account_id in pending:
        for path_id in profile.enrolled_paths:
            session.execute(text("INSERT INTO course_enrollments (path_id, account_id) VALUES (:path, :account)"),
                            {"path": path_id, "account": account_id})
        for case_id in profile.archive_grants:
            session.execute(text("INSERT INTO account_archive_grants (account_id, case_id) VALUES (:account, :case)"),
                            {"account": account_id, "case": case_id})
        for character_id in profile.character_grants:
            session.execute(text("""
                INSERT INTO account_character_grants (account_id, character_id) VALUES (:account, :character)
            """), {"account": account_id, "character": character_id})
        session.execute(text("UPDATE legacy_account_mappings SET cutover_at = now() WHERE account_id = :account"),
                        {"account": account_id})


def run_import(manifest, mode, password_for=None):
    with transaction() as session:
        session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('legacy-account-import', 0))"))
        planned = plan_import(session, manifest)
        if mode == "stage":
            stage_import(session, planned, password_for)
        if mode == "cutover":
            if not accounts_enabled():
                raise ValueError("Enable account authorization before cutting over legacy subjects.")
            cutover_import(session, planned)
        to_stage = sum(saved is None for _, _, _, saved in planned)
        staged = sum(saved is not None and saved.cutover_at is None for _, _, _, saved in planned)
        if mode == "stage":
            staged += to_stage
            to_stage = 0
        elif mode == "cutover":
            staged = 0
        return {
            "mappings": len(planned),
            "to_stage": to_stage,
            "staged": staged,
            "active": len(planned) - to_stage - staged,
            "owned_courses": sum(len(profile.owned_paths) for profile, _, _, _ in planned),
            "enrollments": sum(len(profile.enrolled_paths) for profile, _, _, _ in planned),
            "character_grants": sum(len(profile.character_grants) for profile, _, _, _ in planned),
            "archive_grants": sum(len(profile.archive_grants) for profile, _, _, _ in planned),
        }


def prompt_password(number):
    first = getpass(f"New password for manifest entry {number}: ")
    if first != getpass("Confirm password: "):
        raise ValueError("Password confirmation did not match.")
    return first


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--mode", choices=("dry-run", "stage", "cutover"), default="dry-run")
    options = parser.parse_args()
    try:
        manifest = Manifest.model_validate_json(options.manifest.read_bytes())
        print(json.dumps(run_import(manifest, options.mode, prompt_password), sort_keys=True))
    except ValidationError:
        parser.exit(2, "Invalid mapping manifest. Review its fields and identifiers.\n")
    except SafeError as error:
        parser.exit(2, f"{error.fields[0]['message'] if error.fields else error.message}\n")
    except ValueError as error:
        parser.exit(2, f"{error}\n")
    except (OSError, SQLAlchemyError):
        parser.exit(2, "Could not complete the mapping transaction. Check database and manifest access.\n")


if __name__ == "__main__":
    main()
