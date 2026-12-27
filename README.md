# FloodShift

How does adding surface elevation and slope to Sentinel-1 radar imagery change temporary floodwater maps for unseen floods? FloodShift also asks whether predicted flood probabilities become more reliable.

**27 December 2026 · Stage 02 conditionally complete · Stage 03A authorized**

The CPU pipeline passed real-data engineering checks on one development flood, EMSR712. The checks establish that the pipeline preserves observations on the supplied grids. Independent physical alignment remains unverified. Gate 1 remains conditional and Gate 2 is pending. No flood model has been trained or evaluated.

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

## Next checkpoint

Stage 03A covers metadata-based disaster grouping, leakage checks, descriptive analysis of EMSR712 and a draft evaluation plan. EMSR215, EMSR261 and EMSR713 remain on hold. No additional imagery, binding splits, model fitting or independent evaluation is authorized. The plan must address acquisition geometry and unequal coverage before Gate 2.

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
