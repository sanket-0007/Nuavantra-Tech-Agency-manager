# Backup & restore drill (Nuavantra Tech)

Phase-4 deliverable per `SECURITY.md` §3. Keep this under two pages; run the
drill once per release candidate.

## What the export contains

`POST /export/agency` (owner only, **requires re-authentication**, rate
limited to 10/hour, audited as `agency.exported`) returns:

| key | source |
| --- | --- |
| `agency` | agency profile incl. `customStatuses` |
| `employees` | `users` for this agency |
| `clients`, `services`, `tasks`, `taskTemplates`, `metrics`, `dailyReports`, `timeEntries`, `invoices` | subcollections of `agencies/{id}` |
| `monthlyReportPlans` | `agencies/{id}/monthlyReports` |

`format=json` → one JSON document; `format=csv` → one CSV per collection
(with formula-injection protection). Personal export: `POST /export/self`
(same re-auth + limits, audited as `privacy.exported`).

**Known limitations**: task comment subcollections and presence data are not
exported; timestamps are restored as ISO-8601 strings exactly as exported.

## Re-authentication

The endpoint accepts only ID tokens whose Firebase `auth_time` claim is
&lt; 15 minutes old. Clients reauthenticate with the account password
(`reauthenticateWithCredential`) and force-refresh the token before calling.

## The drill (staging project only)

1. **Export** — as owner: Settings → Data export → *Export JSON* (or
   `curl -X POST .../export/agency -H "Authorization: Bearer $TOKEN"
   -d '{"format":"json"}'` after a fresh sign-in).
2. **Dry-run restore** (default, reads only — writes nothing):

   ```sh
   cd backend
   FIRESTORE_EMULATOR_HOST=127.0.0.1:8080 \
     .venv/bin/python scripts/restore_agency.py /path/export.json
   ```

   Review the report: `wouldCreate`, `wouldSkipExisting`, per-collection
   counts. **Nothing is written in this mode.**
3. **Apply** (additive; never overwrites existing docs):

   ```sh
   .venv/bin/python scripts/restore_agency.py /path/export.json --apply --yes
   ```

   `--apply` without `--yes` is refused (exit 2); `--apply` against a
   `production` project is refused (exit 3); restoring into a fresh agency
   id: `--target-agency ag-new` (ownership field dropped).
4. **Verify** — sign in as the restored owner, spot-check clients, tasks,
   invoices and a monthly report; run `make test-rules test-integration`.
5. **Record** — note date, export filename and the dry-run report counts in
   the release notes.

## Agency deletion & privacy export

- Owners request deletion at Settings → Danger zone
  (`POST /agencies/me/deletion-request`, confirm by typing the agency name,
  rate limited 3/hour, audited). Nothing is deleted by the request itself —
  it is queued for platform review; `DELETE` cancels it.
- Any member can download their personal data at Settings → Data export
  (*Download my data*, `POST /export/self`).
