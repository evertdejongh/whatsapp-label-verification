# Dole Spec Portal (formerly "Grower Comms Portal")

Dole-to-grower communications app — a D6-Connect-style portal (feed/posts, calendar,
documents, messages, groups) for growers, branded in-app and in app stores as
**Dole Spec Portal** (renamed from "Dole Grower Portal" to avoid clashing with Dole's
other, unrelated "Dole Grower Portal" system) — separate from the WhatsApp
label-verification system in `../audit_dashboard` and `../` (don't conflate the two).
The project directory, AWS resource names (`grower-portal-*` Lambda/tables/bucket), and
code identifiers still use the original `grower_portal`/`growers` naming — only
user-facing text was renamed.

- **Backend:** single-file Lambda `grower_portal_lambda.py`, deployed as `grower-portal-api`
  (region `us-east-2`, account `677513501349`), fronted by API Gateway.
- **Auth:** Cognito user pool (`USER_POOL_ID`).
- **Storage:** DynamoDB tables `grower-portal-{users,groups,categories,posts,events,
  documents,messages,notify-log}`; S3 bucket `dole-grower-portal-677513501349-us-east-2`
  (presigned URLs, 1hr TTL) for uploaded files/documents.
- **Audience targeting:** users belong to a commodity **group** (e.g. Table Grapes); posts,
  documents, and calendar entries carry an audience/group field — always check a new
  upload or post is scoped to the right group rather than defaulting to "all growers".
  Non-admin users should never see the Audience column (admin-only UI).
- **Notifications:** WhatsApp broadcast (same Graph API version as the WhatsApp bot,
  `WHATSAPP_API_VERSION`) and SES email invites.
- **Public URL:** `PORTAL_URL` env var, default `https://growers.dolesa.co.za`.

## Frontend

`frontend/` — Vite + React + TypeScript, wrapped with **Capacitor** for native Android/iOS
builds (`android/`, `ios/` dirs). Pages live under `src/{Account,Admin,Calendar,Categories,
Documents,Feed,Groups,Growers,Messages}`, shared code under `src/Shared/`.

- **Sorting:** always use `Shared/utils/naturalCompare.ts`, never raw
  `localeCompare(..., {numeric: true})` — its behavior varies by browser locale/ICU and has
  caused real sort bugs (e.g. spec/doc codes sorting wrong on some devices).
- **Mobile builds:** after a frontend change meant for the native apps, build web assets,
  then run `infra/sync_mobile.sh` to sync into the Capacitor Android/iOS projects before
  committing — a web-only build+deploy does not reach the installed mobile apps.
- This is a **separate React codebase** from DoleFrontEnd
  (`C:\Users\evertj\IdeaProjects\doleapp\DoleFrontEnd`) — same company, different product;
  don't look there for this portal's frontend code.

## Deploying

Scripts in `infra/`, run roughly in this order for first-time setup (00→05); day-to-day:
- Backend: zip + `aws lambda update-function-code --function-name grower-portal-api`
  (same pattern as the audit dashboard, no dedicated script currently).
- Frontend web: `infra/deploy_frontend.sh` (build → S3 sync `--acl public-read` →
  CloudFront invalidate; access is ACL-only, no OAC/bucket policy).
- Frontend mobile: build, `infra/sync_mobile.sh`, then build/upload via Codemagic CI/CD
  for the native Android/iOS store builds.

`infra/*.env`, `infra/*-policy.json`, `infra/*.zip`, and `infra/secrets/` are gitignored —
real staging/prod config lives there locally, not in git.
