# MCH-NEW - Replace email password reset with username/current/new-password change

This is an **incremental patch** for the MCH-NEW admin monitor / CAPTCHA / password-reset package provided previously. It contains ONLY six replacement source files, one new test, and this README. Extract at the **MCH-NEW repository root**, preserving folders. It assumes that previous patch is already installed.

## Behavior

- At **Login > Change password**, enter **username, current password, new password, confirm new password, and the first-party CAPTCHA**. Username remains mandatory; email is not used.
- Backend checks the current password before changing anything. The new password must be different, at least 10 characters, include 2 types of characters (letters, digits, symbols), and be <=72 UTF-8 bytes (current bcrypt hashing limit).
- Rate limiting is applied through the existing Redis instance. CAPTCHA is one-time and required on every request.
- On success, existing refresh sessions and prior access tokens are invalidated using the existing `user_security_states` table. User signs in again using the new password.
- Failed attempts never log submitted passwords. Successful changes are visible in the admin activity audit log.
- No email, email link, SMTP connection, or third-party API is used.
- This is **change password**, not **forgotten-password recovery**. If the current password is unavailable, an admin can reset it using the existing Users administration functionality. Do not allow an unauthenticated reset without proof of identity.

## Apply locally (PowerShell)

1. Make a backup/commit of your local modifications. Extract this ZIP into your current MCH-NEW root, overwriting same-named files.
2. From the project root run:

   ```powershell
   docker compose up -d --build api frontend worker scheduler
   docker compose ps
   docker compose logs --tail=80 api
   ```

3. Open Login > Change password. Test with a disposable test account. After a successful change, verify the old password fails, the new password succeeds, and an existing browser token is rejected.
4. If you have an environment with all backend test dependencies, run:

   ```powershell
   docker cp .\tests\test_change_password_no_email.py mch_api:/tmp/test_change_password_no_email.py
   docker compose exec api python -m pytest /tmp/test_change_password_no_email.py
   ```

   The `docker cp` command is needed because `tests/` lives at the project root while the API container mounts only `backend/` at `/app`.

## Database compatibility

- **No new migration is needed** if you have already applied the previous monitoring/security migration (`0005_admin_monitoring_security`). The existing user-security-state table is reused.
- The previous migration may have created the now-unused `auth_password_resets` table. It is deliberately **not dropped** or changed here to avoid schema migrations and potential data loss; no endpoint reads or writes it. It can be removed later using a separately reviewed migration.
- Previous `MCH_SMTP_*` environment variables are ignored; you may remove them from your private environment safely.

## Scope

Only the username/password-change feature is changed. Admin monitoring and CAPTCHA behavior is preserved. No files are pushed, deployed, or modified in GitHub.
