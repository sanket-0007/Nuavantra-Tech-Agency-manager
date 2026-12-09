#!/usr/bin/env python3
"""Bootstrap a Nuavantra Tech superAdmin account.

THERE IS NO API ENDPOINT THAT CAN CREATE OR PROMOTE A superAdmin.
This local script is the ONLY path, and it must be run by the platform operator
with the Firebase service account (or against local emulators).

Usage:
    python scripts/create_superadmin.py --email operator@nuavantra.tech
    python scripts/create_superadmin.py --email op@nuavantra.tech --project nuavantra-prod
    USE_FIREBASE_EMULATORS=true python scripts/create_superadmin.py --email dev@nuavantra.tech

After running, sign in at /nuavantra-admin/login and complete TOTP 2FA
(superAdmin TOTP is mandatory — the platform API rejects requests without it).
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

# Allow running as a plain script from backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.firebase import get_auth_admin, get_firestore_client  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Create/promote a superAdmin (local script only).")
    parser.add_argument("--email", required=True, help="Email of the superAdmin account")
    parser.add_argument("--project", default=None, help="Firebase project id (default: from env)")
    parser.add_argument(
        "--demote-existing",
        action="store_true",
        help="Also remove superAdmin claims from other users of this project",
    )
    parser.add_argument(
        "--create-with-password",
        default=None,
        metavar="PASSWORD",
        help="If no Auth user exists yet, create one (email verified) with this password. "
        "Intended for local/emulator bootstrap; prefer the normal signup flow in production.",
    )
    parser.add_argument(
        "--enroll-totp",
        action="store_true",
        help="Enroll and verify a TOTP secret now (prints the secret once) so the "
        "superAdmin can sign in without a browser setup step.",
    )
    args = parser.parse_args()

    settings = get_settings()
    project = args.project or settings.firebase_project_id
    email = args.email.strip().lower()

    auth = get_auth_admin()
    db = get_firestore_client()

    # 1. Find or fail — the account must already exist in Firebase Auth
    #    (create it via the normal signup flow first, verify the email, then run this).
    try:
        user = auth.get_user_by_email(email)
    except Exception:
        if not args.create_with_password:
            print(
                f"ERROR: no Firebase Auth user with email {email!r}.\n"
                "Sign up through the normal flow first (verify the email), then re-run this script."
            )
            return 1
        user = auth.create_user(
            email=email, password=args.create_with_password, email_verified=True
        )
        print(f"  created verified Auth user {email!r} (--create-with-password)")

    if not user.email_verified:
        print("ERROR: email is not verified for this user. Verify it first.")
        return 1

    # 2. Optional hygiene: strip superAdmin from everyone else
    if args.demote_existing:
        for u in auth.list_users().iterate_all():
            if (u.custom_claims or {}).get("role") == "superAdmin" and u.uid != user.uid:
                auth.set_custom_user_claims(u.uid, {"role": None, "agencyId": None})
                print(f"  demoted previous superAdmin: {u.email}")

    # 3. Set claims (backend-side claim writes only happen here for superAdmin)
    auth.set_custom_user_claims(user.uid, {"role": "superAdmin", "agencyId": None, "disabled": False})

    # 4. Upsert the profile document (top level, no agency)
    doc_ref = db.collection("users").document(user.uid)
    now = datetime.now(UTC)
    existing = doc_ref.get()
    payload = {
        "id": user.uid,
        "email": email,
        "displayName": (existing.to_dict() or {}).get("displayName") or email.split("@")[0],
        "role": "superAdmin",
        "agencyId": None,
        "status": "active",
        "permissions": {},
        "emailVerified": True,
        "mfaEnabled": False,
        "mfaSecretEncrypted": None,
        "mfaRecoveryHashes": [],
        "mfaVerifiedAt": None,
        "updatedAt": now,
        "schemaVersion": 1,
        "isDeleted": False,
        "createdBy": "create_superadmin.py",
    }
    if not existing.exists:
        payload["createdAt"] = now
    doc_ref.set(payload, merge=True)

    # 5. Audit (append-only)
    log_id = db.collection("platformAuditLogs").document().id
    db.collection("platformAuditLogs").document(log_id).set(
        {
            "id": log_id,
            "actorUid": "create_superadmin.py",
            "actorRole": "system",
            "action": "superadmin.bootstrapped",
            "targetType": "user",
            "targetId": user.uid,
            "agencyId": None,
            "metadata": {"email": email, "project": project},
            "createdAt": now,
            "schemaVersion": 1,
        }
    )

    if args.enroll_totp:
        import pyotp

        from app.core.deps import get_audit_repository, get_user_repository
        from app.services.mfa_service import MfaService

        mfa = MfaService(get_user_repository(), get_audit_repository())
        setup = mfa.setup(uid=user.uid, role="superAdmin", agency_id=None)
        mfa.verify(
            uid=user.uid,
            role="superAdmin",
            agency_id=None,
            code=pyotp.TOTP(setup.secret).now(),
        )
        # Leave the session "not fresh" so the FIRST login still exercises the
        # MFA gate (the gate's challenge is what marks it fresh).
        get_user_repository().update(user.uid, {"mfaVerifiedAt": None})
        print(f"  TOTP enrolled. SECRET={setup.secret}")

    print(f"\nOK: {email} is now superAdmin in project {project}.")
    print("Next steps:")
    print("  1. Sign in at /nuavantra-admin/login")
    print("  2. Complete TOTP 2FA setup immediately (required for superAdmin)")
    print("  3. Approve pending agencies from the platform panel")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
