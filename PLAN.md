---
title: Common Studio
riskTier: medium
license: Unlicense
lifecycle: ai-full
beneficiary: Teachers, film-makers, game developers, podcasters, community bands and archives who need music that is free in every sense (a named partner is still to be secured)
definitionOfShipped: Each milestone is a GitHub release on the project repository whose assets, fetched back from GitHub, match the bytes in the repository, with the licence gates and the clean-room review recorded; the studio is adopted by a partner only in a later milestone.
reviewPolicy:
  humanCheckpoints: [spec, plan, ship]
milestones:
  - { id: M1, title: "Core, licence audit and sourcing policy", rows: [AC-01, AC-02, AC-09, AC-10, AC-11] }
  - { id: M2, title: Ingest with the licence-evidence gate, rows: [AC-03, AC-04, AC-05, AC-06] }
  - { id: M3, title: Pre-render checkers and waivers, rows: [AC-07, AC-08] }
  - { id: M4, title: "Foundations for sound: catalogue, runner, performance model, tuning, asset manifest and loudness meter", rows: [AC-12, AC-13, AC-14, AC-16, AC-19, AC-20, AC-24, AC-31] }
  - { id: M5, title: "Performance effects, rendering, mixing, mastering, verification and the certificate", rows: [AC-17, AC-18, AC-21, AC-22, AC-23, AC-25, AC-26, AC-27, AC-29, AC-32] }
  - { id: M6, title: "The command line, the release and one work end to end", rows: [AC-15, AC-28, AC-30, AC-33] }
definitionOfShippedRecipe:
  kind: github-release
  params:
    paths: [src/, scripts/, policy/]
---

## Summary

Common Studio is an open, public-domain music production studio in software. Its first three milestones delivered a correct core model with a hashable score representation, a gate that refuses any work without licence evidence, checks that catch musical errors before any audio is made, and the sourcing and asset licence policy those gates enforce. The next three take the spine from a checked score to a certified recording: performance, rendering, mixing, mastering, verification and a clearance certificate anyone can re-check. It is a good deed because it is the licence-clean foundation for a catalogue of recordings anyone may use for anything.

## Scope

Round 1 (M1 to M3, delivered): the core model and score representation with the recording-id grammar, a licence audit script, the sourcing and asset licence policy, ingest of ABC, MusicXML, MIDI and LilyPond with the evidence gate, and the pre-render checkers with waivers.

Round 2 (M4 to M6), in scope: a SQLite catalogue with an event log and an idempotent stage runner; a performance configuration with swing, groove, accent, rubato, fills, chord roll, ensemble desync and player traits; tuning systems; an asset manifest that refuses a licence the policy refuses; a built-in synthesiser and an optional external FluidSynth backend; mixing and mastering to measured loudness targets; post-master verification; a clearance certificate with release and re-verification; a `common-studio` command line; and one fixture public-domain work taken the whole way in CI.

The code lives under `src/`, the audit script under `scripts/`, and the policy document and clean-room review records under `policy/`.

Out of scope: arranger personas, tournament, style packs, venues, producer treatments and singing; a public catalogue of recordings or a listening checkpoint; a studio application, streaming service, accounts or hosting; any vendored copyleft tool; and any copying from the owner's private reference pipeline.

## Risk

Medium. There is no personal data and no high-stakes advice, and the beneficiaries are the public. The project opts into `ai-full` at medium because every deliverable is code or one plain document with a deterministic test or a stated check, and no outside beneficiary depends on it yet. It sets no `expertReview`.

