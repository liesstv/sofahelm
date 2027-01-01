# 0012 · Enroll one physical room through a private TLS proxy

Accepted for the first hardware deployment.

The simulator issues disposable credentials to test agents. A living room needs an identity that survives reboot and a phone path independent of an administrator's SSH session.

Run the single-room controller in a dedicated guest. Restrict backend access to the private proxy and require HTTPS at the proxy. Provision one random secret over the administration channel. Only the endpoint opens a WebSocket. Keep the loopback remote for recovery. Never connect two rooms to this credential.

A rotating display code grants room control to whoever can see it. Consume it once and return a short-lived session. Revoke all sessions by restarting the hub. Commands are allowlisted, bounded and acknowledged after dispatch. Do not retry a lost acknowledgement automatically. Home and mute have different replay effects.

The pilot trusts physical access to the screen and the network between proxy and guest. Phone keyboard dictation uses the phone provider. Text goes to the selected search service. Before a second room, implement per-room enrollment, individual revocation, field-specific grants and user authorization.
