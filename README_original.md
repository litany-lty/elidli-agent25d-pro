# Agent25D Pro

Agent-native 2.5D stylized anime production toolchain backed by **Blender 5.3.0 Eevee NPR + Grease Pencil v3 + Compositor**, **FFmpeg 8.0.1**, and a preserved **v0.1.0 CPU Pillow animatic** compatibility backend (`schema_version = 1`). No generative video models are used; all scenes, characters, rigs, textures, VFX, and audio assets are locally generated, editable (`.blend` / `.wav` / `.json`), and licensed under `CC0-1.0`.

## Quick Start

```bash
# 1. Verify Blender 5.3+, FFmpeg, Metal GPU, and Python packages
python3 -m agent25d doctor --smoke --write-lock

# 2. Verify all 32 registered CC0 asset manifests & SHA-256 digests
python3 -m agent25d catalog --verify-hashes

# 3. Validate v1 animatic, 7s benchmark, and 30s Act II projects
python3 -m agent25d validate projects/animatic_v1_sample/project.json
python3 -m agent25d validate projects/benchmark/project.json --profile final
python3 -m agent25d validate projects/duel_act2/project.json --profile final

# 4. Run full unit + Blender integration test suite (25 tests)
python3 -m unittest discover -s tests -v
```

## Key Deliverables
- **7s 1080p/24fps Benchmark Film 《月下·断风》** (5 shots, 168 frames, 1920×1080, synced 48kHz stereo audio):
  - `renders/benchmark/final/yue_xia_duan_feng_1080p.mp4`
  - `reports/benchmark_perf.json`
  - `reports/benchmark/inspect/final/` & `reports/benchmark/reviews/`
- **30s Act II Asset Reuse Validation** (8 shots, 720 frames, 960×540, zero code edits, 100% JSON-only authoring):
  - `renders/duel_act2/preview/duel_act2_30s_540p.mp4`
  - `reports/reusability_metrics.json`
- **Editable Blender Source Assets & Compiled Shots**:
  - Characters: `assets/characters/swordsman_v1/swordsman.blend`, `assets/characters/opponent_v1/opponent.blend`
  - Environment: `assets/environments/moon_forest_v1/moon_forest.blend`
  - Actions: `assets/motions/actions_lib.blend`
  - Compiled Shots: `build/benchmark/<shot_id>/<shot_id>.blend`

## CLI Commands
`doctor` · `catalog` · `validate` · `build` · `preview` · `render` · `inspect` · `assemble` · `review` · `lip-tracks`

Exit codes: `0` OK · `2` Schema/Validation/Path Security · `3` Environment/Dependency · `4` `manual_required` (unapproved/unknown asset or unsupported backend) · `5` Render/QC failure.

## Current character & performance candidate: Lookdev v7 (NOT art-approved)
Two independently art-directed characters with distinct headgear, clothing,
armor, scarf, chest emblem and sword guards are built as editable Blender
sources, with 131 added slash/parry animation-channel breakdown keys and a
32→40→32 mm action-camera lens pull. This remains offline procedural
production; **no generated-video model** is used.

- Character turntable portfolio: `reports/lookdev_v7/character_portfolio.jpg`
- Editorial character close-ups: `renders/lookdev_v7/swordsman_closeup_1080p.png`
  and `renders/lookdev_v7/opponent_closeup_1080p.png`
- 2.5-second fully rendered performance proof: `renders/lookdev_v7/s04_performance_540p.mp4`
- Five-pair A/B: `reports/lookdev_v7/lookdev_comparison.jpg`
- Character bible: `reports/lookdev_v7/ART_DIRECTION.md`
- Agent-readable quality checks: `reports/lookdev_v7/performance_qc.json`
- Original approved assets and 7-second final film remain unchanged.

Rebuild a new version **including custom Action animation**:

```bash
AGENT25D_REBUILD_MOTIONS=1 bash scripts/rebuild_lookdev_candidate.sh lookdev_v8
python3 scripts/review_character_performance.py --candidate lookdev_v8
python3 scripts/compare_lookdev.py --baseline lookdev_v5 --candidate lookdev_v8
```

The V7 lookdev is engineering-verified but is **not** a finished film or
professionally art-approved character set.

## Prior visual-quality iteration: Lookdev v5 (NOT art-approved)
The registered production assets and the original final videos remain unchanged. The
v5 candidate is isolated under `build/lookdev_v5/assets/` and `renders/lookdev_v5/`.
It upgrades character shape and angular hair, garment silhouette, irregular flagstone
painting, atmosphere cards, fill light, and portrait composition. Technical validation
passed, but primitive-based characters and action acting **still fall short of
professional feature-quality animation**; no numerical metric substitutes for art review.

Rebuild a new isolated candidate, preserving v5:

```bash
bash scripts/rebuild_lookdev_candidate.sh lookdev_v6
python3 scripts/compare_lookdev.py --baseline lookdev_v3 --candidate lookdev_v6
```

Review `reports/lookdev_v5/lookdev_comparison.jpg`, `reports/lookdev_v5/README.md`,
and the short `renders/lookdev_v5/s04_preview_540p.mp4` if generated.
Source rollback copy: `backups/lookdev-v3-prequality-20261130-151844/`.
Do not promote candidate assets without reviewing faces, poses, silhouettes,
contacts, grading and scene consistency on the entire 7-second benchmark.
