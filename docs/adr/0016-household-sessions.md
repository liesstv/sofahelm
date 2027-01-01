# 0016. Separate room pairing, household membership and provider sessions

Proposed. Extends 0015.

A TV code proves proximity. It cannot identify which person's cookies to load.
Use a server-side OpenID Connect client with authorization code flow and PKCE
for the phone. Validate issuer, audience, state, nonce and household entitlement.
Map issuer and subject to a server-generated opaque member ID. Scope each TV
profile to that ID and a fixed app ID. Never use an email or a client-provided
path. Keep provider sessions on the TV. Store only an opaque session cookie on
the phone. Recheck authorization before resuming, including after phone loss.

Temporary guest profiles need separate storage and a cleanup path after crashes.
Shared devices and local administrators can see an active TV session. Per-app
browser directories provide no protection from a compromised TV account.

This adds identity provider configuration, revocation and storage cleanup.
Roll out after two-member isolation tests in specs/006-household-sessions.

For opt-in shared subscriptions, use a separate household browser profile per
app. Map members and guests to provider viewers where supported. Selecting
Guest is a convenience. Only the provider can enforce viewer restrictions.
A shared login must never reuse a member's personal browser directory.
