# Common Studio

An open, public-domain music production studio in software. This package holds the core model: works,
arrangements, parts on a beat grid, a canonical hashable score representation, and the recording-id grammar.
Code is released under the Unlicense; see `LICENSE`.

```
pip install -e ".[dev]"
pytest
```

## Core model

- `Work` — a composition (`id`, `title`).
- `Arrangement` — one arrangement of a work in a style, identified as `work--style`. It holds `Part`s.
- `Part` — notes on a beat grid (`beat`, `pitch`, `duration`, `velocity`), optional lyrics, a section count, a
  voice and a kit. Beats and durations are exact fractions of a beat, so nothing depends on floating point.
- An arrangement is built by a generator: any callable matching `ArrangementGenerator` that takes a `Work` and returns
  an `Arrangement`.

## Score representation

`to_ir(arrangement)` returns a plain dictionary in a canonical form: parts sorted by name, notes sorted by
`(beat, pitch, duration, velocity)`, beats and durations written as exact fractions in lowest terms. `canonical_json`
writes it with sorted keys and fixed separators, and `ir_hash` is the SHA-256 of that text. `from_ir` reads it back.
`toIR` and `fromIR` are aliases.

## Recording ids

`work--style[@venue][+treatment]`, where each part is lowercase letters and digits with single hyphens between
groups. `parse_recording_id` and `format_recording_id` are inverses.

## Pre-render checks

`run_stage(arrangement)` runs four checks and returns a `StageResult` (`to_dict()` / `to_json()`: stage name, verdict,
findings with `bar` and `kind`). `harmony-clash` blocks; `voice-leading` (parallel fifths and octaves),
`instrument-range` and `voicing` warn. The verdict is `blocked`, `waived`, `warn` or `pass`. The only way past a
blocker is `waive(arrangement, "harmony-clash", reason, bars=())`, which needs a written reason and records a `Waiver`
on the arrangement (not part of the score hash). `require_clear` raises `BlockedError` for an unwaived blocker.
Authored fixtures for every check are in `common_studio.check_fixtures`.

## Performance

`common_studio.perform` says how a score is played, without changing the score or its hash.

```python
config = PerformanceConfig.from_dict({"melody": "melody", "tempo": 96, "tonic": 62, "seed": 7, "swing": 0.5})
write_midi(perform(arrangement, config), "take.mid")
```

`swing`, `groove` and `accent` run from 0 to 1 and leave the melody part alone unless `melody_exempt` is false.
Fills and chord roll take their parameters under `effects`, and are off by default:
`"effects": {"fills": {"notes": 2}, "chord_roll": {"spread": 0.125}}`. `notes` is the most notes added to a part in one
bar, up to `MAX_FILL_NOTES`; `spread` is how many beats a chord takes to roll, up to `MAX_ROLL_SPREAD`. `perform/fills.py`
and `perform/chord_roll.py` say what each does.

Two more effects are set under `effects`, for example `{"rubato": {"sway": 0.1}, "desync": {"spread_ms": 12}}`:
`rubato.sway` is a seeded tempo curve that moves every part together by up to that many beats, leaving bar lines
alone (at most `MAX_RUBATO_SWAY`, 0.25); `desync.spread_ms` starts notes up to that many milliseconds early or late,
differently for each part (at most `MAX_DESYNC_MS`, 30). Both are 0 by default, and a larger value is refused.

Each player can be given traits of their own, such as `{"traits": {"bass": {"push": -0.5, "legato": 1}}}` under
`effects`. `push` (-1 to 1) plays ahead of or behind the beat and `steadiness` (0 to 1, neutral 1) lets the timing
wobble; `legato` (0 to 1) lengthens notes; `flair` (0 to 1) varies loudness and `confidence` (-1 to 1) raises or lowers
it. Every value but `steadiness` is neutral at 0. What each changes, and by how much at most, is in `perform/traits.py`.
`config.canonical_json()` is the merged configuration for hashing. The settings are listed in `perform/config.py`, and
the fixed effect order, with a slot for each later effect, in `perform/pipeline.py`.

## Built-in synthesiser

```python
result = synthesise(perform(arrangement, config), Tuning("just", tonic=62), "stems")  # from common_studio.render
```

One mono 48 kHz, 24-bit WAV stem per part, in pure Python with no other program and no samples. Every part has the same
plain voice, at the frequencies of the tuning given. The same input gives the same bytes in the same environment, which
`result.environment` records. The sound, timing and level rules are in `render/synth.py`.

## Rendering with FluidSynth (optional)

`common_studio.render.fluidsynth.render_stems(performance, manifest, soundfont, out_dir)` renders one WAV stem per part
with a FluidSynth you have installed yourself; the project does not ship or install it, and CI does not use it.
`soundfont` must be listed in the asset manifest. Without the program nothing is rendered and the result's `skipped`
says why. These stems do not carry the configured tuning or a choice of instrument per part; the module says more.

