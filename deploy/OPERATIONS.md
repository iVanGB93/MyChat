# Production maintenance

## Deploy Django

Railway runs the `MyChat` Django service on Railpack. The named partial in
`.railway/railway.ts` manages this service and leaves its variables under
Railway control. Use `npm ci --prefix .railway` to install the IaC SDK, then
review `railway config plan` before applying configuration.
Railpack installs `requirements.txt` using Python 3.13. Its `railpack.json`
copies the checked-in constraints into the install step.

The production Worker and Beat services were retired. Scheduled legacy
delivery retries, retention jobs, and automatic Django backups are no longer
run. The current AoN network handles delivery independently. Existing Django
records and previously stored backups are preserved.

`/health/` is process liveness; `/ready/` checks PostgreSQL and both Redis uses,
returns 503 on failure, and is the Railway deployment readiness probe.
Secure cookies and a short HSTS policy are enabled outside DEBUG. The health
probes are exempt from HTTPS redirection.

## Store updates

Android already queries Google's native Play in-app update API. The legacy
version-policy endpoint stays available, with an empty `latest` field; old
clients fall back to their installed version. `APP_LATEST_VERSION` is ignored
and can be removed from Railway. No release-number updates are needed.
Keep `APP_MIN_SUPPORTED_VERSION` only for exceptional compatibility cutoffs.
Play eligibility depends on account, installation source, device, and rollout.
Sideloaded builds without Play support no longer get optional server prompts.
iOS store discovery remains future work when the iOS app is published.

## Manual database backups

Create a dedicated **private** Spaces bucket, without CDN or public bucket
policy. Never use the media bucket. Set `BACKUP_SPACES_BUCKET` in the backup
runtime, and use bucket-limited `BACKUP_SPACES_ACCESS_KEY` and
`BACKUP_SPACES_SECRET_KEY`. Do not replace the media credentials. Database
archives contain sensitive account data. The command probes anonymous access
using a harmless private sentinel before uploading any archive. Sentinel files
are deliberately retained; no automated deletion is enabled.

When a manual backup is needed, use an authorized environment with access to
the production database, the private Spaces bucket, and matching PostgreSQL
client tools. Run:

    python manage.py backup_database

The command takes a consistent logical snapshot, verifies its archive listing,
uploads privately, checks object size/checksum metadata, and removes only its
own temporary local files. It never prunes remote archives or alters the DB.
Successful upload is **not** proof of successful restore.

To verify restorability, download the archive securely, verify its
SHA-256 against metadata, restore with `pg_restore --exit-on-error --no-owner
--no-acl` into a NEW isolated PostgreSQL database, and compare migration and
table counts. Never run a restore command against the production database.
Record restore evidence. Database archives do not include media object contents.

### Restore evidence — 2026-09-13

The production Worker created a private archive in `axonic-private-backups`:
`postgres/2026/09/13/062137-01acc5f0ed2a4ac89ea82f887877b3ce.dump`.
Downloaded size: 15,059,731 bytes. The downloaded SHA-256 matched the stored
metadata. Anonymous access to the uploaded archive was denied.

The downloaded archive restored successfully with `--exit-on-error` into a
temporary PostgreSQL cluster inside the Worker, using a private Unix socket
and no TCP listener. All 30 public tables were readable (2,035 rows total),
including 17 users, 50 chat rooms, and 41 media records. All 56 migration
records matched production. These are snapshot counts, not ongoing totals.
The test PostgreSQL process was stopped; production was not restored over.

Worker and Beat were deployed with `DATABASE_BACKUPS_ENABLED=true`. The live
Beat settings showed the 08:00 UTC schedule and the live Worker registered
the task. A queue-dispatched test (`3d76f150-436c-42bf-b599-eb2d92074bed`)
succeeded in 2.26 seconds, creating a second verified archive at
`postgres/2026/09/13/063151-2840e6d6b9be4da9b1e07c1e84b026f2.dump`.
This verifies queue execution; the first clock-triggered daily run has not
yet occurred as of this setup check.
