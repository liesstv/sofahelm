# Household sessions and guests

Draft for discussion. The pilot currently supports a single approving browser.
This design changes who can use a room and requires a migration before rollout.

## P1 · Use the TV without joining the household

Scan the room code to see **Continue as guest** and **Sign in with Zitadel**.
A guest needs no SofaHelm account. Show whether each app supports browsing
without an account or requires its own sign-in. A guest may sign in temporarily.
End the temporary browser and clear guest history on Home, switch or timeout.

| App | Current browser | Proposed guest experience |
| --- | --- | --- |
| Watch, Immich, Games, Lingopie | Separate saved or temporary Chromium | Fresh session. Offer provider login if required |
| Netflix, Viki | Shared Firefox | Dedicated household login per app where enabled. Prefer configured Guest profile when supported |
| Jellyfin | Shared Firefox | Temporary Firefox profile or personal login |
| Gamepad invite | Limited controller | Keep limited to one player slot |

Validate anonymous playback per provider. Never promise free access to paid content.
Disable unsupported guest launches until isolation works.

## P1 · Share a subscription with multiple viewer profiles

Allow a household administrator to opt an app into a shared login. Keep each
shared login separate from personal and temporary profiles. Label it **Shared
account** on the remote. Guest entry uses the configured Guest viewer and
members can map their Zitadel identity to a preferred viewer. Verify profile
support for each provider before enabling automation. On entry, user change
or resume, check the current viewer before opening a title. If selection is
ambiguous, show the provider picker. If no picker is available, offer a clean
temporary session or an explicitly enabled shared experience. Never silently
continue the previous viewer. Respect provider PINs and parental controls.

The provider controls switching and history within the shared subscription.
SofaHelm cannot guarantee privacy there. Keep the shared account signed in
on Home. Clear guest remote state and discard pending commands.

## P1 · Return as myself

Authenticate the phone using Zitadel. Verify household membership on the hub.
Remember an authorized phone across room pairings until expiry or revocation.
Show **Continue as me** with the member name and a separate guest option.
On first use of an app, complete the provider's own login. On later visits,
reuse that member's local TV browser profile. Explain expired provider sessions
and offer sign-in again. Never copy passwords or phone browser cookies to the TV.

## P1 · Protect a shared screen

* Bind every command to the current room session. Changing users invalidates
  old commands, pending approvals, guest invites and unclaimed resume requests.
* Only the current member can resume their suspended app. Other phones need
  an explicit invitation for shared controls. Keep recent items per member.
* A guest cannot edit photos or settings. Offer a guest-safe idle screen.
  Photos already visible on a shared screen cannot be made private retroactively.
* Provide **Sign out of this phone**, **Forget this app on TV** and remote
  device revocation. Explain the distinction before erasing a saved profile.

## Acceptance checks

1. Member A signs in once, closes the app and returns after a TV reboot.
   With a valid provider session, no provider prompt appears.
2. Member B and a guest each try A's Recent, Search, Resume, direct launch
   and keyboard commands. None opens A's session or reveals A's private SofaHelm history.
3. A temporary guest signs in and returns Home. A second guest gets a clean profile.
4. After membership removal or phone revocation, the old phone cannot open
   saved profiles. An unavailable identity provider still permits isolated guests.
5. Existing shared profiles stay unassigned until an authorized owner chooses
   migration. An arbitrary first sign-in cannot claim them.
6. After a member watches on a shared account, a guest launch selects Guest.
   Missing, renamed or duplicate profiles lead to a picker or safe fallback.
   Test both direct launch and a deep link from search.
