# DatePass architecture decisions

## Why a Lambda container image

The pass signer depends on `cryptography`, which includes native components. A Lambda container image keeps packaging deterministic while preserving the fully serverless execution model. The image uses AWS Lambda's Python 3.12 base image.

## Why API Gateway rather than direct S3 links

The URL shared with the recipient should stay stable. `/pass/{id}` resolves the invitation in DynamoDB and redirects to a short-lived S3 presigned URL. The S3 bucket never becomes public.

## Why GET does not mutate state

Messaging applications, security scanners and browser previews can request links automatically. `GET /accept/{id}` and `GET /decline/{id}` therefore render a review page; `POST /api/respond/{id}` performs the update.

## Why a platform-neutral branding engine

Visual identity (colors, assets, preview tokens) used to be spread across the
product catalog, preview theme tokens, the asset-generation script and the
legacy romantic templates. `app/branding/` makes a versioned theme folder the
single source of truth, validated at load time (strict schema, PassKit pixel
sizes) so a broken theme stops a deploy instead of a customer download. The
engine knows nothing about PassKit: Apple Wallet consumes themes through
`app/branding/adapters/apple_wallet.py`. Google Wallet objects are built and
synchronized independently in `app/google_wallet.py`, without changing the
Apple bundle contract. Manifest hashing and
PKCS#7 signing stay in `app/wallet_pass.py`, untouched by theming. Issued B2B
passes record `theme_id`/`theme_version` for auditability; regeneration uses
the stored theme id at the currently deployed version.

## Phase 2: native Wallet push updates

Add the standard Apple Wallet web-service contract:

- Store `webServiceURL` and per-pass `authenticationToken` in `pass.json`.
- Create a device registration table keyed by device library identifier and pass serial number.
- Add register, unregister, changed-passes and latest-pass endpoints.
- Store APNs push tokens.
- Publish an event after invitation updates and invoke a notifier Lambda that calls APNs.
