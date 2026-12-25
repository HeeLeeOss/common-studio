# Spec coverage: `docs/spec/common-studio.md`

Generated 2026-12-25T15:22:13.875Z from the spec at commit `314ab5b0d3db64a0fec5aa886af4603b046a09b0`, over 6 merged pull requests.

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
| AC-12 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/22 delivers \`src/common_studio/catalog/db.py\` and \`migrations.py\` \(WAL mode, \`user_version\`, numbered migrations\). They are proven in \`tests/test_catalog_migrations.py\` by \`test_an_empty_file_is_migrated\`, \`test_a_version_0_file_is_migrated_and_keeps_what_it_held\`, \`test_a_new_catalogue_is_one_file_in_wal_mode_at_the_current_version\`, \`test_migrations_are_applied_in_order\` and \`test_only_the_migrations_after_the_files_version_are_applied\`. The CI check succeeded. |
| AC-13 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/22 \`tests/test_catalog_events.py\`: \`test_two_stages_append_one_event_each\` reads back stage, id, input hash, verdict and UTC time. \`test_a_skipped_stage_adds_no_event\`, \`test_a_failed_execution_appends_an_event\` and \`test_events_are_listed_per_recording\` cover the skip, the failure and the listing. \`test_a_refused_ingest_is_recorded_with_no_id_and_the_hash_of_its_input_file\` covers the refused ingest. |
| AC-14 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/22 \`src/common_studio/catalog/runner.py\` with \`tests/test_catalog_runner.py\`. Skip: \`test_nothing_changed_skips_every_stage\`. Re-run on each named input: the tests for a changed input file, upstream output, score hash or waiver, stage setting \(config, seed, assets\) and project version. Re-run after a failure: \`test_a_failed_stage_runs_again_though_its_inputs_are_the_same\`. Missing or altered output and downstream invalidation: \`test_an_output_that_no_longer_matches_runs_its_stage_and_those_after_it\` and \`test_everything_after_a_rerun_stage_runs_again_even_with_no_shared_files\`. Failure: \`test_a_failure_names_the_stage_and_stops_the_run\`. |
| AC-16 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/23 \`tests/test_perform_effects.py\` \(\`test_onsets_and_velocities_with_the_exemption_on_and_off\`, plus the per-effect tests with the exemption on and off\) compares onsets and velocities on a fixture arrangement. \`tests/test_perform_config.py\` holds the two refusals \(\`test_a_configuration_without_a_tempo_is_refused\`, \`test_a_configuration_naming_an_unknown_part_is_refused\`\) and \`test_performing_leaves_the_score_its_schema_and_its_hash_unchanged\`. |
| AC-19 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/20 \`src/common_studio/tuning.py\` with \`tests/test_tuning.py\`. \`test_each_pitch_class_is_within_a_hundredth_of_a_cent\` runs all twelve pitch classes for three systems and two tonics \(60 and 63\) against values computed from the definitions. \`test_a4_is_440_and_the_tonic_is_equal_tempered_in_every_system\` and \`test_cents_offset_is_added_to_any_system\` cover the reference pitch and the offsets. |
| AC-20 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/21 \`src/common_studio/assets.py\`, whose allowed set matches the licences named in policy section 7.1, with \`tests/test_assets.py\`. Accepted: public-domain with a basis, a dedication, and CC-BY-4.0 with its attribution exposed. Refused: \`test_a_refused_licence_names_the_entry_and_the_licence\` \(non-commercial, no-derivatives, share-alike, copyleft, custom, unknown\), \`test_a_missing_required_field_is_refused_and_named\` \(including a missing licence\), \`test_a_missing_attribution_is_refused\` and \`test_bytes_that_do_not_match_the_sha256_are_refused\`. The end of the row's case text was truncated in the material, but its required-evidence column is complete and is met. |
| AC-24 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/25 \`src/common_studio/audio/loudness.py\` \(K-weighting, absolute and relative gates\) and \`true_peak.py\` \(8x oversampling\). \`tests/test_loudness.py\` has \`test_tech_3341_signal_reads_its_published_value\` for signals 1 to 5 and the 997 Hz sine reading -3.01 LUFS in mono and in one stereo channel, within 0.1 LU. \`tests/test_true_peak.py\` covers signals 15 to 19 in mono and stereo within +0.2/-0.4 dB. All signals are generated in the test code. |
| AC-31 | COVERED | https://github.com/HeeLeeOss/common-studio/pull/26 \`policy/clean-room-review-M4.md\` names commit f15209ddcb8292345fa486150cb1d01967f6d053, lists 50 files including every file changed in PRs 20, 21, 22, 23 and 25, and marks each "Yes, authored new". It is signed by a named person, Jason Carter, who states they are not an AI agent, and is dated 2026-12-25. On the same pull request, jdev1977 \(MEMBER\) attests for AC-31 that they are the named reviewer and made and signed the review themselves against that commit. The record discloses that 16729 reference files were skipped by the comparison page; this limits the review but is not something the row's required evidence excludes. |

## Uncovered

None.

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
- attestation by jdev1977 \(MEMBER\) for AC-31 on pull request 26 was given to the reader \(`https://github.com/HeeLeeOss/common-studio/pull/26#issuecomment-8069112004`\)
- reference document given to the reader: policy/sourcing-and-asset-licence-policy.md

---

Advisory: this report blocks nothing; the gap-fix round is the lane's (`IgniteSpecCoverageFixRounds`).
