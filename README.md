# Personal Garmin Coach — version 0.1

A local, read-only starter kit for one person's Garmin data. It uses the official Garmin Connect Personal API, SQLite, a local HTML report, and a read-only MCP server. No Garmin password required. No paid fitness connector required for this local program. ChatGPT connection eligibility, internet access and possible platform charges are separate.

## 1. Setup (Windows 11)
1. Install Python 3.12 or 3.13 from https://www.python.org/downloads/ (select Add Python to PATH).
2. Extract this ZIP into a private folder, not a cloud-shared folder. Open that folder, type `powershell` in Explorer's address bar, press Enter.
3. Run these commands one at a time:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v
```

macOS/Linux: use `python3 -m venv .venv` and `.venv/bin/python` in place of `.\.venv\Scripts\python.exe` throughout. Python 3.12+ recommended. The core sync and dashboard need only the Python standard library; FIT and MCP functionality need the dependencies.

## 2. Official Garmin API key
Open https://connect.garmin.com/ in a browser. Profile & Account → Settings → Personal API Key → Create Key. Accept the terms, choose an expiration period (up to a year if available), and copy the key to a password manager. Never post it in ChatGPT, screenshots, source files or a shared repository. If the menu is missing, stop and check eligibility with Garmin. This kit does not use unofficial Garmin login endpoints.

Official setup: https://developer.garmin.com/gc-developer-program/personal/personal-api/
Official endpoint documentation: https://developer.garmin.com/gc-developer-program/personal/swagger-docs/
Official Python reference client: https://github.com/garmin/connect-personal-api-python

## 3. First sync

```powershell
.\.venv\Scripts\python.exe coach.py sync --days 7
.\.venv\Scripts\python.exe coach.py status
.\.venv\Scripts\python.exe coach.py dashboard
```

Enter your key only in the hidden terminal prompt. The script exchanges the key for a short-lived bearer token and keeps both in process memory. The SQLite database is created in `private/garmin.sqlite3`; open `private/dashboard.html` in your browser. The report shows 12 weeks of running totals and health coverage. It is a static local report, not a live online dashboard. Regenerate it after each sync. Repeat imports update the same API activity IDs rather than creating duplicates. A failed sync may have committed some records: check status and rerun the relevant dates. HTTP 429 means stop and retry later; 401/403 means check key/permissions/expiry; 404 health endpoints are treated as unavailable (not zero). Do not assume absent data means a rest day.

## 4. Historical data
Start with activities (fewer API calls), e.g. replace the date with the beginning of your running history:

```powershell
.\.venv\Scripts\python.exe coach.py sync --start 2024-01-01 --activities-only
.\.venv\Scripts\python.exe coach.py sync --start 2026-11-01 --end 2026-11-30
```

Backfill health history in monthly blocks. The kit makes up to six health requests per day and pauses briefly between successful calls; do not run multiple concurrent syncs. API history availability and rate limits are controlled by Garmin. The code stores raw JSON responses for each metric/day, not every possible Garmin metric. Training readiness, proprietary training status/load, race predictions and exact HR zone times are not implemented. Some daily responses may not contain all expected fields.

For an independent archive, request Export Your Data from https://www.garmin.com/account/datamanagement/ (official guidance: https://support.garmin.com/en-SG/?faq=W1TvTPW8JZ6LfJSfK512Q8). Garmin emails a link. Save the ZIP securely. Optional fallback for activity sessions not returned by the API:

```powershell
.\.venv\Scripts\python.exe coach.py import-fit "C:\Users\YourName\Downloads\garmin-export.zip"
```

Run API history first. The fallback imports FIT activity session summaries, including nested ZIPs, but does not import archive wellness JSON or full FIT time series. Archive timestamps are UTC; API summaries use local date. It matches exact UTC starts against existing API records and deduplicates identical FIT content; other duplicates remain possible. To avoid double counting, review archive entries before using combined totals, particularly if API records are later imported for the same sessions. Keep the original archive private. The script does not extract archive files to arbitrary paths. Some large/unreadable files are skipped.

## 5. Detailed laps
Get a Garmin activity ID from the MCP activity list, or from the activity's Garmin Connect URL. Then:

```powershell
.\.venv\Scripts\python.exe coach.py laps 123456789
```

Replace the example ID. This caches FIT lap metrics such as pace, distance, HR, power and running dynamics if recorded. This is manual per activity; per-second samples and GPS routes are not exposed. Imported FIT-only IDs do not support API downloads.

## 6. Connect to ChatGPT (only if eligible)
First check https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt. Use ChatGPT on a desktop browser. Business and Enterprise/Edu support full MCP subject to workspace controls; Pro supports read/fetch custom servers per the FAQ. Do not assume your plan has this feature. If Plugins → + → Add custom MCP server is unavailable, the local data system still works but cannot attach directly to this chat via this method.

Do NOT expose the local server on a public port or an unauthenticated public tunnel. Use OpenAI Secure MCP Tunnel if available for your account/workspace. It is outbound-only and requires a Platform tunnel ID, runtime API key, and appropriate permissions. The official instructions are https://developers.openai.com/api/docs/guides/secure-mcp-tunnels. Follow them to create the tunnel, download the supported tunnel-client and configure a local stdio profile. The command the tunnel client should run is (use your absolute paths):

```text
C:\GarminCoach\.venv\Scripts\python.exe C:\GarminCoach\server.py
```

Or on macOS/Linux: `/absolute/path/.venv/bin/python /absolute/path/server.py`. The server uses the database relative to its own file; no Garmin key is necessary for MCP read access. Run `tunnel-client help quickstart`, then use the official documented `init`, `doctor --profile ... --explain` and `run --profile ...` workflow. Set the runtime key locally as instructed by OpenAI, not in chat or command arguments. Keep the client and computer running while querying. The server is stdio-only; no local HTTP port is required. In ChatGPT: Plugins → + → Add custom MCP server → Tunnel → select the tunnel → configure authentication and approve → create as plugin. Workspace/tunnel association and plan eligibility may block this; the local package does not provision a Platform account, tunnel or OAuth service.

Example tests in ChatGPT:
- Use Personal Garmin Coach to report data_coverage.
- Show my weekly running mileage for the last eight weeks and note missing coverage.
- Compare runs of 8–12 miles at similar heart rates and elevations, and state the limitations.
- Compare HRV and resting HR before, during and after my ten-marathon challenge; do not infer readiness from missing values.

The MCP server exposes five read-only tools: data_coverage, running_activities (paginated), weekly_running, recovery_data (31-day max per call; strips common identifying fields and truncates large arrays), run_laps. No raw location routes or credentials are passed intentionally. Activity names can still contain personal information. Connecting permits selected health data to be sent to ChatGPT under its data controls. Do not install it on a shared/employer workspace unless appropriate and authorised.

## 7. Ongoing updates
Run `coach.py sync --days 3` each day to refresh recent records, including late Garmin updates. To automate, use Windows Task Scheduler or cron on your own computer. The script accepts `GARMIN_PERSONAL_API_KEY` as a process environment variable for unattended execution. Use an OS credential manager or private secret manager to inject it into the process; do not put the key in a .bat file, shell history, plaintext scheduled command or cloud drive. Use the full Python/script paths and run under your own account. Revoke the key in Garmin Connect when no longer needed. The computer must be running for sync and tunnel access. Keep backups of the database in encrypted private storage (copy when no sync is running). The server itself is read-only with respect to Garmin; it does not automatically sync or write workouts.

## 8. If custom MCP is unavailable
The free existing Fitness AI Connector can still provide recent data directly in ChatGPT. For deeper history, use this kit locally and upload only relevant report data to a private conversation, or consider a paid connector with extended history and import features. A separate application using the OpenAI API is another option (separate billing and secure integration required; not included in this kit). No ChatGPT subscription upgrade guarantees tunnel permissions.

## Test status and scope
Two local unit tests using simulated Garmin responses passed: repeated sync/deduplication, health persistence, conversion to miles, weekly aggregation, HTML generation and date validation. Both Python scripts compile. Live API calls, FIT parsing against real files, MCP dependency installation and end-to-end ChatGPT connection have not been tested here. This is a starter implementation, not a production-tested medical or fitness assessment system. A real account may return different JSON shapes; check coverage and samples against Garmin Connect before relying on analysis. Do not treat wearable metrics as medical clearance.
