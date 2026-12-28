# FloodShift

FloodShift asks whether adding surface elevation and slope to Sentinel-1 radar imagery improves temporary floodwater maps on held-out flood mapping activations. It also asks how terrain changes the reliability of predicted flood probabilities.

**28 December 2026 · Framework v2.0 · Stage 03B3 in progress, paused after the first pilot tile**

The CPU pipeline has processed **1 of 407 development tiles** and verified 16 windows. The next step is to test interruption and recovery on the second tile. All 103 test tiles remain sealed. No model has been trained or evaluated.

## Frozen portfolio split

An activation is a mapping response that can cover several areas. FloodShift keeps every area and tile from each selected activation in one partition. The frozen split spans 24 country tags and six regions.

| Partition | Activations | Areas | Tiles | Planned windows | Processed tiles |
| --- | ---: | ---: | ---: | ---: | ---: |
| Training | 14 | 57 | 295 | 4,720 | 1 |
| Validation | 5 | 8 | 112 | 1,792 | 0 |
| Test, sealed | 5 | 19 | 103 | 1,648 | 0 |
| **Total** | **24** | **84** | **510** | **8,160** | **1** |

Each 1,024 × 1,024 tile contributes 16 nonoverlapping 256 × 256 windows. The pipeline records window coordinates and retains empty windows. The development workload has 294 training tiles and 112 validation tiles left, or **6,496 windows**.

### Why hold out activations?

The catalogue does not establish which activations describe independent disasters. Framework v2.0 therefore focuses on reproducible comparisons against the supplied reference maps for held-out activations. The original independent-disaster study remains paused.

The split uses seed 42 and a 5–60 tile size screen. Selection used metadata only. Across 165 cross-partition activation pairs, the audit found no direct footprint contact, shared listed source product or other known direct link. **103 pairs remain indirectly connected** through excluded activations. The size screen, regional balancing and five test activations limit interpretation. Results will be descriptive. They cannot establish disaster independence, geographic transfer, physical accuracy or causation.

## Stage 03B3 acquisition and recovery

The official GEOID-Flood index matched all **2,035 development files** (3,220,898,802 published bytes). Each tile requires pre-event and event-time radar, surface elevation, a reference label and a validity mask. The pipeline retrieves selected byte ranges, verifies file hashes and freezes the inputs before requesting the two target files.

- **Offline checks.** Colab passed 132 rejection tests, two deterministic synthetic replays and a synthetic GeoTIFF test. The rehearsal recorded zero forbidden calls and zero real data reads.
- **First real tile.** Drive throttling interrupted the initial attempt after five files had been verified. The retry reused those files and completed `EMSR235-1-0` with 22 indexed outputs and 16 windows. Run `20261228T142044Z_f8fda87862` records the completed tile. The two-tile pilot remains open.
- **Current hold.** The v3 storage forecast counted a one-time allowance once per tile. Recovery v4 counts it once, reducing the projected working storage from 133.80 GB to 46.43 GB against a 92.42 GB budget. The corrected restart passed a local simulation. A live Colab restart is still pending.

### Next checkpoint for the project owner

Use the private synchronized workspace. A public clone lacks the external receipt, access records and data needed for recovery.

1. Stop the previous worker. Open `03_notebooks/02_preprocessing/Stage03B3_Recovery_v4.ipynb` in a fresh CPU Colab runtime.
2. Run cells 1 and 2 in resume mode. Supply the owner-held grant digest and latest `29_hold` receipt. Recheck storage and confirm one completed tile. Save the new opening receipt outside Colab before running cell 3.
3. Confirm the worker skips the first tile and interrupts processing of `EMSR235-1-1` as planned. Save the new receipt and restart to verify Drive recovery and replay both tiles.
4. Proceed only after the recovered outputs match the uninterrupted replay. Finish the remaining 293 training tiles, freeze input logic, then process the 112 validation tiles.

Gate 1 remains conditional, Gate 2 remains pending and physical alignment remains inconclusive. Stage 04 and model fitting remain on hold. Test access requires separate approval. Test outcomes stay sealed until predictions are locked and Gate 4 requirements are met.

## What the dataset audit revealed

**41 of 210 activations in the main catalog appear in both training and test sets.** A model evaluated on the published split could encounter a different area of a flood it saw during training. FloodShift uses the published partitions only to track source provenance.

