# Clean-room review of milestone M4

This record is released under CC0-1.0.

Reviewer: Jason Carter

Date of the review: 2026-12-25

Repository and commit reviewed: HeeLeeOss/common-studio, commit f15209ddcb8292345fa486150cb1d01967f6d053

Review page fingerprint (sha-256 over the files shown, in order): 76718776a3640a359721f8fa9348a8b3990a8271d25aaa46aa1ddaa9d4d49113

Files read: all 50 files listed below.

What I compared the files with: Everything in the codebase was written fresh, no file ever close to looking like it was copied

How I compared: I used the clean-room review page. It reads the reference folder on my own computer and highlights every run of 8 or more words that a file shares with it (2265 reference text files were read; 16729 were skipped as binary, very large, empty or unreadable), and it shows each file beside the most similar reference file. I looked at each file and answered yes or no for it.

What I found:

I found no copied text, configuration values, arrangement sources, skills or assets. I answered yes, authored new, for all 50 files.

My answer for each file. Yes means I found the file was written new and nothing was copied. No means I found copied text, or something too close to copying.

| File | sha-256 of the file shown | My answer | My note |
|---|---|---|---|
| src/common_studio/catalog/__init__.py | 70a78f52204bad2a260f4602de6c5c412417bcc9f01772f5158deb25dd38e687 | Yes, authored new |  |
| src/common_studio/catalog/db.py | 2ab1dd620c63f91f0264dbe708ba0e9f63239deaae74487bb04d3a8ff238c8a9 | Yes, authored new |  |
| src/common_studio/catalog/migrations.py | b8b5ebe2fbaa8676b5294760be3980bfd1b8562e14d5816f59b8df9c5f52d3e4 | Yes, authored new |  |
| src/common_studio/catalog/runner.py | cb44e9cbe00deecc135adffafb6d48aa2365f0258452822d6d0ee23dde954a4d | Yes, authored new |  |
| tests/test_catalog_events.py | f41cd889e2f00598173896ac0aeb140a2d56c4ac19359d63c335ffa3dbf6de06 | Yes, authored new |  |
| tests/test_catalog_hardening.py | 6a4ba8561517e3db3a3d508a1c5a4b7f81abea515084a4109a9fc48843bfffc6 | Yes, authored new |  |
| tests/test_catalog_migrations.py | 757f21015d1e357fee7843539743bffbe6fd364c49dc3e79c9862c0b893e1dc2 | Yes, authored new |  |
| tests/test_catalog_runner.py | ac7c3f87637f79d41f0b71e30fb193bec6bb788446ff1211f9c6e7dab4bfbfd4 | Yes, authored new |  |
| src/common_studio/perform/__init__.py | 355757647a246e806262dbaf36e5c4d4457b963e030ebe5f23c7db7a4ca75331 | Yes, authored new |  |
| src/common_studio/perform/accent.py | 698e8453c6b76a395ed9255d595e6977790884b2031efbaac246abf43ce05042 | Yes, authored new |  |
| src/common_studio/perform/config.py | b64f8999f11e234c7aedf67d12864553e2943c17bc9426a23cf4a796b5df59b0 | Yes, authored new |  |
| src/common_studio/perform/groove.py | b6277cc3b88d7464e18c13be5f7d385bcccdd8b3e9ee7f72fc335b1836dce30c | Yes, authored new |  |
| src/common_studio/perform/midi.py | e18f1798f50a8fc385916f539531949d74efcd8cf1a1d2bf3c7afca0045205d4 | Yes, authored new |  |
| src/common_studio/perform/model.py | e9eccb05f722b5a8b36a337f0e8ef023d54768de1778073bf664e1cac8a8dffa | Yes, authored new |  |
| src/common_studio/perform/pipeline.py | d5e9f8aeab9894f1fab8b4aab7eecf81e4bb58f854a7b0ec0a197891cab5db0c | Yes, authored new |  |
| src/common_studio/perform/swing.py | 981832675fb4de4b2873e05af3ea0b081141b021b24974c1ed54d8722d693818 | Yes, authored new |  |
| tests/test_perform_config.py | e19f6cfb2540aaec45e34ed631b9b32a7775fc57bf65cbff10ad12fe39f33063 | Yes, authored new |  |
| tests/test_perform_edges.py | 142fee9f144f445b94dd4ae76d80703ef2e5f426dca8d6b070362addcf8531d7 | Yes, authored new |  |
| tests/test_perform_effects.py | 678cdd26814f42cce134e427ad117e12160307461a11df0e230b26a7cae497ab | Yes, authored new |  |
| tests/test_perform_midi.py | d2a3e9a68a704c6eea024e3c04b9155296f032acc733877f004da2e2d112bff1 | Yes, authored new |  |
| tests/test_perform_pipeline.py | f0dbccbae6bc5b437c850d5ecf6c0eaa3b49cf2f9fd2f794e80984d53f697e5c | Yes, authored new |  |
| src/common_studio/tuning.py | 13e50bf7805656477a56a26637275acc1331f1e4f8fc2492d592f8a34eae6ab0 | Yes, authored new |  |
| tests/test_tuning.py | dca0039593d8a338ce6b4ff9127ddcf88d1e995623990099c66f328272887d83 | Yes, authored new |  |
| src/common_studio/assets.py | e34f3ef9181a30a4d8728cf67ed2dc56b5c60e87fae676d747f28e5fe3368e08 | Yes, authored new |  |
| tests/fixtures/assets/manifest.json | 84aa4a47889fb06857a062ead86c4375249bca039f2b3e1ca05d5ad605aef20e | Yes, authored new |  |
| tests/fixtures/assets/reed-pipe.txt | f6dc875659c2f575de29cf933855317b1307a247e79b93a293deb6203fb0d878 | Yes, authored new |  |
| tests/fixtures/assets/soft-tick.txt | 4ab2495a0581c49f7b5748df0edebb2c3b3f3f732d1e746939f61397af513254 | Yes, authored new |  |
| tests/fixtures/assets/tiny-room.txt | 9defde0be28588b0f721c7a60f999a939ab1c8222b5801481e791e502e0a9de1 | Yes, authored new |  |
| tests/test_assets.py | 22711518a97881ba2b8f4573bb0fce1b48e280ddf661330bbbe627a1b7a47c0c | Yes, authored new |  |
| tests/test_assets_hardening.py | 243c68b6bd2fe26f557ed361e0c5462f393cf1407c487a2500fe773bc68a9cdb | Yes, authored new |  |
| src/common_studio/audio/__init__.py | 5a1004f5de0b5d9eeee8fd822ef39559f540f11409c719a502f5a6e9a2432971 | Yes, authored new |  |
| src/common_studio/audio/loudness.py | c07051fc327e2c502311174a9ee6cdd64651328477ddbb15a6af5f2be0e3afdf | Yes, authored new |  |
| src/common_studio/audio/signal.py | a5880616e26668bbaa01afa1659aa18a9a7bb0f4e26daafa145dc9677dd990a3 | Yes, authored new |  |
| src/common_studio/audio/true_peak.py | b747e7a6511caf57a85dcbf414a3cf4f4d8ac7a3896f897a9fa83d0395b4f47a | Yes, authored new |  |
| src/common_studio/environment.py | 9e61270751e12cf1364aad88fbe33593e6e8c23f9e2e8fb67ff4af1e3f1e9914 | Yes, authored new |  |
| tests/test_audio_imports.py | 5a0439e1e7835a60ef7dd489f715130f29d86763887bef549717ec912a8cc3e5 | Yes, authored new |  |
| tests/test_environment.py | 183a6f375435d2a2d7fc8ed5fbe8b05a0f10e728090d90c93c1aaaa5ce414870 | Yes, authored new |  |
| tests/test_loudness.py | d86dbfda9d7855fd56e9a9a07ee07efcab481c11c549300d442f7fd9fd55dd77 | Yes, authored new |  |
| tests/test_meter_edges.py | 17a28af70bbdf8990df0625f4bb3259730c6380b22d01f0d744a959cce738770 | Yes, authored new |  |
| tests/test_true_peak.py | cd66abb0309f8ab6c447bfd2e3da162f365213b486b58ad5f3cde72597df75b7 | Yes, authored new |  |
| .gitattributes | fe7206bcc2f6c127f68b6a5fe76729a326238c77cc06b63b1cf4b8336079f511 | Yes, authored new |  |
| PLAN.md | 1d2aed298687924aeb962d14475cab9e5ee62447c89b7f948b19624140a1d8df | Yes, authored new |  |
| README.md | e2c6440c3be5e89eaf4d0a64d264b523ec24db3fa1e768f05fa19773ebb2b9a3 | Yes, authored new |  |
| STATUS.md | 4fd3b2226f6c0552381cfd8eb6c7e7ea694626a72ae231fd4c27658abe946c0e | Yes, authored new |  |
| docs/spec/common-studio.md | 784065b0cf2a3688e7019311bfd6a5a1c9a67b594a9533544c6f1c6efcf8ec0e | Yes, authored new |  |
| receipts/common-studio-catalog-015-8cbf99d24c900a1e.json | 6b3cbe945755ac93f50af1011af5ae29170be4773f33eacaaa87285131906842 | Yes, authored new |  |
| receipts/common-studio-loudness-019-fb8a1798d37c526e.json | caa29d1cefd2c4c5cb9afb7b0b98cb9923369d93b08adb6c3260ead8b7969b76 | Yes, authored new |  |
| receipts/common-studio-manifest-018-a35dba04b455e617.json | 7542a5c3994a0c72b1040009eb5ac829f95f7088c4be9a9e351f0427ab8421c5 | Yes, authored new |  |
| receipts/common-studio-performance-016-69ca9f6aad5fd0eb.json | 29366554be71680e6c06e20cf2919ccb57558e5ef3d7e1e401de9dbac37d6830 | Yes, authored new |  |
| receipts/common-studio-tuning-017-474025e9771825a9.json | dcdad4b0259feb16ab598afaa143f5478e6533852dcd74916b7bbf79223c9d5e | Yes, authored new |  |

Things I could not check, and why: 16729 reference file(s) were skipped (binary, over 2 MB, empty, unreadable, or in a version-control, virtual-environment or package folder), so the page could not find copied text in them.

I am not an AI agent. I made this statement myself, after the comparison described above.

Signed: Jason Carter
