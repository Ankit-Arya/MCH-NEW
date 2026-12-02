# MCH APK distribution (not Google Play)

This change adds **Download Android App (APK)** to the login screen and authenticated sidebar.

## Storage and route
- Server: `~/MCH-NEW/apk-releases/mch_Ver002.apk`
- Browser: `https://<MCH-host>/downloads/mch_Ver002.apk`
- Docker: a read-only bind mount from `./apk-releases` into the frontend Nginx container's `/usr/share/nginx/html/downloads` directory.
- This download is intentionally available without a web login to help users install the mobile client. Anyone who can reach the MCH website can download the APK.
- Nginx serves it with the Android APK MIME type and Content-Disposition attachment; nonexistent downloads return 404 rather than the Vue index page.
- `apk-releases/` is excluded from Git; do not commit APK binaries, credentials, UAT data, or private keys.

## Supplied release
File: `mch_Ver002.apk` (57,221,191 bytes)
SHA-256: `06f076cdbb565c53948335c8dfd2b0f25de7c44e886a54a2c9c15b0edf6ffc8e`

The uploaded ZIP/APK structure was checked. An APK v2 signing block is present; signing-certificate trust and installation behavior have NOT been independently verified.

## Server installation
Run these steps on the **Ubuntu MCH server**. The APK must first be transferred from a trusted copy to the indicated host directory using SFTP/WinSCP/SCP or a managed transfer channel.

```bash
cd ~/MCH-NEW
git fetch origin
git status -sb
git pull --ff-only origin master
mkdir -p apk-releases
# Place mch_Ver002.apk in ~/MCH-NEW/apk-releases/ via secure transfer.
sha256sum apk-releases/mch_Ver002.apk
# Must equal 06f076cdbb565c53948335c8dfd2b0f25de7c44e886a54a2c9c15b0edf6ffc8e
chmod 644 apk-releases/mch_Ver002.apk
sudo docker compose config --quiet
sudo docker compose build frontend
sudo docker compose up -d --no-deps --no-build frontend
sudo docker compose ps frontend
curl -kI https://127.0.0.1/downloads/mch_Ver002.apk
```

The desired HTTP response is 200, Content-Type application/vnd.android.package-archive and attachment filename mch_Ver002.apk.

Verify integrity end to end if desired:

```bash
curl -kfsSL https://127.0.0.1/downloads/mch_Ver002.apk -o /tmp/mch-apk-verify.apk
sha256sum /tmp/mch-apk-verify.apk
rm /tmp/mch-apk-verify.apk
```

This is **frontend-only**: it requires no Alembic migration, no backend restart, no PostgreSQL operations and no user-data changes. Keep `mch_postgres` and `mch_minio` intact.

For future APK versions, publish a separately versioned filename and update the two Vue links and the exact-match frontend Nginx route, then rebuild only `frontend`. If you want a fixed latest-download URL, implement it with an explicit release-management policy rather than silently replacing older versioned binaries.

Android users may be asked for per-browser permission to install apps from outside the Play Store; follow corporate device and app-signing policies. An APK cannot be safely assumed to point at the correct MCH server without testing it on a device.
