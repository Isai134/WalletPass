# DatePass

DatePass creates passes for Apple Wallet and Google Wallet. Version 1 shipped as a geeky Apple boarding pass; the current product supports a mobile web workflow plus multi-tenant business passes on both wallet platforms.

## Architecture

```text
iPhone / Browser
      |
API Gateway custom domain (optional Route 53)
      |
AWS Lambda container (Python 3.12 + FastAPI + Mangum)
      |--- DynamoDB: DatePassInvitations
      |--- S3 private bucket: passes/{id}/datepass.pkpass
      |--- Secrets Manager: datepass/apple-wallet
      |--- Secrets Manager: datepass/google-wallet
      |--- Google Wallet REST API: GenericObject create/update
      |--- EventBridge: DatePassEvents
      `--- CloudWatch Logs
```

The stable shareable URL is `/pass/{id}`. It redirects to a short-lived S3 presigned URL, so the bucket stays private.

## Security design

- Invitation creation requires `X-DatePass-Creator-Key`.
- IDs are random UUIDv4 values.
- The QR opens `/accept/{id}` as a review page. A separate `POST /api/respond/{id}` records the decision, preventing accidental state changes by link-preview bots.
- Wallet certificates and keys are stored only in Secrets Manager.
- The S3 bucket blocks public access, enforces TLS, encrypts objects, retains versions and returns only expiring presigned URLs.
- DynamoDB uses on-demand capacity, AWS-managed encryption and point-in-time recovery.
- API Gateway and Lambda write logs to CloudWatch.
- Accept/decline actions publish an `InvitationResponded` event to EventBridge for future SNS, SES or webhook notifications.

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/create` | Mobile creator form for a new DatePass |
| `POST` | `/api/datepasses` | Create a free or paid-demo DatePass and return public/manage links |
| `GET` | `/d/{id}/{recipient_token}` | Public recipient page, no registration |
| `POST` | `/api/datepasses/{id}/respond` | Accept, decline or propose a change |
| `GET` | `/manage/{id}/{creator_token}` | Creator status page |
| `GET` | `/checkout/demo/{id}/{creator_token}` | Demo checkout page for paid DatePasses |
| `POST` | `/api/datepasses/{id}/payment/demo` | Mark a paid-demo DatePass as paid |
| `GET` | `/complete/{id}/{recipient_token}` | Post-date photo upload form |
| `POST` | `/api/datepasses/{id}/complete` | Upload one to three photos and create DatePass Completed |
| `GET` | `/completed/{id}/{recipient_token}` | Completed preview with Wallet and share actions |
| `GET` | `/completed/{id}/{recipient_token}/share.png` | Generated PNG share card |
| `POST` | `/invite` | Create invitation, build signed pass and store it in S3 |
| `GET` | `/admin/memories/new` | Private browser form for creating DatePass Memories |
| `POST` | `/memories` | Create a commemorative memory pass from `multipart/form-data` |
| `GET` | `/memories/{id}/preview` | Render the created memory and Wallet actions |
| `GET` | `/pass/{id}` | Redirect to a short-lived `.pkpass` download URL |
| `GET` | `/google-wallet/{id}` | Create/update a Google Wallet object and redirect to its signed save URL |
| `GET` | `/accept/{id}` | Render a confirmation screen |
| `GET` | `/decline/{id}` | Render a rejection screen |
| `POST` | `/api/respond/{id}` | Record accept/decline, regenerate pass and overwrite S3 object |
| `GET` | `/status/{id}` | Render status page in a browser or return JSON to API clients |
| `GET` | `/api/status/{id}` | Always return invitation status as JSON |
| `GET` | `/health` | Health check |

### B2B platform API

