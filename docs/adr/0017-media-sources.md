# 0017 · Configure media sources by type and capability

**Accepted design direction.** The Fedora pilot still has hard-coded app lists. This record defines the replacement and its acceptance criteria. The YAML below illustrates the intended configuration.

## Context

Adding Music, Nebula and Prime Video required coordinated edits to the phone, controller and TV. Another household might have a different subscription mix, two Jellyfin servers and a local radio station. They should be able to use the same SofaHelm release.

## Decision

**Adding a source of a supported type with a supported adapter requires only a household configuration change.** One private, versioned source registry drives the TV launcher, phone buttons, search providers, Recent, channel surfing and automation discovery. An empty registry is valid. No provider is required or enabled by default.

Keep three concepts separate.

| Concept | Responsibility | Examples |
| --- | --- | --- |
| Media type | What the person wants to play | Audio, video |
| Adapter | How SofaHelm interacts with a player or service | Direct stream, web player, Jellyfin |
| Source | One configured destination with a stable household ID | Kitchen radio, family movies, music library |

An adapter can serve multiple types. One subscription can supply several sources. A web launch can work before the service has custom controls.

### Example household

```yaml
version: 1
sources:
  - id: community-radio
    label: Community Radio
    type: audio
    adapter: direct-stream
    url: https://radio.example.invalid/live
    rooms: [kitchen, lounge]
  - id: nature-live
    label: Nature Live
    type: video
    adapter: direct-stream
    url: https://video.example.invalid/live.m3u8
    rooms: [lounge]
  - id: family-music
    label: Music
    type: audio
    adapter: jellyfin
    server: family-media
    library: music
  - id: family-films
    label: Movies
    type: video
    adapter: jellyfin
    server: family-media
    library: movies
  - id: documentary-service
    label: Documentaries
    type: video
    adapter: web-player
    url: https://watch.example.invalid/
    session: personal
```

The operator defines server connections such as `family-media` separately. Connection secrets stay in the local secret store. A second household can omit any entry or add a second server under another ID. Rooms default to eligible household TVs. Missing artwork uses a type icon.

### Runtime behavior

1. Validate the entire proposed configuration before activation. Catch duplicate IDs, unknown adapters, unsupported type combinations, malformed endpoints and missing references. Report the offending field. Keep the last working revision on failure.
2. The controller supplies each TV with its authorized inventory. The TV caches a validated revision for local operation. Losing the controller must leave ongoing playback and local Home usable. Never cache a grant beyond its expiry.
3. Compute available actions from the intersection of adapter support, source settings, room hardware, user permissions and current player state. The phone gets display metadata and eligible actions. It sends source IDs and typed commands. The TV resolves destinations locally and confirms the intended page or playback state before reporting success.
4. Use stable IDs for preferences and history. Renaming a tile preserves both. Removing a source eliminates its launch actions, including stale deep links. Keep IDs retired until saved state is explicitly migrated. Hiding a tile is a personal preference. Authorization is enforced separately.
5. Do not advertise Seek for a live station without a seekable window, Shuffle for a video-only subscription or Search for an adapter that only launches a page. Channel surf requires a playable item or station. Kids requires explicitly eligible content. Unknown eligibility excludes the source from Kids.
6. Apply [household session rules](0016-household-sessions.md) independently of source type. Only explicitly configured sources may share a browser profile. A subscription and provider authentication remain the household's responsibility. No credentials, executable commands, arbitrary scripts or browser selectors belong in a source record.

### When code is required

A new radio URL or a second compatible video feed reuses the existing adapter. A new streaming site can start with basic browser launch. A custom sign-in flow, catalog API, unsupported playback protocol or unusual tile navigation requires a reviewed adapter change with tests. Keep service-specific behavior inside the adapter. Do not scatter service-name checks through the shared UI or command router.

## Alternatives and costs

Hard-coded provider lists are easy to prototype but force every household to maintain a fork. A generic list of URLs is simpler but cannot express meaningful controls, identity boundaries or player readiness. Arbitrary scripts in configuration would give household data execution privileges. The registry adds schema maintenance, migration work and adapter compatibility testing.

## Migration and validation trigger

Before adding another hard-coded provider, specify the registry contract and test it against two independent inventories. Import existing site entries with stable aliases so saved logins, hidden buttons and history survive the transition. Migrate one audio and one video source first.

The design passes when two households run identical builds with different source lists, a new direct audio or video stream appears on both surfaces through configuration alone, two instances of one adapter stay independent, and an invalid update leaves the current room operational. Exercise offline Home, stale commands, restricted guest access, live versus seekable media and a renamed tile. Revisit this decision if adding a supported source still needs a code change or an adapter needs privileges outside its declared scope.
