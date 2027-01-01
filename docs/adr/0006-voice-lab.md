# 0006 · Isolate each local dictation in a short-lived worker

Status — Proposed for the loopback milestone

## Context
A browser editor already has a field-bound lease. Dictation should produce a private draft without granting any new ability to control the TV. Local and remote commands must keep working during inference.

## Decision
Send PCM via a separate authenticated socket and bind it to the current editor. Admit one worker at a time before asking for microphone permission. Use an operator-configured Python executable and whisper.cpp binding. Pipe audio through stdin and read only the draft from stdout. The controller never persists utterances. Close the socket and terminate the process on cancellation. In the local simulation, the computer running the demo is the speech processor.

## Alternatives
A persistent worker reduces cold starts but needs reset and isolation tests between speakers. Browser-native recognition may involve a cloud provider. The phone keyboard remains a separate explicit choice.

## Consequences and review
Per-utterance startup costs latency. Revisit after measuring real speakers, processors and concurrent playback. Keep the single-session limit visible. A shared deployment needs trusted WSS, protected diagnostics, bounded resource use, separate device-local routing and renewed review. No assumption of production readiness.
