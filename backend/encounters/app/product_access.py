"""Authenticate product requests at the Cases authority with one scoped lookup."""
import os
from dataclasses import dataclass, field
from uuid import UUID

from fastapi import Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials

from avelius_contracts.access import (
    STUDIO_COOKIE, Claims, SafeError, bearer, learner_account_token, require_case, require_path,
    require_single_product_credential, user_auth as legacy_auth,
)
from avelius_contracts.accounts import AuthorizationRequest, AuthorizationResult, Role

from . import cases_client


@dataclass(frozen=True)
class ProductAccess:
    request: Request
    response: Response
    credential: str = field(repr=False)
    kind: str
    expected_role: Role | None
    legacy: Claims | None

    def _resolve(self, *, path_id: UUID | None = None, case_id: UUID | None = None,
                 include_archive: bool = False, allow_pending_end: bool = False,
                 include_course_roster: bool = False) -> AuthorizationResult:
        if self.legacy is not None:
            if path_id is not None:
                require_path(self.legacy, path_id)
            if case_id is not None:
                require_case(self.legacy, case_id)
            if os.getenv("AVELIUS_ACCOUNTS_ENABLED") != "1":
                return AuthorizationResult(subject=self.legacy.sub, role=self.legacy.role)
        headers = {}
        if self.kind == "studio":
            headers = {name: self.request.headers[name] for name in ("Origin", "X-Avelius-Studio")
                       if name in self.request.headers}
        body = AuthorizationRequest(credential=self.credential, kind=self.kind, role=self.expected_role,
                                    path_id=path_id, case_id=case_id, include_archive=include_archive,
                                    write=self.request.method not in {"GET", "HEAD", "OPTIONS"},
                                    allow_pending_end=allow_pending_end, include_course_roster=include_course_roster)
        identity, renewed_cookie = cases_client.resolve_authorization(body, headers)
        if self.legacy is not None:
            if (identity.subject, identity.role) != (self.legacy.sub, self.legacy.role):
                raise SafeError(503, "authorization_unavailable", "Authorization is temporarily unavailable.", retry_after=3)
            return identity
        if renewed_cookie and self.kind == "studio":
            self.response.headers.append("Set-Cookie", renewed_cookie)
        return identity

    def authorize(self, *, path_id: UUID | None = None, case_id: UUID | None = None,
                  include_archive: bool = False, allow_pending_end: bool = False) -> Claims:
        identity = self._resolve(path_id=path_id, case_id=case_id, include_archive=include_archive,
                                 allow_pending_end=allow_pending_end)
        if self.legacy is not None:
            return self.legacy
        return Claims(sub=identity.subject, role=identity.role, account_id=identity.account_id,
                      case_ids=identity.case_ids)

    def course_roster(self, path_id: UUID):
        return self._resolve(path_id=path_id, include_course_roster=True).course_roster


def _authenticate(request, response, credentials, role):
    require_single_product_credential(request)
    token = credentials.credentials if credentials else None
    if token and len(token) > 16384:
        raise SafeError(401, "unauthorized", "Authentication required.")
    legacy = None
    if token and not learner_account_token(token):
        legacy = legacy_auth(credentials)
        if role is not None and legacy.role != role:
            raise SafeError(403, "forbidden", "This role cannot access this resource.")
        kind = "legacy"
    elif token:
        kind = "learner"
    elif "authorization" not in request.headers and request.cookies.get(STUDIO_COOKIE):
        kind = "studio"
        token = request.cookies[STUDIO_COOKIE]
    else:
        raise SafeError(401, "unauthorized", "Authentication required.")
    if len(token) > 16384 or (kind != "legacy" and os.getenv("AVELIUS_ACCOUNTS_ENABLED") != "1"):
        raise SafeError(401, "session_expired", "Sign in to continue.")
    return ProductAccess(request, response, token, kind, role, legacy)


def user_auth(request: Request, response: Response,
              credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> ProductAccess:
    return _authenticate(request, response, credentials, None)


def learner(request: Request, response: Response,
            credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> ProductAccess:
    return _authenticate(request, response, credentials, "learner")


def educator(request: Request, response: Response,
             credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> ProductAccess:
    return _authenticate(request, response, credentials, "educator")