The audit covered both [GEOID-Flood v1.1 catalogs](https://huggingface.co/datasets/links-ads/geoid-flood/tree/5952ee373f64fdb2a8f45705d78e78d44a62afcd) using metadata only.

| Catalog | Tiles | Activations | Countries |
| --- | ---: | ---: | ---: |
| Main | 10,935 | 210 | 64 |
| Additional held-out | 1,301 | 9 | 9 |
| Combined, counting each country once | 12,236 | 219 | 65 |

Across 964 activation–area pairs, the combination of `event_id`, `tile_id` and `bbox_id` uniquely identified every tile. Fifty activations spanned multiple official partitions. The spatial audit flagged 1,864 potential overlaps between tiles from different activations, including 266 across partitions. Repeated coverage alone does not establish whether two activations describe the same disaster.

## Earlier engineering sample

Stage 01 used the official **EMSR712** sample. All 518 files (1,281,022,251 bytes) matched the publisher’s SHA-256 checksums. The sample contains 517 rasters and one CSV across 47 tiles in two areas. The entire activation stays outside the frozen portfolio, including the area assigned to the publisher’s test set.

## Stage 02 findings on EMSR712

### Coverage depends on class and location

The provisional comparison requires positive finite power in all four radar channels, supported elevation and a complete 3 × 3 slope neighborhood. It retains **29,993,531 of 30,158,841 eligible tile pixels (99.452%)**. Both radar-only and terrain-assisted models must use the same locations for paired scoring.

| Reference class | Eligible | Radar and elevation exclusions | Additional border exclusions | Retained | Total loss |
| --- | ---: | ---: | ---: | ---: | ---: |
| Background | 28,377,652 | 15,785 | 104,197 | 28,257,670 | 0.423% |
| Permanent water | 566,258 | 26,895 | 2,406 | 536,957 | 5.174% |
| Temporary floodwater | 1,214,931 | 11,651 | 4,376 | 1,198,904 | 1.319% |
| **Total** | **30,158,841** | **54,331** | **110,979** | **29,993,531** | **0.548%** |

Flood losses reached **4.560% in area 10 and 0.470% in area 3**. Event VH alone accounted for 11,443 of 11,651 flood exclusions before the border rule. Removing or permuting targets left support unchanged in all 47 tiles. Selective coverage limits where future results apply. Its effect on model scores is unknown.

These are tile-pixel counts for one development activation before geographic deduplication. The audit excluded all 19,124,231 pixels labelled `255`, including 17 marked valid by the separate validity mask. Inputs alone determine coverage. Labels enter only when calculating eligibility and summarizing losses.

### Grid agreement and physical alignment

All 517 raster headers passed the sample-specific 1 micrometre corner-displacement check. The original exact-transform test still fails for 42 elevation rasters. Maximum displacement was 1.87 nanometres on the nominal 10 m grid.

The five Sentinel-1A products link to all 47 tiles. The pre-event acquisition used ascending track 117 on 8 September 2023. The event acquisition used descending track 66 on 3 January 2024. The 117-day gap, season and viewing geometry complicate change attribution. Incidence angles remain unavailable.

All 51 synthetic localization controls passed. Of 752 windows screened, 748 had fully clear, valid optical coverage. No independent landmark measurements or reference uncertainty bounds were available. Physical displacement remains unknown. No images were shifted.

### Signal, terrain and reconstruction

- **Radar.** All 72,382 zero entries passed the source masks. Zero has no finite logarithm and its physical meaning remains unresolved. Two nonfinite entries share one ignored location. The event VV maximum of 15,928 remains unexplained.
- **Terrain.** All 47 surface model interiors passed diagnostic slope checks. No shared edge exceeded the screening threshold across 67 edges. Cross-tile continuity remains unverified, so the outer pixel ring stays unsupported. The distributed vertical datum and resampling kernel remain uncertain. GLO-30 resampled to a 10 m grid does not supply native 10 m terrain detail.

### Engineering validation on real tiles

The two-tile pilot and 45 remaining tiles produced 752 unique 256 × 256 windows, 16 per tile. All windows were retained. **205 windows had no eligible scoring cells** despite having supported inputs. These windows must remain distinct from observed flood-free areas.

| Check | Result |
| --- | --- |
| CPU PyTorch loaders | E1–E4 each returned 107 batches of seven windows and a final batch of three |
| Input independence | All 3,008 variant-window hashes matched with targets absent, present or permuted |
| Real reconstruction | All 47 tiles passed lossless feature, mask, label and grid readback checks |
| Overlap handling | 2,303 synthetic score windows at stride 128 reconstructed with zero maximum error |

The archived features preserve unsupported values as NaN with explicit masks. Training still requires a tested policy for handling these values, including their effect on neighboring pixels.

## Planned comparison

The proposed study uses [GEOID-Flood](https://github.com/links-ads/geoid-flood) v1.1 and a lightweight U-Net. The portfolio split is frozen. The model configuration and final evaluation rules remain provisional.

| Run | Inputs and method |
| --- | --- |
| E0 | Conventional radar baseline using both dates |
| E1 | U-Net with event-time VV and VH radar channels |
| E2 | E1 plus pre-event VV and VH |
| E3 | E2 plus surface elevation |
| E4 | E3 plus slope derived from elevation |

The primary comparison is **E4 minus E2**. Both runs will use identical radar observations, common input coverage and a matched training policy. E3 helps separate the contribution of elevation from the additional value of explicit slope.

The proposed analysis pools valid, nonduplicated pixels within each held-out activation with reference flooding. It calculates the difference in flood intersection over union (IoU) between E4 and E2, then averages those differences with equal weight per eligible activation. Report flood-free activations separately using false alarms. Report activations without eligible pixels separately from dry cases. The proposed probability assessment pairs activation-level flood Brier scores with reliability plots and bin counts.

## Reproducibility

| Resource | Verified reference |
| --- | --- |
| Dataset | [GEOID-Flood v1.1](https://huggingface.co/datasets/links-ads/geoid-flood/tree/5952ee373f64fdb2a8f45705d78e78d44a62afcd) |
| Publisher code | [GEOID-Flood repository at the reviewed revision](https://github.com/links-ads/geoid-flood/tree/577e3ff88b0115220ef9e5e1e55db51959e9a2cf) |
| Environment | [Colab CPU package inventory](01_environment/requirements/colab_cpu_inventory.md) |
| Recovery tests | [CPU verification scripts](01_environment/portability_tests/) |

Stage 00 verified checkpoint recovery after a Colab restart. Kaggle CPU reproduced all 10 synthetic diagnostics with zero measured differences. Strict portability remains partial because NumPy and PyTorch versions differed. GPU recovery and full-scale training costs remain untested.

The dataset compilation, splits and labels use CC BY 4.0. The elevation layer has separate [WorldDEM-30 terms](https://docs.sentinel-hub.com/api/latest/static/files/data/dem/resources/license/License-COPDEM-30.pdf). See the [dataset card](https://huggingface.co/datasets/links-ads/geoid-flood) for Sentinel and Copernicus Emergency Management Service attribution requirements.

## Workspace

| Directory | Purpose |
| --- | --- |
| 00_project_management | Research decisions and stage records |
| 01_environment | Dependencies and portability checks |
| 02_data | Local data, metadata and splits |
| 03_notebooks | Colab workflows |
| 04_src | Python modules |
| 05_configs | Dataset, training and experiment settings |
| 06_experiments | Append-only execution registry and experiment records |
| 07_models | Model weights and checkpoints |
| 08_results | Predictions, metrics and error analysis |
| 09_figures | Maps and plots |
| 10_reports | Research drafts and presentations |
| 11_verification | Manifests, checksums and execution records |
| 12_application | Application files |
| tests | Unit, integration, portability and scientific checks |

## Working with the repository

Run Git from the local project root. Use Colab for computation and Drive for file exchange. Avoid concurrent Git operations on synced copies. Git omits empty folders, so a fresh clone will initially contain only tracked files.

Keep paths relative to the project root. Before committing notebooks, clear outputs and check for private paths, tokens and embedded imagery. Review the staged changes with `git diff --cached`.

The default exclusions keep data, runs, weights, generated outputs and private drafts outside version control. Review data permissions before publishing any sample or split manifest. No training entry point or dependency lockfile is available yet.
