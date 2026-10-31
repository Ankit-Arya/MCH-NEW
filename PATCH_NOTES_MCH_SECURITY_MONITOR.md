# MCH-NEW: Admin monitoring, password reset, and first-party CAPTCHA

**Baseline:** `Ankit-Arya/MCH-NEW`, GitHub `master`, inspected 30 October 2026.
**Deliverable:** This ZIP contains only new files and complete replacements of modified files, preserving repository-relative paths. No files were deployed, committed, or pushed.

## Apply to local checkout

1. Back up your local working tree. Extract this ZIP **into your MCH-NEW repository root**, preserving directory structure and overwriting the matching files.
2. Ensure PostgreSQL and Redis from your existing local stack are running. The login CAPTCHA **requires Redis**; it fails closed when Redis is unreachable.
3. With the backend environment configured, run `cd backend && alembic upgrade head`. This creates the new monitoring/security tables and captures subsequent inserts/updates/deletes on *existing* PostgreSQL `public` business tables. **Do not run on production until locally validated.**
4. Restart the local backend and frontend. No new Python dependencies or frontend packages are required (existing `redis`, `Pillow`, `Vue` and `axios` are reused).
5. Configure SMTP settings **as environment variables visible to the backend process** to enable self-service email delivery (e.g. in a Compose environment block or in the backend's **untracked** `.env` file parsed by pydantic-settings):

   ```dotenv
   MCH_PUBLIC_URL=http://localhost:5173
   MCH_SMTP_HOST=mail.example.internal
   MCH_SMTP_PORT=587
   MCH_SMTP_USER=your_smtp_account
   MCH_SMTP_PASSWORD=your_smtp_password
   MCH_SMTP_FROM=no-reply@example.internal
   ```

   Port 587 uses STARTTLS; port 465 uses TLS-on-connect. SMTP fields are **not** provided with live credentials. `MCH_PUBLIC_URL` must be the actual frontend origin. Existing users require a registered email address. If SMTP is not configured, the forgot-password endpoint intentionally returns a generic response but **does not send any email**; existing admin-managed password resets remain available.
6. Admin users (`SUPER_ADMIN`, `HK_CELL_ADMIN`) land on `/admin/monitor` after sign-in. Other users land on the usual dashboard. The admin panel is also directly accessible at `/admin/monitor` with an admin login; a small admin-only shortcut links back to it from other pages.
7. Test locally (from `backend/`): `python -m pytest ../tests/test_monitor_security.py`. Test the flows manually on a **disposable local database copy** before server deployment.

## Included capabilities

- **Live admin monitoring**: auto refresh every 3 seconds; active users (90-second heartbeat window), recent authenticated page visits, the existing application audit actions, and DB change events. API is admin-only. The DB journal captures changes from app writes and direct DB clients on tables present when the migration ran. Only table, operation, record ID and *changed field names* are displayed, never old/new column values. Actions performed outside the authenticated web session are labelled `System / DB client`. Online user presence is approximate and is per user account, not per browser tab.
- **Password reset**: `Forgot your password?` form using the user's registered email, 15-minute single-use random token stored as SHA-256 digest, 2-minute per-account mail cooldown, request rate limiting, session revocation, and immediate invalidation of previously issued access tokens. Email delivery uses your own SMTP configuration, not an external API. Never expose reset links in frontend logging.
- **Custom first-party CAPTCHA**: randomized PNG served by MCH backend, Redis-backed 3-minute expiry and one-time verification, regenerated after each attempt. No reCAPTCHA or external CAPTCHA API.

## Monitoring scope and cautions

- Database triggers track **new commits from the time the migration runs**. They do not reconstruct historical DB changes. The app's existing `audit_logs` provide past application actions.
- Trigger installation covers existing `public` tables; after adding further tables in later migrations, attach `mch_audit_change` to them. It excludes security tables, audit logs, session tokens, presence and migration metadata to avoid recursion and sensitive data handling.
- It is a **3-second near-real-time polling view**, not a database packet sniffer or a WebSocket channel. It tracks actions explicitly logged by the app and navigation changes; it does not capture every mouse click or every SQL SELECT.
- For production, establish a retention schedule and monitor DB growth. Example monthly maintenance SQL: `DELETE FROM db_change_events WHERE created_at < NOW() - INTERVAL '30 days';` Run after backup under an authorized DBA account. The trigger can increase write latency on very active tables, so load-test with realistic inspections first.
- Never commit real SMTP secrets or any `.env` containing secrets. Do not share account email values, password hashes, bearer tokens, reset tokens, or row content in monitoring; the UI intentionally omits them. Only admins can view the feed.

## Local test checklist

- Test admin/non-admin page and API access to `/admin/monitor`.
- Log in with correct/incorrect CAPTCHA and test reusing an image or waiting 3 minutes.
- Verify incorrect passwords, repeated attempts and login rate limits.
- Register a user with test SMTP-accessible email, request reset, use the emailed link once; verify expiry, repeated use and all old sessions invalidated.
- Perform inspection create/update/delete in the local app and inspect `db_changes`, alongside pre-existing `audit_logs` actions.
- Update a local database row using psql and verify it appears as `System / DB client`.
- Open two authenticated browsers and compare current-page presence; verify offline users disappear after about 90 seconds.
- Validate backend migration upgrade + app workflows with your actual local DB schema; this ZIP was checked statically, **not run against your database**.

## Rollback

Restore the original modified files from your own backup, remove new files, and run `alembic downgrade 0004_repair_inspection_media_entry_link` **only on your disposable test DB** if you need to reverse the schema. Downgrade removes the new journal/reset tables and their data. **Never run rollback on production without a backup and change approval.**
