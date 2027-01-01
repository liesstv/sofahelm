# Tasks · 001

## Foundation
- [ ] T001 Define capability, state and command fixtures in contracts/fixtures/.
- [ ] T002 Build two-room harness in cmd/simtv/ and test proxy in tests/e2e/.

## US1
- [ ] T003 [US1] Write stale, offline, duplicate and isolation tests in tests/e2e/control/.
- [ ] T004 [US1] Implement enrollment and routing in cmd/controller/ and physical Home in cmd/agent/.
- [ ] T005 [US1] Add sample photo, launcher and remote in web/ and record HDMI observations in tests/hardware/.

## US2
- [ ] T006 [US2] Test cancellation, accents, changed focus and stalled inference in tests/e2e/speech/.
- [ ] T007 [US2] Implement speech routing in workers/ and explicit review in web/remote/.

## US3
- [ ] T008 [US3] Test unauthorized scans, expiry, concurrent claims and changed targets in tests/e2e/qr/.
- [ ] T009 [US3] Implement challenge and edit lease in internal/session/ and scan flow in web/.
- [ ] T010 [US3] Verify camera deep links and keyboard dictation on Safari and Chrome in tests/hardware/.

US1 precedes US2. US3 reuses the US2 field contract. No deployment in this feature planning change.
