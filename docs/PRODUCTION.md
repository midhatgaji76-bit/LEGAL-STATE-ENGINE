# Production deployment and operations

The application supports local JSON storage for development. Production requires PostgreSQL,
an HTTPS origin, a stable session secret and operator-specific privacy information.
No cloud resources are created by these files alone.

## Render deployment

The included `render.yaml` defines a Docker web service, PostgreSQL 17 and a daily encrypted
backup cron job. These are paid resources. Review the plans, region, data residency and costs
before creating a Blueprint. The example region is Singapore. Change it before creation if
your approved hosting location differs. Render regions cannot be changed in place.

1. Push the project to a private Git repository. Never commit `.venv`, `outputs`,
   environment files, database URLs, keys or existing assessment data.
2. In Render, create a Blueprint from the repository and review the proposed resources.
3. Supply the privacy controller name, contact, actual hosting/processing locations and
   actual backup retention policy. These populate the public privacy notice. Have your
   privacy and legal advisers review the notice and source mapping before inviting users.
4. Configure a private S3 bucket with public access blocked, encryption, a lifecycle expiration
   matching the notice, and least-privilege credentials for the backup prefix. Supply
   `LSE_BACKUP_BUCKET`, `LSE_BACKUP_KEY`, `AWS_ACCESS_KEY_ID`,
   `AWS_SECRET_ACCESS_KEY` and `AWS_DEFAULT_REGION` to the cron service.
   Generate a Fernet key locally with the command below and store it in a secret manager.
5. Verify the web service reports healthy at `/ready`. Use its HTTPS URL and run an
   assessment with synthetic data. Confirm the privacy notice, download and session isolation.
6. Trigger the backup cron manually, verify the encrypted object, then restore to a separate
   empty database. Enable provider-managed database backups and check their recovery window.
7. Configure uptime alerts on `/ready`, error-rate and resource alerts, and cron failure
   notifications in your hosting and monitoring accounts. Review structured application logs
   for `request_failed`, `database_error`, `retention_failed` and `rate_limited`.

```powershell
.\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the key separately from the bucket. Preserve old keys securely while backups encrypted
with them remain. The backup job runs at 02:00 UTC daily. It encrypts a PostgreSQL custom-format
dump before uploading it. The job is intended for small databases and rejects dumps above
128 MiB. Increase capacity and use a streaming backup design before exceeding that size.
Configure bucket lifecycle expiration and monitor failed jobs. Managed PostgreSQL recovery
is an additional recovery path.

## Configuration

| Variable | Purpose |
| --- | --- |
| `LSE_ENV=production` | Enforce production settings and secure cookies |
| `DATABASE_URL` | Private PostgreSQL connection string |
| `LSE_SESSION_SECRET` | Stable random secret of at least 32 bytes |
| `LSE_SESSION_SECRET_B64` | Optional base64 encoding of an existing binary session key |
| `LSE_PUBLIC_ORIGIN` | Canonical HTTPS origin, defaults to Render's external URL |
| `LSE_TRUSTED_PROXIES` | Uvicorn trusted proxy IPs, comma separated |
| `LSE_PRIVACY_CONTROLLER`, `LSE_PRIVACY_CONTACT` | Actual operator identity and contact |
| `LSE_PRIVACY_HOSTING`, `LSE_BACKUP_RETENTION` | Actual locations and retention policy |

The Render example trusts forwarded headers from the platform proxy. Only use `*` when
direct access to the application is blocked and every incoming request passes through a
trusted proxy. Configure specific proxy addresses on other hosts. Set the canonical origin
when using a custom domain. HTTPS termination and HTTP redirection must be provided by the
hosting proxy. The app rejects non-HTTPS production requests outside health checks.

## Retention and access

Reports are scoped to a signed browser cookie. The active database deletes expired reports
hourly and refuses reads after 30 days. Users can delete their reports from history.
Backups can retain deleted data until the configured backup lifecycle expires. After restoring
an older backup, run cleanup and reapply any deletion requests recorded since that backup
before exposing the restored service. Clearing cookies loses access to reports.

Production source-review mutation is disabled. Qualified reviewers must verify official
sources, versions and commencement independently and record their findings in a reviewed
release of `legal_data/legal_sources.json`. Rule 3 remains UNKNOWN under the current guardrail.
No automated check constitutes legal approval.

Uploads are limited to 10 MB. Parsing runs in a separate process with a timeout, limited
concurrency and a stripped environment. Linux production additionally applies resource limits,
no-new-privileges and a seccomp network/process deny list. This is a defense in depth measure.
For hostile public traffic, use a separately isolated parser container or VM with a read-only
filesystem and no network access. The subprocess shares the service's OS identity.

## Backup recovery

Create a separate empty PostgreSQL database. Set `RESTORE_DATABASE_URL` to that database,
and provide the backup bucket, key and AWS credentials through a secure environment.
The PostgreSQL client major version must be at least the server's major version.

```powershell
python src/backup.py --restore-key "lse/REPLACE_WITH_BACKUP.dump.fernet" --confirm-restore
```

The restore refuses a nonempty target. Test the recovered database and retention before
switching traffic. Never use a production database as a restore test target.

## Existing local history

No local files are imported automatically. Review the target and back up the source first.
The importer skips expired and unowned records and is idempotent by assessment ID.

```powershell
python src/import_history.py --file outputs/assessment_history.json --confirm-import
```

Set `DATABASE_URL` securely in the environment before running it. Imported sessions work only
with the same signing key. For an existing binary `outputs/.session-key`, securely set
`LSE_SESSION_SECRET_B64` to its base64 encoding. Do not copy local data into the image.
Unowned legacy records cannot be safely assigned to browser sessions automatically.

## Verification

Run the normal pytest suite locally. To run PostgreSQL integration tests, set
`LSE_TEST_DATABASE_URL` to a **disposable** PostgreSQL database with permission to create
and drop test databases, and put matching `pg_dump` and `pg_restore` on PATH.
These tests perform real database creation, cleanup and restore. They use a simulated S3
bucket. Test actual S3 permissions and recovery separately in staging.

The Docker image and Render Blueprint require a Linux build and platform validation before
launch. Confirm seccomp activation, proxy headers, HTTPS, backup recovery, privacy text and
load limits in staging. Review service alerts and incident procedures with the operator.
