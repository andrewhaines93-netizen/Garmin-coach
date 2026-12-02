# Tablet-first Garmin Coach — private cloud VM

This bundle is prepared for a private Ubuntu Linux VM, not deployed yet. A browser-based VM console (for example Google Compute Engine SSH-in-browser) lets you administer it from a tablet. A VM with persistent disk, outbound HTTPS, and no public application ports is required. Hosting and OpenAI API/tunnel billing may apply. Do not purchase until ChatGPT custom MCP access is confirmed. A provider's browser-based SSH connection must be secured according to its documentation. Do not use a shared employer account.

## 1. Confirm ChatGPT access before hosting
Open ChatGPT in Chrome desktop mode, Plugins → + → Add custom MCP server. If unavailable, stop: the existing Garmin connector is a simpler alternative. Check https://platform.openai.com/settings/organization/tunnels for permission to create a tunnel. Both permissions are required. See https://developers.openai.com/api/docs/guides/secure-mcp-tunnels.

## 2. Private VM installation
Create a small Ubuntu VM with persistent encrypted disk, browser SSH, no public app ports; use the provider's secure SSH configuration. Upload the ZIP via the browser SSH upload mechanism, extract it in your private home directory, then run:

```sh
sudo apt-get update
sudo apt-get install -y python3-venv unzip
mkdir -m 700 ~/garmin-coach
unzip garmin_coach_cloud.zip -d ~/garmin-coach
cd ~/garmin-coach
bash install.sh
```

## 3. Store your Garmin key privately
Run the following in the private VM terminal. The prompt does not echo your key. Do not paste it into chat, source code, logs or shell command arguments.

```sh
cd ~/garmin-coach
umask 077
read -rsp 'Garmin API key: ' GARMIN_PERSONAL_API_KEY; echo
printf 'export GARMIN_PERSONAL_API_KEY=%q\n' "$GARMIN_PERSONAL_API_KEY" > private/garmin-secret.sh
unset GARMIN_PERSONAL_API_KEY
source private/garmin-secret.sh
.venv/bin/python cloud_sync.py
unset GARMIN_PERSONAL_API_KEY
.venv/bin/python coach.py status
```

The secret file is owner-readable only, but is not encrypted independently of the disk. A cloud secret manager is preferable for production. If live sync fails, stop and check error/status against Garmin's official documentation. Do not share your key. For historical activities, run `source private/garmin-secret.sh; .venv/bin/python cloud_sync.py 2024-01-01 --activities-only; unset GARMIN_PERSONAL_API_KEY` and adjust date. Health history should be imported in monthly blocks using coach.py sync as described in README.md. Avoid overlapping syncs. Historical availability is subject to Garmin.

## 4. Daily refresh
Once first sync succeeds, use `crontab -e` to add the following (replace USER with the actual VM username). Cron time is VM local time, commonly UTC. No key is included in the cron entry.

```cron
15 5 * * * /bin/bash -c 'cd /home/USER/garmin-coach && source private/garmin-secret.sh && .venv/bin/python cloud_sync.py' >> /home/USER/garmin-coach/private/sync.log 2>&1
```

Keep logs private; inspect for failed syncs. The SQLite database and dashboard remain on persistent disk; use encrypted backups. Download the dashboard privately via your provider's secure SSH download feature; no public web server is installed.

## 5. Connect ChatGPT
Create a tunnel in Platform settings and associate it with your ChatGPT workspace. Download the official Linux tunnel-client binary appropriate to the VM from Platform settings or https://github.com/openai/tunnel-client/releases/latest. Follow its installation instructions. In the VM shell, configure the runtime key via a hidden prompt (do not use the Garmin key):

```sh
read -rsp 'OpenAI tunnel runtime key: ' CONTROL_PLANE_API_KEY; echo
export CONTROL_PLANE_API_KEY
cd ~/garmin-coach
tunnel-client init --sample sample_mcp_stdio_local --profile garmin --tunnel-id YOUR_TUNNEL_ID --mcp-command "$PWD/.venv/bin/python $PWD/server.py"
tunnel-client doctor --profile garmin --explain
tunnel-client run --profile garmin
```

Replace YOUR_TUNNEL_ID with your actual tunnel identifier (not a secret key). Keep the process running for discovery. In ChatGPT Plugins choose Add custom MCP server → Tunnel, select it, configure authentication, review permissions and create. Test `data_coverage` and `weekly_running`. For unattended operation after this succeeds, configure tunnel-client as a supervised service following the official guide, storing its runtime key via a private secret manager. The provided package does not provision a VM, tunnel, OAuth or a public endpoint. No incoming health-data port is required.

## 6. Validation and boundaries
Core tests use fake data only; the actual API, cloud deployment, cron and tunnel must be tested with your account. The MCP server is read-only. The app retrieves supported activities and six health categories, not every Garmin metric. The dashboard is a private static report, not a remotely exposed web app. See README.md for details, FIT import, coverage and limitations. To revoke access, remove the ChatGPT plugin, stop the tunnel and revoke Garmin and OpenAI keys. Delete cloud resources if you no longer need them, after securely exporting your data.
