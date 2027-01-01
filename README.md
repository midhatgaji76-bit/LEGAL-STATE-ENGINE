# Legal State Engine

India Regulatory Impact Mapper for the DPDP Act 2023 and DPDP Rules 2025, Rule 3. The guided workflow records business information and 12 answers, extracts keyword leads from a privacy notice, and produces a preliminary, downloadable HTML report.

**Keyword match ≠ legal compliance. Missing keyword ≠ non-compliance. Preliminary results require qualified human legal review.** The analyzer uses deterministic keyword matching. It cannot verify a notice, consent journey, legal applicability or compliance.

## Windows and VS Code

Install Python 3.12.10 with the Windows installer and enable the Python launcher. Open PowerShell in the project folder. For this workspace the commands are

```powershell
Set-Location "C:\Users\mrmin\Documents\legal state engine"
$python = "C:\Users\mrmin\AppData\Roaming\uv\python\cpython-3.12.10-windows-x86_64-none\python.exe"
& $python --version
& $python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn src.api:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open http://127.0.0.1:8000 in your browser. Complete the form, upload a searchable PDF, DOCX or UTF-8 TXT up to 10 MB, and download the report. History is available in the same browser session. Use Ctrl+C to stop the server.

The commands above use the persistent Python 3.12.10 installation on this computer. If it is moved, replace the value of `$python` with the full path to a Python 3.12 interpreter. The direct virtual environment commands avoid PowerShell activation-policy changes.

## Tests

With the server stopped or in a second PowerShell terminal, from the project folder

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Optional real-browser smoke test with Microsoft Edge installed

```powershell
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe tests\smoke_browser.py
```

The smoke test starts an isolated local server and uses temporary assessment storage. It checks the form, upload, download, history and separate browser contexts.

## Legal safeguards

The registry records G.S.R. 846(E), dated 13 November 2025, and the recorded electronic publication date of 14 November 2025. The source remains subject to qualified review. Rule 3 commencement is UNKNOWN. The application does not calculate or display a confirmed commencement date for Rule 3. Findings retain UNKNOWN legal and applicability states while commencement and interpretation remain unresolved. Reported answers are separately labeled TRUE, FALSE or UNKNOWN.

Source review is disabled unless an administrator configures `LSE_REVIEWER_TOKEN`. An authorized reviewer may send the token in the `X-Reviewer-Token` header to `POST /sources/{source_id}/review` with their name and explicit confirmations. This records a human declaration. Schema validation cannot establish legal accuracy. Keep the token secret and use HTTPS outside localhost. Review the official Gazette and corrigendum before making any declaration.

Official source index: https://www.meity.gov.in/documents/act-and-policies/digital-personal-data-protection-rules-2025-gDOxUjMtQWa

## Privacy and operation

Uploaded originals are closed and discarded after extraction. Only metadata, short matching excerpts and assessment data are retained. Avoid uploading personal or confidential information. Signed, HttpOnly, SameSite=Strict cookies bind history to a browser session. Clearing cookies loses access to those records. A report can be deleted from history. Owned records expire after 30 days and are removed on the next history access. Existing legacy records without an owner are not exposed to any browser. Review and dispose of those records separately under your retention policy.

By default the private data directory is `outputs`. Set `LSE_DATA_DIR` to use another private directory. Restrict its filesystem permissions to the service account. The app creates a local `.session-key` there to preserve sessions across restarts. Alternatively set `LSE_SESSION_SECRET` to a stable random value of at least 32 bytes. Back up and protect the key. Rotating it invalidates existing sessions. Set `LSE_SECURE_COOKIE=1` when serving over HTTPS. Keep the data directory outside any public web root.

Run one server worker with the current file-backed store. Its locks coordinate threads within one process. Multiple workers or hosts require a transactional shared store. This configuration is intended for local use. Before public deployment, configure HTTPS, trusted proxy and host settings, request rate limits, resource isolation for document parsing, operational monitoring and an independent security and legal review. Disable access logs or ensure they omit sensitive query data. Do not expose the development server directly to the internet.

## API

- `POST /assess` creates a Rule 3 assessment and returns its ID.
- `POST /documents/analyze-rule3` accepts multipart fields `assessment_id` and `file`.
- `GET /assessments` lists the current session's records.
- `GET /assessments/{id}` opens a saved record.
- `GET /assessments/{id}/report` downloads the HTML report.
- `DELETE /assessments/{id}` deletes an owned record.
- `GET /sources` and `GET /sources/{id}` show source metadata.
- `GET /health` checks the service.

The legacy demonstration evaluator remains available for compatibility. The dashboard uses the Rule 3 workflow.

## Production deployment

The local file store is for development. Production uses PostgreSQL, secure cookies,
bounded document parsing, rate limits and scheduled retention. The included Dockerfile
and Render Blueprint provide a starting point for hosting. Follow
[Production deployment and operations](docs/PRODUCTION.md) for required secrets,
privacy configuration, encrypted backups, recovery and staging checks. Cloud resources
and monitoring alerts require configuration in your provider accounts.

