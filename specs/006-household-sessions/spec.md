# Household sessions and guests

The pilot implements Zitadel phone profiles, guest entry and a temporary Kids picker. Separate per-member TV cookies, restricted guest permissions and verified provider viewer selection remain proposed.

## P1 · Use the TV without joining the household

Scan the room code to see **Continue as guest** and **Sign in with Zitadel**.
A guest needs no SofaHelm account. Show whether each app supports browsing
without an account or requires its own sign-in. A guest may sign in temporarily.
End the temporary browser and clear guest history on Home, switch or timeout.

| App | Current browser | Proposed guest experience |
| --- | --- | --- |
| Watch, Immich, Games, Lingopie | Saved or temporary Chromium | Fresh session. Offer provider login if required |
| Netflix, Viki | Shared Firefox | Dedicated household login per app where enabled. Prefer configured Guest profile when supported |
| Jellyfin | Chromium | Temporary Firefox profile or personal login |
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

## P2 · Visiting kids

Offer **Kids** inside **Continue as guest**. No child account, name, date of
birth or permanent household membership is needed. The adult host can start
a visit from the phone. Keep the regular home screen unchanged between visits.

Lead with large artwork for **Cartoons**, **Family movies** and **Games** from
host-approved collections. Prefer actual titles over app logos when available.
Show an in-visit Continue Watching row only. Never include general household
Recent, unrestricted search, private photos or adult profile shortcuts.

Launch shared services only through a confirmed kids viewer. If verification
fails, stay in Kids and offer a different approved collection. Do not fall back
to the general Guest viewer or an unrestricted picker. The host can end the
visit from the adult remote. Clear visit history and return to the normal
guest landing page. Do not persist a child identity. Explain that providers
may retain their own viewing history and enforce their own parental controls.

Acceptance test: start a visit without adding a household member. Simulate a
missing kids viewer, reconnect the phone and try an adult deep link. Verify
the visit stays on approved content. End the visit and confirm the next guest
sees neither its recent titles nor a persistent child account.
