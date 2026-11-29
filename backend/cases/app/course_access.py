"""Current course, character and archive relationships."""
from sqlalchemy import select, text

from avelius_contracts.access import SafeError, require_case, require_path
from avelius_contracts.accounts import CourseMember

from .models import PathHead


def require_active_account(session, account_id):
    staged = session.scalar(text("""
        SELECT 1 FROM legacy_account_mappings WHERE account_id = :account AND cutover_at IS NULL
    """), {"account": account_id})
    if staged:
        raise SafeError(401, "session_expired", "Sign in to continue.")


def account_path_ids(session, claims):
    if claims.account_id is None:
        account_created = set(session.scalars(text("""
            SELECT path_id FROM course_owners WHERE path_id = ANY(:paths) AND create_key IS NOT NULL
        """), {"paths": list(claims.path_ids)}))
        return tuple(path_id for path_id in claims.path_ids if path_id not in account_created)
    return tuple(session.scalars(text("SELECT path_id FROM course_owners WHERE account_id = :account"),
                                 {"account": claims.account_id}))


def has_enrollment(session, account_id, path_id):
    return bool(account_id and session.scalar(text("""
        SELECT 1 FROM course_enrollments WHERE path_id = :path AND account_id = :account AND active
    """), {"path": path_id, "account": account_id}))


def path_access(session, claims, path_id, *, allow_pending_end=False):
    if claims.account_id is None:
        require_path(claims, path_id)
        # A legacy grant can reach legacy and imported courses within its original scope.
        account_created = session.scalar(text("SELECT create_key FROM course_owners WHERE path_id = :path"),
                                         {"path": path_id})
        if not account_created:
            return
    elif claims.role == "educator":
        if session.scalar(text("SELECT 1 FROM course_owners WHERE path_id = :path AND account_id = :account"),
                          {"path": path_id, "account": claims.account_id}):
            return
    elif allow_pending_end or has_enrollment(session, claims.account_id, path_id):
        # Encounters supplies this flag only to finish a locally checked owner-only attempt.
        return
    raise SafeError(404, "not_found", "Resource not found.")


def archive_case_ids(session, claims):
    if claims.account_id is None:
        return claims.case_ids
    return tuple(session.scalars(text("SELECT case_id FROM account_archive_grants WHERE account_id = :account"),
                                 {"account": claims.account_id}))


def character_ids(session, claims):
    if claims.account_id is None:
        return claims.character_ids
    return tuple(session.scalars(text("SELECT character_id FROM account_character_grants WHERE account_id = :account"),
                                 {"account": claims.account_id}))


def check_access(session, claims, *, path_id=None, case_id=None, allow_pending_end=False):
    if claims.account_id is None:
        cutover = session.scalar(text("""
            SELECT 1 FROM legacy_account_mappings
            WHERE legacy_subject = :subject AND role = :role AND cutover_at IS NOT NULL
        """), {"subject": claims.sub, "role": claims.role})
        if cutover:
            raise SafeError(401, "session_expired", "Sign in to continue.")
    else:
        require_active_account(session, claims.account_id)
    if path_id is not None:
        path_access(session, claims, path_id, allow_pending_end=allow_pending_end)
    if case_id is not None:
        require_case(claims.model_copy(update={"case_ids": archive_case_ids(session, claims)}), case_id)


def enrolled_paths(session, account_id):
    enrolled = text("SELECT path_id FROM course_enrollments WHERE account_id = :account AND active")
    return session.scalars(select(PathHead).where(PathHead.id.in_(enrolled.columns(PathHead.id)))
                           .order_by(PathHead.id), {"account": account_id})


def course_roster(session, claims, path_id):
    if claims.role != "educator" or path_id is None:
        raise SafeError(403, "forbidden", "Course owner access is required.")
    if claims.account_id is None:
        return []
    return [CourseMember(subject=row.subject, display_name=row.display_name) for row in session.execute(text("""
        SELECT a.subject, a.display_name FROM course_enrollments e
        JOIN accounts a ON a.id = e.account_id AND a.role = 'learner'
        JOIN course_owners o ON o.path_id = e.path_id AND o.account_id = :owner
        WHERE e.path_id = :path AND e.active AND NOT EXISTS (
            SELECT 1 FROM legacy_account_mappings m WHERE m.account_id = e.account_id AND m.cutover_at IS NULL
        )
    """), {"owner": claims.account_id, "path": path_id})]
