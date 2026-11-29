"""Owner-controlled invitations and explicit learner enrollment."""
import os
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID, uuid4

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Request
from sqlalchemy import text

from avelius_contracts.access import Claims, SafeError
from avelius_contracts.accounts import ChangeInvite, CourseCatalogue, CourseInvite, EnrollmentCourse, InviteRequest

from .account_auth import accounts_enabled, educator, learner, optional_learner, rate_limit
from .course_access import enrolled_paths, has_enrollment, path_access
from .db import transaction
from .models import PathPublication
from .path_authoring import OperationKey, missing, path_document, path_head

router = APIRouter()


def require_accounts():
    if not accounts_enabled():
        raise missing()


def require_account(claims):
    if claims.account_id is None:
        raise SafeError(403, "forbidden", "An account is required for course enrollment.")


def digest(code):
    return sha256(code.encode("ascii")).digest()


def protect_invite():
    try:
        return Fernet(os.environ["AVELIUS_INVITE_ENCRYPTION_KEY"])
    except (KeyError, ValueError):
        raise SafeError(503, "temporarily_unavailable", "Course invitations are temporarily unavailable.") from None


def invite_record(session, path_id):
    return session.execute(text("""
        SELECT encrypted_code, generation FROM course_invites WHERE path_id = :path
    """), {"path": path_id}).one_or_none()


def invite_view(head, record):
    code = None
    if record:
        try:
            path_id, _, code = protect_invite().decrypt(record.encrypted_code).decode("ascii").partition(":")
            if path_id != str(head.id):
                raise ValueError("Invitation does not belong to this course")
        except (InvalidToken, ValueError):
            raise SafeError(503, "temporarily_unavailable", "Course invitations are temporarily unavailable.") from None
    return CourseInvite(path_id=head.id, code=code, publication_id=head.current_publication_id)


@router.get("/v2/studio/paths/{path_id}/invite")
def get_invite(path_id: UUID, claims: Claims = Depends(educator)) -> CourseInvite:
    require_accounts()
    require_account(claims)
    with transaction() as session:
        path_access(session, claims, path_id)
        head = path_head(session, path_id)
        return invite_view(head, invite_record(session, path_id))


@router.post("/v2/studio/paths/{path_id}/invite")
def change_invite(path_id: UUID, body: ChangeInvite, operation_id: OperationKey,
                  claims: Claims = Depends(educator)) -> CourseInvite:
    require_accounts()
    require_account(claims)
    with transaction() as session:
        path_access(session, claims, path_id)
        head = path_head(session, path_id, lock=True)
        record = invite_record(session, path_id)
        key = {"path": path_id, "operation": operation_id}
        prior = session.execute(text("""
            SELECT action, generation FROM course_invite_operations
            WHERE path_id = :path AND operation_id = :operation
        """), key).one_or_none()
        if prior:
            if prior.action != body.action:
                raise SafeError(409, "key_reused", "Use a new key for a new invitation action.")
            if record is None or prior.generation != record.generation:
                raise SafeError(409, "invite_changed", "Refresh the current invitation.")
            return invite_view(head, record)
        if body.action == "replace" and record is None:
            raise SafeError(409, "invite_changed", "Create an invitation before replacing it.")
        if record is None or body.action == "replace":
            code = token_urlsafe(32)
            generation = uuid4()
            session.execute(text("""
                INSERT INTO course_invites (path_id, digest, encrypted_code, generation)
                VALUES (:path, :digest, :encrypted, :generation)
                ON CONFLICT (path_id) DO UPDATE SET digest = EXCLUDED.digest,
                    encrypted_code = EXCLUDED.encrypted_code, generation = EXCLUDED.generation
            """), {"path": path_id, "digest": digest(code),
                   "encrypted": protect_invite().encrypt(f"{path_id}:{code}".encode("ascii")),
                   "generation": generation})
            result = CourseInvite(path_id=path_id, code=code, publication_id=head.current_publication_id)
        else:
            generation = record.generation
            result = invite_view(head, record)
        session.execute(text("""
            INSERT INTO course_invite_operations (path_id, operation_id, action, generation)
            VALUES (:path, :operation, :action, :generation)
        """), {**key, "action": body.action, "generation": generation})
        return result


def enrollment_view(session, head, enrolled):
    if head.current_publication_id:
        publication = session.get_one(PathPublication, head.current_publication_id)
        title = publication.snapshot["public"]["title"]
    else:
        title = path_document(session, head).title
    return EnrollmentCourse(path_id=head.id, title=title, publication_id=head.current_publication_id, enrolled=enrolled)


def invited_path(session, code, *, lock=False):
    lookup = "SELECT path_id FROM course_invites WHERE digest = :digest"
    path_id = session.scalar(text(lookup + (" FOR UPDATE" if lock else "")), {"digest": digest(code)})
    if path_id is None:
        raise SafeError(404, "invite_unavailable", "This invitation is unavailable. Ask for a new link.")
    return path_head(session, path_id)


@router.post("/v2/enrollment/invites/resolve")
def resolve_invite(body: InviteRequest, request: Request,
                   claims: Claims | None = Depends(optional_learner)) -> EnrollmentCourse:
    require_accounts()
    rate_limit(request, "invite_resolve", source_limit=40)
    with transaction() as session:
        head = invited_path(session, body.code)
        return enrollment_view(session, head, has_enrollment(session, claims and claims.account_id, head.id))


@router.post("/v2/enrollment/enroll")
def enroll(body: InviteRequest, request: Request, claims: Claims = Depends(learner)) -> EnrollmentCourse:
    require_accounts()
    require_account(claims)
    rate_limit(request, "invite_enroll", source_limit=30, identifier=claims.sub, identifier_limit=15)
    with transaction() as session:
        head = invited_path(session, body.code, lock=True)
        if not has_enrollment(session, claims.account_id, head.id):
            if os.getenv("AVELIUS_ENROLLMENT_OPEN") != "1":
                raise SafeError(503, "enrollment_paused", "New enrollments are temporarily unavailable.")
            session.execute(text("""
                INSERT INTO course_enrollments (path_id, account_id) VALUES (:path, :account)
                ON CONFLICT (path_id, account_id) DO UPDATE SET active = true
            """), {"path": head.id, "account": claims.account_id})
        return enrollment_view(session, head, True)


@router.get("/v2/learner/courses")
def learner_courses(claims: Claims = Depends(learner)) -> CourseCatalogue:
    require_accounts()
    require_account(claims)
    with transaction() as session:
        return CourseCatalogue(courses=[enrollment_view(session, head, True)
                                        for head in enrolled_paths(session, claims.account_id)])
