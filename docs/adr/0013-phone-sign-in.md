# 0013 · Phone approval for TV sign-in

Status — Proposed

## Context

The private browser sessions for Watch and Immich end on app exit. Passkeys work, but repeatedly choosing a provider and account on the TV interrupts viewing.

## Decision to evaluate

Let the paired phone choose the app and account. Display a short matching code on the TV and phone. Open the identity provider directly on the phone for approval. Bind approval to one room, app and short-lived request. Cancel on timeout, user switch or denial.

Use [Zitadel device authorization](https://zitadel.com/docs/guides/integrate/login/oidc/device-authorization) only with a registered client and an application-supported way to establish the corresponding TV session. [Immich web OAuth](https://docs.immich.app/administration/oauth/) uses a browser callback. Verify a supported exchange for each service before enabling it. A device token alone does not establish the web session. Never copy cookies between devices or send passwords to the remote.

Keep private sessions and the existing passkey flow during evaluation. Require explicit opt-in for persistent sessions on a shared TV. Test cancellation, mismatched codes, replay, sign-out and switching between two users without carrying over the previous identity.
