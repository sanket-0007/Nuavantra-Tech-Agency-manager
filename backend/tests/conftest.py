"""Test fixtures: app built with in-memory fakes (no emulators required).

Env vars are set BEFORE any app import so module-level settings/limiters see them.
"""

from __future__ import annotations

import os
import uuid

os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("FIREBASE_PROJECT_ID", "nuavantra-test")
os.environ.setdefault("USE_FIREBASE_EMULATORS", "true")
import base64 as _base64

# Valid 32-byte Fernet key for tests (deterministic, non-secret).
os.environ.setdefault(
    "MFA_ENCRYPTION_KEY",
    _base64.urlsafe_b64encode(b"0123456789abcdef0123456789abcdef").decode(),
)
# keep auth limits realistic (10/min) — tests isolate via unique X-Forwarded-For
os.environ.setdefault("RATE_LIMIT_AUTH_PER_MINUTE", "10")

import pytest
from fastapi.testclient import TestClient

from app.api.v1.routers.approvals import get_approval_repository
from app.api.v1.routers.client_reports import get_monthly_report_repository
from app.api.v1.routers.clients import get_client_repository, get_service_repository
from app.api.v1.routers.finance import get_invoice_repository
from app.api.v1.routers.metrics import get_metric_repository
from app.api.v1.routers.notifications import get_notification_repository
from app.api.v1.routers.presence import get_presence_repository
from app.api.v1.routers.reporting import get_daily_report_repository, get_time_entry_repository
from app.api.v1.routers.tasks import (
    get_board_repository,
    get_task_repository,
    get_template_repository,
)
from app.core.config import Settings
from app.core.deps import (
    clear_context_cache,
    get_agency_repository,
    get_audit_repository,
    get_invite_repository,
    get_platform_repository,
    get_stats_repository,
    get_user_repository,
    set_claims_manager,
    set_token_verifier,
)
from app.main import create_app
from tests.fakes import (
    FakeAgencyRepository,
    FakeApprovalRepository,
    FakeAuditRepository,
    FakeBoardRepository,
    FakeClaimsManager,
    FakeClientRepository,
    FakeDailyReportRepository,
    FakeInviteRepository,
    FakeInvoiceRepository,
    FakeMetricRepository,
    FakeMonthlyReportRepository,
    FakeNotificationRepository,
    FakePlatformRepository,
    FakePresenceRepository,
    FakeServiceRepository,
    FakeStatsRepository,
    FakeTaskRepository,
    FakeTaskTemplateRepository,
    FakeTimeEntryRepository,
    FakeTokenVerifier,
    FakeUserRepository,
    make_agency_doc,
    make_user_doc,
)


class TestEnv:
    def __init__(self, app, client, verifier, claims, users, agencies, invites, audit, platform,
                 clients=None, services=None, tasks=None, board=None, templates=None,
                 presence=None, notifications=None, approvals=None, metrics=None, reports=None,
                 time_entries=None, stats=None):
        self.app = app
        self.client = client
        self.verifier = verifier
        self.claims = claims
        self.users = users
        self.agencies = agencies
        self.invites = invites
        self.audit = audit
        self.platform = platform
        self.clients = clients
        self.services = services
        self.tasks = tasks
        self.board = board
        self.templates = templates
        self.presence = presence
        self.notifications = notifications
        self.approvals = approvals
        self.metrics = metrics
        self.reports = reports
        self.time_entries = time_entries
        self.stats = stats
        # Unique per-env XFF so slowapi rate-limit buckets never collide across tests.
        self.ip = f"10.{uuid.uuid4().int % 200}.{uuid.uuid4().int % 200}.{uuid.uuid4().int % 200}"

    def headers(self, token: str | None = None) -> dict[str, str]:
        h = {"X-Forwarded-For": self.ip}
        if token:
            h["Authorization"] = f"Bearer {token}"
        return h

    def register_user(
        self,
        uid: str,
        *,
        role: str | None = None,
        agency_id: str | None = None,
        email: str | None = None,
        email_verified: bool = True,
        create_doc: bool = True,
        **doc_extra,
    ) -> str:
        """Issue a token; optionally pre-create the profile doc + claims."""
        token = self.verifier.issue(
            uid,
            email=email,
            email_verified=email_verified,
            role=role,
            agency_id=agency_id,
        )
        if create_doc and role:
            self.users.store[uid] = make_user_doc(
                uid, agency_id=agency_id, role=role, email=email or f"{uid}@example.com", **doc_extra
            )
        if role and agency_id:
            self.verifier.set_claims_for(token, role, agency_id)
        return token

    def add_agency(self, agency_id: str, **kwargs) -> dict:
        doc = make_agency_doc(agency_id, **kwargs)
        self.agencies.store[agency_id] = doc
        return doc