DatePass also works as a multi-tenant Wallet-pass platform for pilates studios, gyms, wellness/beauty studios, event organizers and loyalty programs.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| `GET` | `/api/b2b/products` | none | List the pass product catalog (id, vertical, Wallet style) |
| `POST` | `/api/b2b/tenants` | `X-DatePass-Creator-Key` | Register a business tenant; returns its API key exactly once (only a SHA-256 hash is stored) |
| `POST` | `/api/b2b/passes` | `X-Tenant-Id` + `X-Tenant-Key` | Create a pass instance for a catalog product |
| `POST` | `/api/b2b/passes/{id}/update` | `X-Tenant-Id` + `X-Tenant-Key` | Merge field updates (e.g. decrement remaining classes) and regenerate the `.pkpass` |
| `GET` | `/b2b/passes/{id}/{share_token}` | share token in URL | Approximate mobile preview with an "Add to Apple Wallet" action |
| `GET` | `/b2b/passes/{id}/{share_token}/download` | share token in URL | Redirect to a short-lived `.pkpass` download URL |
| `GET` | `/b2b/passes/{id}/{share_token}/google-wallet` | share token in URL | Create/update a Google Wallet object and redirect to its signed save URL |

B2B items are not reachable through the legacy routes: `/pass/{id}`, `/status/{id}` and `/api/respond/{id}` return 404 for `b2b_pass` and `tenant` items, so possession of a pass id (printed in the QR/serial) is never enough to download or mutate a business pass.

Products: `datepass_invitation` (boardingPass), `datepass_completed` (eventTicket), `pilates_membership`, `pilates_class_pack`, `gym_membership`, `wellness_package`, `loyalty_card` (storeCard), `gym_day_pass`, `event_ticket` (eventTicket) and `coupon` (coupon). Each product defines its field schema, default colors and default terms in `app/b2b_catalog.py`; unknown products or missing required fields return `422`.

Browser previews are intentionally approximate: Apple Wallet and Google Wallet control final rendering on their respective devices.

### Google Wallet configuration

The CDK stack references the existing Secrets Manager secret `datepass/google-wallet`. Store the complete Google service-account JSON as the secret value. The service account must have Developer access in the Google Pay & Wallet Console, and the Google Wallet API must be enabled in its Cloud project.

The deployed Lambda receives `GOOGLE_WALLET_SECRET_ARN`, `GOOGLE_WALLET_ISSUER_ID`, and `GOOGLE_WALLET_CLASS_ID`. Google passes are represented by `GenericObject`s, updated through the REST API, and issued with RS256-signed save JWTs. Public artwork is served by `/assets/google-wallet/logo.png`; no public S3 access is required.

### Visual themes and assets per vertical

Branding lives in a platform-neutral theme engine (`app/branding/`): each theme is a folder under `app/branding/themes/{theme_id}/` holding a validated `theme.json` (Wallet colors, per-product color variants, preview tokens, asset palette) plus optional PNG assets. Adding a theme means adding a folder — no code edits. Apple Wallet consumes themes through an adapter (`app/branding/adapters/apple_wallet.py`); a future Google Wallet adapter would sit next to it without touching the engine. Themes are versioned, and every issued B2B pass records the `theme_id`/`theme_version` it was emitted with. See `docs/THEME_AUTHORING.md` for the designer contract.

Asset resolution falls back per file: theme folder → `app/assets/verticals/{vertical}/` (legacy home of the built-in placeholder art, regenerated with `python scripts/generate_vertical_assets.py` from the theme palettes, no external services) → base theme → generic `app/assets/`. B2B bundles add `strip` images for storeCard/coupon/eventTicket styles.

Recommended asset sizes (@1x/@2x): icon 29×29/58×58 (required), logo 160×50/320×100, strip 375×144/750×288 for storeCard/coupon and 375×98/750×196 for eventTicket (an eventTicket with a strip must not also ship `background.png`). Wallet also supports thumbnail 90×90 (generic) and background 180×220 (eventTicket), not shipped by default. When a pass carries an uploaded photo strip, the vertical placeholder strip is omitted.

For production, replace the preview's "Agregar a Apple Wallet" button with Apple's official Add to Apple Wallet badge (downloadable from developer.apple.com) — Apple's marketing guidelines require the official artwork.

