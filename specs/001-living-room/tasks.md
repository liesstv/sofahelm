# Tasks · 001

## Foundation
- [x] T001 Define capability, state and command fixtures in contracts/fixtures/.
- [x] T002 Build two-room harness in cmd/simtv/ and test proxy in tests/e2e/.

## US1
- [x] T003 [US1] Write stale, offline, duplicate and isolation tests in tests/e2e/control/.
- [ ] T004 [US1] Implement enrollment and routing in cmd/controller/ and physical Home in cmd/agent/.
- [ ] T005 [US1] Add sample photo, launcher and remote in web/ and record HDMI observations in tests/hardware/.

## US2
- [ ] T006 [US2] Test cancellation, accents, changed focus and stalled inference in tests/e2e/speech/.
- [ ] T007 [US2] Implement speech routing in workers/ and explicit review in web/remote/.

## US3
- [x] T008 [US3] Test unauthorized scans, expiry, concurrent claims and changed targets in tests/e2e/qr/.
- [ ] T009 [US3] Implement challenge and edit lease in internal/session/ and scan flow in web/.
- [ ] T010 [US3] Verify camera deep links and keyboard dictation on Safari and Chrome in tests/hardware/.

US1 precedes US2. US3 reuses the US2 field contract. No deployment in this feature planning change.

## Review additions
- [x] T011 [US2] Test and fix field lifetime in docs/Wireframes.html and the simulated TV (FR-006).
- [x] T012 [US2] Check synthetic text against simulator diagnostics, state and working-directory writes in tests/e2e/privacy/ (FR-005).
- [ ] T013 [US2] Repeat privacy checks for microphone frames, transcripts, storage and proxy logs after speech integration (FR-005).
- [x] T014 [US3] Test field and connection binding in internal/session/ (FR-007).
- [x] T015 [US1] Test browser authentication, pairing and invalidation in internal/remote/ before implementing the development controller (FR-008, FR-009).
- [x] T016 [US3] Decode QR and verify two isolated browsers in tests/browser.py (FR-010).
- [x] T017 [US2] Exercise both languages with synthetic microphone input in the browser, check tracks stop and confirm no automatic submission (FR-011).
- [x] T018 [US1] Verify dedicated TV view, arrow navigation, local image and synchronized remote via Playwright (FR-012).

Partial coverage — T006 has a stalled fake worker, session cancellation and synthetic browser coverage in internal/remote/speech_test.go and tests/e2e/speech/. T007 supports controller-hosted whisper.cpp only. T013 checks synthetic markers against the in-memory lab and working directory. Actual proxy logs and persistence adapters remain untested. T004 and T005 have browser simulations only. T009 has a real QR image and same-machine scan path. Physical phones and trusted HTTPS are outstanding.
- [x] T019 [US1] Exercise two local photos, pause, offline exit and reconnect in the TV browser test (FR-013).