@pytest.fixture
def env() -> TestEnv:
    settings = Settings(_env_file=None, app_env="test", docs_enabled=True)
    app = create_app(settings)

    verifier = FakeTokenVerifier()
    claims = FakeClaimsManager(verifier)
    users = FakeUserRepository()
    agencies = FakeAgencyRepository()
    invites = FakeInviteRepository()
    audit = FakeAuditRepository()
    platform = FakePlatformRepository()
    clients = FakeClientRepository()
    services = FakeServiceRepository()
    tasks = FakeTaskRepository()
    board = FakeBoardRepository()
    templates = FakeTaskTemplateRepository()
    presence = FakePresenceRepository()
    notifications = FakeNotificationRepository()
    approvals = FakeApprovalRepository()
    metrics = FakeMetricRepository()
    reports = FakeDailyReportRepository()
    time_entries = FakeTimeEntryRepository()
    stats = FakeStatsRepository()
    app.dependency_overrides[get_stats_repository] = lambda: stats
    invoices = FakeInvoiceRepository()
    app.dependency_overrides[get_invoice_repository] = lambda: invoices
    monthly_reports = FakeMonthlyReportRepository()
    app.dependency_overrides[get_monthly_report_repository] = lambda: monthly_reports
    app.dependency_overrides[get_metric_repository] = lambda: metrics
    app.dependency_overrides[get_daily_report_repository] = lambda: reports
    app.dependency_overrides[get_time_entry_repository] = lambda: time_entries

    app.dependency_overrides[get_approval_repository] = lambda: approvals

    app.dependency_overrides[get_template_repository] = lambda: templates
    app.dependency_overrides[get_presence_repository] = lambda: presence
    app.dependency_overrides[get_notification_repository] = lambda: notifications

    app.dependency_overrides[get_task_repository] = lambda: tasks
    app.dependency_overrides[get_board_repository] = lambda: board
    app.dependency_overrides[get_client_repository] = lambda: clients
    app.dependency_overrides[get_service_repository] = lambda: services
    from app.core.deps import get_default_service_repository, get_default_template_repository

    app.dependency_overrides[get_default_service_repository] = lambda: services
    app.dependency_overrides[get_default_template_repository] = lambda: templates
    app.dependency_overrides[get_user_repository] = lambda: users
    app.dependency_overrides[get_agency_repository] = lambda: agencies
    app.dependency_overrides[get_invite_repository] = lambda: invites
    app.dependency_overrides[get_audit_repository] = lambda: audit
    app.dependency_overrides[get_platform_repository] = lambda: platform
    set_token_verifier(verifier)
    set_claims_manager(claims)
    clear_context_cache()

    client = TestClient(app, raise_server_exceptions=False)
    test_env = TestEnv(app, client, verifier, claims, users, agencies, invites, audit, platform,
                       clients, services, tasks, board, templates, presence, notifications,
                       approvals, metrics,
                       reports, time_entries, stats=stats)
    try:
        yield test_env
    finally:
        app.dependency_overrides.clear()
        set_token_verifier(None)
        set_claims_manager(None)
        clear_context_cache()
