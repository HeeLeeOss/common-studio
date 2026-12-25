# Spec coverage: `docs/spec/common-studio.md`

Generated 2026-12-25T14:08:27.292Z from the spec at commit `314ab5b0d3db64a0fec5aa886af4603b046a09b0`, over 6 merged pull requests.

## Pull requests read

- https://github.com/HeeLeeOss/common-studio/pull/20 (merged 2026-12-23T22:24:18Z)
- https://github.com/HeeLeeOss/common-studio/pull/21 (merged 2026-12-24T00:13:10Z)
- https://github.com/HeeLeeOss/common-studio/pull/22 (merged 2026-12-24T04:13:47Z)
- https://github.com/HeeLeeOss/common-studio/pull/23 (merged 2026-12-24T12:14:09Z)
- https://github.com/HeeLeeOss/common-studio/pull/25 (merged 2026-12-24T14:20:55Z)
- https://github.com/HeeLeeOss/common-studio/pull/26 (merged 2026-12-25T08:03:21Z)

## Coverage

| AC | Status | Evidence |
| --- | --- | --- |
| AC-12 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/22, \`tests/test_catalog_migrations.py\`: \`test_an_empty_file_is_migrated\`, \`test_a_version_0_file_is_migrated_and_keeps_what_it_held\`, \`test_migrations_are_applied_in_order\` and \`test_a_new_catalogue_is_one_file_in_wal_mode_at_the_current_version\`. They check WAL mode and \`user_version\` against \`catalog/db.py\` and \`catalog/migrations.py\`. The one CI check succeeded, with none failed or pending. |
| AC-13 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/22, \`tests/test_catalog_events.py\`: \`test_two_stages_append_one_event_each\` \(fields and UTC time read back\), \`test_a_skipped_stage_adds_no_event\`, \`test_a_failed_execution_appends_an_event\`, \`test_events_are_listed_per_recording\` and \`test_a_refused_ingest_is_recorded_with_no_id_and_the_hash_of_its_input_file\`. |
| AC-14 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/22, \`tests/test_catalog_runner.py\`. Skip: \`test_nothing_changed_skips_every_stage\`. Re-run on each kind of input: separate tests change the input file, upstream output, score hash, waivers, config, seed, assets and project version. Missing or altered output, with downstream invalidation: \`test_an_output_that_no_longer_matches_runs_its_stage_and_those_after_it\` and \`test_everything_after_a_rerun_stage_runs_again_even_with_no_shared_files\`. Failure: \`test_a_failure_names_the_stage_and_stops_the_run\` and \`test_a_failed_stage_runs_again_though_its_inputs_are_the_same\`. |
| AC-16 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/23, \`tests/test_perform_effects.py\`: \`test_onsets_and_velocities_with_the_exemption_on_and_off\` and the per-effect tests, on a fixture arrangement. \`tests/test_perform_config.py\` holds the two refusals \(\`test_a_configuration_without_a_tempo_is_refused\`, \`test_a_configuration_naming_an_unknown_part_is_refused\`\) and \`test_performing_leaves_the_score_its_schema_and_its_hash_unchanged\`. The unknown part is refused in \`perform\(\)\`, where the arrangement is first known. |
| AC-19 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/20, \`tests/test_tuning.py\`: \`test_each_pitch_class_is_within_a_hundredth_of_a_cent\` covers all twelve pitch classes, three systems and two tonics \(60 and 63\), against values computed from the definitions. \`test_a4_is_440_and_the_tonic_is_equal_tempered_in_every_system\` and \`test_cents_offset_is_added_to_any_system\` cover the reference pitch and the offsets. The ratios and the fifth chain from -3 to +8 in \`src/common_studio/tuning.py\` match the row. |
| AC-20 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/21, \`tests/test_assets.py\`. Accepted: \`test_public_domain_with_a_basis_is_accepted\`, \`test_a_dedication_is_accepted\` and \`test_an_attribution_licence_is_accepted_and_exposes_its_attribution\`. Refused: \`test_a_refused_licence_names_the_entry_and_the_licence\` \(non-commercial, no-derivatives, share-alike, copyleft, custom, unknown\), \`test_a_missing_required_field_is_refused_and_named\` \(including a missing licence\), \`test_a_missing_attribution_is_refused\` and \`test_bytes_that_do_not_match_the_sha256_are_refused\`. \`ALLOWED_LICENCES\` in \`src/common_studio/assets.py\` matches the licences named in policy section 7.1. The row's case text was truncated in the material, so this verdict covers the visible text and the full required evidence. |
| AC-24 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/25, \`tests/test_loudness.py\`: \`test_tech_3341_signal_reads_its_published_value\` \(signals 1 to 5, within 0.1 LU\) and \`test_full_scale_997_hz_sine_in_one_channel_of_stereo_reads_minus_3_01\`, plus a mono case and an absolute-gate case. \`tests/test_true_peak.py\` runs signals 15 to 19 in mono and stereo within +0.2/-0.4 dB. All signals are generated in the test code, and the meter is the project's own, with 8x oversampling. |
| AC-31 | UNVERIFIED | https://github.com/HeeLeeOss/common-studio/pull/26 delivers \`policy/clean-room-review-M4.md\`, but the host-read facts for that pull request show no attestation, which a row resting on a person's signed review also needs. The record itself has the required content: a named reviewer who states they are not an agent, a signature, a date, commit f15209ddcb8292345fa486150cb1d01967f6d053, and 50 files each marked "Yes, authored new". That list includes every file changed in pull requests 20, 21, 22, 23 and 25. A comment on pull request 26 by the named reviewer, naming AC-31 and confirming the review and signature are theirs, would settle it. |

## Uncovered

None.

Unverified: AC-31.

## Notes

- checks on pull request 20 given to the reader: 1 of 1 succeeded
- commits of pull request 20 given to the reader: 1 of 1 signed off
- the CI log tail of 1 check\(s\) of pull request 20 was given to the reader
- checks on pull request 21 given to the reader: 1 of 1 succeeded
- commits of pull request 21 given to the reader: 1 of 1 signed off
- the CI log tail of 1 check\(s\) of pull request 21 was given to the reader
- checks on pull request 22 given to the reader: 1 of 1 succeeded
- commits of pull request 22 given to the reader: 2 of 2 signed off
- the CI log tail of 1 check\(s\) of pull request 22 was given to the reader
- checks on pull request 23 given to the reader: 1 of 1 succeeded
- commits of pull request 23 given to the reader: 1 of 1 signed off
- the CI log tail of 1 check\(s\) of pull request 23 was given to the reader
- checks on pull request 25 given to the reader: 1 of 1 succeeded
- commits of pull request 25 given to the reader: 2 of 2 signed off
- the CI log tail of 1 check\(s\) of pull request 25 was given to the reader
- checks on pull request 26 given to the reader: 1 of 1 succeeded
- commits of pull request 26 given to the reader: 1 of 1 signed off
- the CI log tail of 1 check\(s\) of pull request 26 was given to the reader
- reference document given to the reader: policy/sourcing-and-asset-licence-policy.md

---

Advisory: this report blocks nothing; the gap-fix round is the lane's (`IgniteSpecCoverageFixRounds`).