Apple Wallet limitations to keep in mind: iOS controls typography, spacing and truncation; strip images are ignored on boardingPass; `backgroundColor` may be ignored where a strip is shown; header fields truncate aggressively (the API caps header values at 14 characters, primary at 40, secondary/auxiliary at 28); and pixel-perfect parity with the web preview is impossible by design.

## Mobile DatePass workflow

Open the creator flow:

```text
https://your-api.example.com/prod/create
```

The creator selects a template, enters creator name, recipient name, date, time, place and message, then chooses `free` or `paid demo`.

- Free DatePasses immediately enter `pending_response`.
- Paid-demo DatePasses enter `pending_payment`; `/checkout/demo/{id}/{creator_token}` activates them and moves them to `pending_response`.
- The recipient opens `/d/{id}/{recipient_token}` without registering and can accept, decline or propose a change.
- The creator tracks status from `/manage/{id}/{creator_token}`.
- On or after the date, accepted DatePasses expose the day-of-date dynamic and `/complete/{id}/{recipient_token}`.
- Completion accepts one to three JPEG/PNG photos, stores them privately in S3, regenerates the Wallet pass as `datepass-completed.pkpass` and exposes a shareable PNG.

The first completed photo is used for Wallet visual assets and the generated share image. All uploaded photos are available in the completed preview through short-lived presigned URLs.

## DatePass Memories

Each memory or DatePass uses a fresh UUID as `serialNumber`. Apple Wallet treats the pair `passTypeIdentifier + serialNumber` as the unique pass identity, so every date must have a different serial number to avoid replacing an older memory.

Open the browser form:

```text
https://hlstozop1b.execute-api.us-east-1.amazonaws.com/prod/admin/memories/new
```

The form asks for the Creator API Key and keeps it only in the page session. It sends the key in `X-DatePass-Creator-Key`; do not store real keys in the repository.

`POST /memories` expects multipart fields:

```text
recipient_name
title
date
place
message
memory_number
theme
photo
```

Alternative curl command with a real local photo path:

```bash
export DATEPASS_URL="https://hlstozop1b.execute-api.us-east-1.amazonaws.com/prod"
export CREATOR_API_KEY="$(
  python -c 'import json; print(json.load(open("secret.json"))["creator_api_key"])'
)"
export DATE_PHOTO="/absolute/path/to/your-date-photo.jpeg"

test -f "$DATE_PHOTO"
test "${#CREATOR_API_KEY}" -ge 32

curl -sS -X POST "$DATEPASS_URL/memories" \
  -H "X-DatePass-Creator-Key: $CREATOR_API_KEY" \
  -F "recipient_name=Coco" \
  -F "title=Our First Date" \
  -F "date=2026-06-23T13:00" \
  -F "place=Nolitas, 1pm" \
  -F "message=He preparado este recuerdo para recordar nuestra primera cita oficial" \
  -F "memory_number=1" \
  -F "theme=midnight-romance" \
  -F "photo=@${DATE_PHOTO}"
```

Or use the guarded helper script:

```bash
export DATEPASS_URL="https://hlstozop1b.execute-api.us-east-1.amazonaws.com/prod"
export DATE_PHOTO="/absolute/path/to/your-date-photo.jpeg"
./scripts/create_memory.sh
```

Do not set `Content-Type` manually for multipart requests; the browser or curl will generate the correct boundary. The photo is validated as JPEG or PNG, capped at 10 MB, stored privately in S3 for preview, and included in the signed Wallet bundle as a strip image. Wallet controls the final layout, so DatePass can provide images, fields, colors and pass style, while iOS decides the exact composition.

## Apple Developer setup

1. Join the Apple Developer Program using the Apple account that will own DatePass.
2. In Certificates, Identifiers & Profiles, create a Pass Type ID such as `pass.com.example.datepass`.
3. Create a Pass Type ID certificate for that identifier. Export the certificate and private key from Keychain Access as a `.p12` file.
4. Download Apple’s current WWDR intermediate certificate from Apple PKI.
5. Convert the files locally. Do not commit any certificate or private key.

