# FlareX SOS pilot

This bundle stays local until deployed. Use simulated incidents only. It does not notify an emergency service. A person checks FlareX and other evidence, contacts responders through an approved channel, then records the outcome.

## Connect your friend's Live SOS panel

This branch integrates with the LiveSosPanel and IntelligenceContext in martyn-in/flarex. It keeps the drawer, map, fire correlation and badges. The mobile app and the dashboard both talk to one Python service over HTTPS. The dashboard polls every five seconds while open. The phone polls every four seconds while tracking. Network delays and background suspension can extend those intervals.

1. Create a separate PostgreSQL database for the pilot. Run [schema.sql](backend/api/schema.sql) in its SQL editor with the schema owner. Use a private, TLS-enabled connection URL with a restricted database user that can SELECT, INSERT and UPDATE the two tables. Keep the tables out of public data APIs.
2. Deploy **sos-pilot/backend/** as a separate Vercel project using the Other preset with no build command. This folder has the Python function in api/index.py and the installable phone app in public/. Keep the existing Next.js project separate. A local CLI workflow from sos-pilot/backend is `npx vercel`, configure the variables below in that new project, then `npx vercel --prod`. Check the project name before publishing. Do not set SOS_LOCAL on the host.
3. Configure these variables on the **Python project only** and redeploy after changes.

| Variable | Value |
| --- | --- |
| DATABASE_URL | Private PostgreSQL URL, preferably pooled |
| SOS_SENDER_KEY | Random sender credential for pilot phones |
| SOS_OPERATOR_KEY | A different random credential for trusted reviewers |
| DASHBOARD_ORIGIN | https://flarex26.vercel.app or comma-separated exact origins including any test dashboard, no spaces or trailing slash |

Generate each credential separately with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Never commit credentials. Do not send them in URLs. Only the sender credential belongs on phones. Rotate shared keys when a participant leaves.

4. This branch already includes the changes to src/context/IntelligenceContext.tsx, src/components/panels/LiveSosPanel.tsx and src/lib/flarexPilot.ts. Deploy the Next.js dashboard from the repository root. Set the separate Python project's root directory to sos-pilot/backend.

5. On the **dashboard project**, set only `NEXT_PUBLIC_SOS_URL` to the Python project origin such as `https://your-sos-project.vercel.app` without /api/sos. Rebuild and redeploy the dashboard from this branch. With the variable unset the existing feed remains in use. With it set the panel uses Python exclusively. Do not paste the Python URL into the old HTTP Backend Setup field. The original Next.js routes remain separate and never receive the private pilot feed.
6. Open the updated dashboard at /?dashboard=1, choose **LIVE SOS**, enter the operator key and press **Connect**. The key stays in memory. Reconnect after reload. Use Lock before leaving. If the status is ERROR, check the exact CORS origin, deployment access and key.
7. Open the Python project's HTTPS root on a phone. Use Add to Home Screen. Enter the sender key in advance. Remembering it stores it in browser storage, so use only a trusted private phone. Press **Locate me**, grant permission or enter a complete address. Add a callback number if appropriate. Tap SOS once. On a connection failure retry the same report without reloading. Only the receipt survives a reload. A locally saved receipt alone does not indicate delivery.

## Isolated drill

Use a test database, a test dashboard and a fictional address clearly labeled DRILL. No real responders should be contacted. Check that /api/sos without a key returns 401 and the root displays the phone app. If the API returns HTML or 404, check that the new Vercel project uses sos-pilot/backend as root and deploys api/index.py with the supplied rewrites.

- Match the first eight characters of the receipt to the dashboard report. Address-only reports have no map marker. GPS reports support Focus and nearest thermal source comparison.
- Review the reported time, position, accuracy, callback information and independent evidence. Proximity to a hotspot alone cannot establish an emergency. Lack of satellite detection cannot rule one out.
- Verify requires an operator note. The existing panel maps pending to ACTIVE and verified to ACKNOWLEDGED. Record dispatch only records an action already taken outside this software. Dispatch requires verification. Resolve closes a dispatched report. Dismiss closes an active or verified report without dispatch. Both closures appear as RESOLVED in the dashboard with the specific outcome in the message.
- Confirm that the phone receives each change. A server receipt does not mean a person has seen the report.

## Local development

From sos-pilot/backend/ in PowerShell, use Python 3.11+ and a virtual environment. Keep this loopback-only test database separate from hosted data.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt httpx
.venv/Scripts/python test_flow.py
$env:SOS_LOCAL = "1"
$env:SOS_SENDER_KEY = .venv/Scripts/python -c "import secrets;print(secrets.token_urlsafe(32))"
$env:SOS_OPERATOR_KEY = .venv/Scripts/python -c "import secrets;print(secrets.token_urlsafe(32))"
.venv/Scripts/python -m uvicorn api.index:app --host 127.0.0.1 --port 8000
```

Copy each test key privately before starting the server using Set-Clipboard, for example `Set-Clipboard $env:SOS_SENDER_KEY`. Open http://127.0.0.1:8000 on that computer. In the repository root use NEXT_PUBLIC_SOS_URL=http://127.0.0.1:8000 in .env.local and run npm run dev on localhost:3000. Use HTTPS for a physical phone.

## Contract for the dashboard developer

All requests use Authorization with Bearer followed by the appropriate key. JSON examples use placeholders.

| Request | Authorization | Purpose |
| --- | --- | --- |
| POST /api/sos | Sender | id (UUID), receipt (64 lowercase random hex characters), lat and lon or landmark, optional accuracy in meters and contact. Same ID and receipt return the existing status. |
| GET /api/sos | Operator | Array of active reports plus the latest 15 closures. No receipt secrets. |
| PATCH /api/sos/{id} | Operator | JSON status and note (3–240 characters). Invalid transitions return 409. |
| GET /api/sos/{id} | Individual receipt | Only id, status and updated_at. |

Before any operational use, replace shared keys with individual revocable identities, add abuse protection, retention and deletion rules, named audit trails, monitoring, backup notification and escalation procedures. Obtain consent for location sharing. Test on actual devices and verify the hosting and dispatcher workflow under outages. The pilot requires an open, monitored dashboard and a network connection.