## Mixing

`common_studio.mix` has stem gain (`apply_gain`), a peaking EQ band (`apply_eq`), sidechain ducking (`apply_ducking`)
and stereo width (`apply_width`). Each takes 48 kHz channels and a configuration, such as
`GainConfig.from_dict({"gain_db": -3})`, and returns new lists. Each module states its formula, units and ranges.
None of them clips.

## Reverb

`common_studio.mix.reverb.apply_reverb(channels, manifest, impulse, ReverbConfig(mix))` convolves a 48 kHz signal with
an impulse response listed in an asset manifest, and keeps the tail. The module gives the formula and the file format.

## Mastering

```python
result = master([left, right], MasterConfig.from_dict({"target_lufs": -16, "ceiling_dbtp": -1}))
```

`common_studio.master` amplifies and limits a 48 kHz mix towards the loudness target while keeping its true peak at or
below the ceiling, both measured by `common_studio.audio`. Check `result.passed`: a target that cannot be reached is not
an error, and `result.message` gives what was measured instead.

## Post-master verification

`common_studio.verify.verify_master` checks a written master and its stems: integrated loudness within 0.5 LU of the
target, true peak at or below the ceiling, length within 0.1 s of the performance plus its tail, every stem above
-60 dBFS, and a second render with the same SHA-256 hashes. The caller passes the render function. It returns the same
`StageResult` as the pre-render checks, naming every check that failed; the rules are in `verify/post_master.py`.

## Clearance certificate

`common_studio.certificate.write_certificate` writes a release's `provenance.json`: the three evidence records, every
asset with its licence and attribution, the merged configuration and seed, the environment, every check result with its
waivers, and the SHA-256 of the master, each stem and the MIDI file. It first scans the whole certificate and writes
nothing if it finds a private key, a token in a listed provider format, a URL with credentials or a token parameter, or
a machine-specific path. The scan knows formats, so it cannot catch every secret. The schema is `certificate.SCHEMA`.

## Ingest and the licence-evidence gate

`common_studio.ingest` reads ABC (`parse_abc`), uncompressed partwise MusicXML (`parse_musicxml`), Standard MIDI
Files of format 0 or 1 (`parse_midi`) and a documented subset of LilyPond (`parse_lilypond`) into `Work`,
`Arrangement` and `Part` on a `BeatGrid`. A beat is the unit of the time signature's lower number. A parser fails only
with `ParseError`; each one is fuzz-tested.

`ingest(data, fmt, evidence, out_dir=..., origin=...)` (or `ingest_file(path, evidence, out_dir=...)`) enforces the
sourcing policy in `policy/sourcing-and-asset-licence-policy.md`:

- `composition`, `edition` and `lyrics` each need `source`, `basis`, `checked_at` and `checker`; `lyrics` may say
  `value: none` and still needs the four fields. Otherwise `EvidenceRefused` names every missing or incomplete record.
- A banned source (`SourceRefused`) is refused even when the tune is in the public domain. A verify-only or
  unregistered source is written with `gate.status: flagged` until a maintainer who is not one of the checkers
  confirms it (`confirmed_by=`). Sources are classified by `SourceRegistry`; maintainers add entries with
  `DEFAULT_REGISTRY.with_entries(SourceEntry(...))`.
- An accepted work is written to `<out_dir>/<work id>/work.yaml` with its evidence and the class of every source.

Authored fixtures for all four formats, and the `work.yaml` the gate writes for each, are in
`src/common_studio/ingest/fixtures/`; `python -m common_studio.ingest.fixture_evidence` regenerates the `work.yaml`
files.

## Catalogue and stage runner

`common_studio.catalog` keeps one SQLite file in WAL mode. Its schema version is `user_version`, and the numbered
migrations in `catalog/migrations.py` are applied when a file is opened. `Catalog.events(recording_id=None)` lists the
event log: one event (stage, recording id, input hash, verdict, finished at in UTC) for every stage execution.

```python
with Catalog("catalogue.sqlite") as catalog:
    runner = StageRunner(catalog)
    runner.register("name", func, inputs=[...], outputs=[...], config={...}, seed=1, assets={name: sha256})
    result = runner.run("work--style", score_hash=..., waivers=...)
```

`func(ctx)` reads `ctx.inputs`, writes `ctx.outputs` and fails by raising. Declare an upstream output as an input of
the stage that reads it. A stage is skipped only when its last run passed with the same input hash, its outputs still
match their recorded hashes and no earlier stage has run since; a failure stops the run.

With no recording id (an ingest), declare the file being ingested as the stage's first input: its hash is the event's
input hash, which is None if there is no such file. The catalogue records output paths relative to its own folder, and
only the file name for an output outside it.