```bash
openssl pkcs12 -in datepass.p12 -clcerts -nokeys -out pass-cert.pem
openssl pkcs12 -in datepass.p12 -nocerts -out pass-key-encrypted.pem
openssl x509 -inform DER -in AppleWWDRCAG4.cer -out wwdr.pem
```

6. Generate the Secrets Manager JSON payload:

```bash
python3 scripts/create_secret_payload.py \
  --pass-type-id pass.com.example.datepass \
  --team-id YOUR_TEAM_ID \
  --organization DatePass \
  --certificate pass-cert.pem \
  --private-key pass-key-encrypted.pem \
  --wwdr-certificate wwdr.pem \
  --private-key-password 'your-local-passphrase' \
  --creator-api-key "$(openssl rand -hex 32)" > secret.json
```

## Deployment

Prerequisites: AWS CLI v2, Docker, Node.js, AWS CDK CLI and Python 3.12.

```bash
npm install -g aws-cdk
python3 -m venv .venv
source .venv/bin/activate
pip install -r infra/requirements.txt
aws configure
cdk bootstrap
export DATEPASS_API_BASE_URL="https://hlstozop1b.execute-api.us-east-1.amazonaws.com/prod"
cdk diff
cdk deploy
```

Without a custom domain, CDK injects the generated API Gateway stage URL into the Lambda automatically. For a custom domain, export `DATEPASS_API_BASE_URL=https://date.example.com` before deployment so links embedded inside Wallet passes use that domain.

Store the secret payload after the first deployment:

```bash
aws secretsmanager put-secret-value \
  --secret-id datepass/apple-wallet \
  --secret-string file://secret.json
rm secret.json
```

Run a smoke test:

```bash
export DATEPASS_URL='https://abc123.execute-api.us-east-1.amazonaws.com/prod'
export CREATOR_API_KEY="$(
  python -c 'import json; print(json.load(open("secret.json"))["creator_api_key"])'
)"
./scripts/smoke_test.sh
```

For a custom domain, create or import an ACM certificate in `us-east-1` for an edge-optimized REST API and export the optional variables shown in `.env.example` before deployment. The stack creates the API Gateway domain mapping and Route 53 alias.

## Pass package

Each `.pkpass` generated by `app/wallet_pass.py` contains:

```text
pass.json
icon.png
icon@2x.png
logo.png
logo@2x.png
manifest.json
signature
```

Memory and completed passes include Wallet image assets when photos are uploaded.

## Tests

Install development dependencies and run tests:

```bash
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
```

`manifest.json` hashes each pass source file. `signature` is a detached PKCS #7 signature containing the Apple WWDR intermediate certificate. The `.pkpass` file is a ZIP bundle with no parent directory.

The suite never needs AWS or real Apple certificates: AWS calls are faked, and the B2B bundle test signs with an ephemeral self-signed certificate generated in-process. Passes signed that way will not be accepted by iOS; they only validate bundle structure.

## Updating the pass

Version 1 regenerates and overwrites `passes/{id}/datepass.pkpass` after acceptance or rejection. The recipient can download the refreshed pass from the stable `/pass/{id}` URL.

A production phase 2 can implement Apple Wallet push updates by adding `webServiceURL` and `authenticationToken` to `pass.json`, storing device registrations and push tokens, implementing Apple’s pass web-service endpoints and sending APNs notifications when the pass changes.

## Notes for production hardening

- Replace creator-key authentication with Cognito or IAM authorizers if multiple creators will use the service.
- Add AWS WAF rate limiting at the API edge for a public launch.
- Attach an EventBridge rule and SNS, SES or webhook target to `DatePassEvents` for creator notifications.
- Add an expiration policy for old S3 object versions and archived invitations.
- Add a CSRF token if you expose additional browser forms or authenticate recipients with cookies.
- Rotate the creator key and Apple certificates with an operational runbook.