- **Licence contamination** of a public-domain catalogue is the dominant risk, because it would destroy the catalogue's credibility. The licence audit script, the evidence gate and, from M4, the asset manifest loader refuse it. The audit reads a package's own metadata and does not see libraries bundled inside a wheel, so round 2 adds no runtime dependency: `pyproject.toml` keeps `dependencies = []`, and the audio work is written new in pure standard-library Python. Adding a dependency later means a plan change, and reading its wheel by hand first.
- **Copying from the owner's private reference pipeline**, which carries no licence and vendors GPL, LGPL and CC-BY assets, is the second risk. The written clean-room rule applies to every task, and a named clean-room reviewer, a person and not an agent, records a review of every file a milestone added or changed before that milestone ships: M4, M5 and M6 each have their own.
- **Claims of reproducibility that do not hold on another machine.** Byte-identical re-rendering is promised only within the recorded environment. Elsewhere re-verification reports the re-render as not run and names the difference.
- **Pure Python is slow, and a whole piece has not been timed.** In a feasibility trial on one Windows machine with Python 3.13, the milestone 5 kernels that were compared (synthesis, reverb and the stem mix) ran 11 to 61 times slower than `numpy`, though still faster than real time. A 4-minute, 8-part piece is estimated from those kernels, not measured, at about 5 minutes, verification's re-render included. Not measured: Linux or the CI runner, Python 3.11 or 3.12, a limiter, stereo width, and a whole piece. If a whole-piece render or the CI time proves unworkable, `numpy` returns for M5 by a further plan change.

## Approach

Six milestones, each a small set of code or document tasks worked on the donated lane and shipped as a GitHub release. M1 held the core, the licence audit script and the policy, because every later gate depends on them. M2 added ingest, and M3 the checkers.

Tasks cannot declare dependencies on each other, and a later milestone is held until the earlier one ships, so round 2's milestones are its dependency layers. In M4 and M5 the code tasks do not need one another and can be worked in any order.

**M4, foundations for sound.** Each piece needs only what round 1 shipped.

- The catalogue, event log and stage runner.
- The performance model: the configuration (melody part, tempo, tonic, seed), the performed notes, the fixed order in which effects apply, a Standard MIDI File writer, and the first effects, which are swing, groove and accent with the melody exemption. M5's effects and renderers build on it without changing it.
- Tuning systems, as frequencies computed from their definitions.
- The asset manifest and its loader.
- The loudness and true-peak meter, written new in pure standard-library Python. It adds no dependency, and the minimum Python version stays 3.11. This task also adds the function that returns the environment record, so that the synthesiser, the verifier and the certificate of M5 can each use it. AC-21, which covers the record's fields, is evidenced in M5.

**M5, the stages as library code.** Each piece needs only M1 to M4.

- Rubato and ensemble desync; fills and chord roll; player traits. Each effect is its own module with its own parameters and named maxima.
- The built-in synthesiser, in pure standard-library Python like the rest of the audio work, and the optional FluidSynth backend, tested with a stub program.
- Mixing: gains, EQ, ducking, width and convolution reverb (with the project's own FFT, written new), with a fixture impulse response authored for the project.
- Mastering, tested on a fixture mix generated in the test code.
- Post-master verification. It takes the render function as an argument, so it is tested here with a small stand-in renderer and meets the real one in M6.
- The certificate writer together with the credential and path scanner it runs.

**M6, joined up.** These tasks build on each other, so they are worked one at a time, each started after the one before it has merged: the command line over the runner, then the release stage with `verify-release`, then the end-to-end fixture work in CI. They are not run back to back unattended.

In every round-2 milestone the clean-room review is the last task. It starts once the milestone's other pull requests have merged, because it names the commit reviewed and lists every file.

Each task's evidence is the acceptance row it covers: passing tests on authored fixtures, reference signals generated in the test code, planted cases that must be refused, and the review records. The acceptance table is in `SPEC.md`, and every row belongs to exactly one milestone. A person types the plan's digest at each `ship`, and the release asset is fetched back and compared.

## Definition of shipped

For each milestone, a GitHub release exists on the project repository, its assets fetched back from GitHub match the bytes in the repository, every acceptance row of the milestone is covered by recorded evidence, and `SHIPPED.md` records it. The certified release that M6 produces is a fixture that proves the chain; it is not music offered to anyone. Adoption by a partner organisation is not part of these six milestones and is recorded as an open outcome until one is secured.
