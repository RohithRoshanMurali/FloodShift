# FloodShift

How does adding surface elevation and slope to Sentinel-1 radar imagery change temporary floodwater maps for unseen floods? FloodShift also asks whether predicted flood probabilities become more reliable.

**24 December 2026 · Stage 02 partially complete · Diagnostics only**

The 47 development tiles passed numerical grid checks. Physical alignment remains unresolved, and radar coverage losses vary by class and area. Gate 1 remains conditionally passed. Gate 2 is pending. Stage 03, real feature stacks, patch generation from real imagery and real-data loader validation remain on hold. No models have been trained or evaluated.

## What the dataset audit revealed

**41 of 210 activations in the main catalog appear in both training and test sets.** A model evaluated on the published split could encounter a different area of a flood it saw during training. FloodShift will group related activations by disaster before assigning study splits.

The audit covered both [GEOID-Flood v1.1 catalogs](https://huggingface.co/datasets/links-ads/geoid-flood/tree/5952ee373f64fdb2a8f45705d78e78d44a62afcd) using metadata only.

| Catalog | Tiles | Activations | Countries |
| --- | ---: | ---: | ---: |
| Main | 10,935 | 210 | 64 |
| Additional held-out | 1,301 | 9 | 9 |
| Combined, counting each country once | 12,236 | 219 | 65 |

Across 964 activation–area pairs, the combination of `event_id`, `tile_id` and `bbox_id` uniquely identified every tile. Fifty activations spanned multiple official partitions. The spatial audit flagged 1,864 potential overlaps between tiles from different activations, including 266 across partitions. Repeated coverage alone does not establish whether two activations describe the same disaster.

## Development sample

Only the official **EMSR712** sample was downloaded. All 518 files (1,281,022,251 bytes) matched the publisher’s SHA-256 checksums. The sample contains 517 rasters and one CSV across 47 tiles in two areas. The entire activation is reserved for development, including the area assigned to the publisher’s test set.

## Stage 02 findings

### Coverage depends on class and location

Requiring finite, positive power in all four radar bands and valid elevation retained **30,104,510 of 30,158,841 eligible pixels** before slope processing. The overall loss of 0.18% hides larger losses over water.

| Reference class | Eligible pixels | Pixels lost | Loss rate |
| --- | ---: | ---: | ---: |
| Background | 28,377,652 | 15,785 | 0.056% |
| Permanent water | 566,258 | 26,895 | 4.750% |
| Temporary floodwater | 1,214,931 | 11,651 | 0.959% |
| **Total** | **30,158,841** | **54,331** | **0.180%** |

Temporary floodwater loss reached **4.189% in area 10 and 0.113% in area 3**. Event-time VH zeros alone accounted for 11,443 of the 11,651 lost flood pixels. This shows selective coverage. Its effect on future model scores remains unknown.

These are tile-pixel counts for one development activation before geographic deduplication. The audit excluded all 19,124,231 pixels labelled `255`, including 17 marked valid by the separate validity mask. Inputs alone determine coverage. Labels enter only when calculating eligibility and summarizing losses.

### Grid agreement and physical alignment

All 517 raster headers passed the sample-specific 1 micrometre corner-displacement check. The original exact-transform test still fails for 42 elevation rasters. Maximum displacement was 1.87 nanometres on the nominal 10 m grid.

The September 8, 2023 and January 3, 2024 Sentinel-1A acquisitions were 117 calendar days apart and used relative orbits 117 and 66, respectively. Cross-date feature matches varied by area. Viewing geometry, seasonal change and flooding complicate interpretation. No imagery was shifted. Independent stable landmarks are still needed to assess physical correspondence.

### Signal, terrain and reconstruction

- **Radar.** The audit found 72,382 zeros and two nonfinite band entries. The two nonfinite entries share one pixel. The cause of the localized event-time VV peak of 15,928 remains unresolved. Raw values are preserved.
- **Terrain.** Copernicus GLO-30 is a surface model resampled to the radar grid. The upstream resampling kernel remains unknown. Real slope diagnostics require verified units, spacing, neighborhood support and seam checks.
- **Synthetic validation.** Terrain controls, E1–E4 loaders and overlapping and nonoverlapping reconstruction passed. Four synthetic GeoTIFFs preserved their values and georeferencing on readback. Validation on real multichannel inputs remains pending.

## Next checkpoint

Resume at **Cell 7** in the private Colab CPU workflow. The [acquisition geometry script](04_src/geospatial/geometry_v1.py) is prepared and awaits Colab execution. It verifies the mounted workspace and prior evidence, then checks the five known radar products against public metadata. No new imagery is required.

Follow the [frozen diagnostic protocol](05_configs/stage02_continuation_v1.md) for independent feature checks, radar anomaly analysis, coverage sensitivity and terrain seams. Keep EMSR712 development-only and EMSR215, EMSR261 and EMSR713 on hold. Return findings for Master review before releasing real products, including any inconclusive results.

## Planned comparison

The proposed study uses [GEOID-Flood](https://github.com/links-ads/geoid-flood) v1.1 and a lightweight U-Net. The model, cohort, study splits and final evaluation rules remain provisional.

| Run | Inputs and method |
| --- | --- |
| E0 | Conventional radar baseline using both dates |
| E1 | U-Net with event-time VV and VH radar channels |
| E2 | E1 plus pre-event VV and VH |
| E3 | E2 plus surface elevation |
| E4 | E3 plus slope derived from elevation |

The primary comparison is **E4 minus E2**. Both runs will use identical radar observations, common input coverage and a matched training policy. E3 helps separate the contribution of elevation from the additional value of explicit slope.

For each held-out event with reference flooding, pool valid, nonduplicated pixels to compute flood intersection over union (IoU). Subtract the E2 score from the E4 score within each event, then average the differences with equal weight per event. This prevents large events from dominating the comparison. The proposed probability assessment pairs event-level flood Brier scores with reliability plots and bin counts.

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
| 06_experiments | Local runs grouped by experiment |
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
