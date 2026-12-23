# FloodShift

Does adding elevation and slope to Sentinel-1 radar imagery improve temporary floodwater maps for events the model has never seen? FloodShift also asks whether the predicted flood probabilities become more reliable.

**23 December 2026 · Stage 00 review pending**

The infrastructure checks support continued development on Colab CPU. Kaggle reproduced the synthetic training step with different library versions. Stage 01 awaits approval. No satellite data has been downloaded and no flood mapping results are available.

## Stage 00 verification

We saved a small convolutional model after step 2, then compared two ways of running step 3. One run continued uninterrupted. The other restored the model, AdamW optimizer, learning rate scheduler and random number states from the checkpoint. Both used the same synthetic six-channel, 16 × 16 inputs and three output classes.

| Registered check | Status | Evidence |
| --- | --- | --- |
| Google Drive storage | Pass | The saved test file matched its original byte count and SHA-256 digest. |
| Fresh Python process | Pass | The resumed step matched the uninterrupted reference. |
| Colab runtime reset | Pass | After reconnection, the comparison report matched the fresh-process report byte for byte. |
| Colab to Kaggle CPU | Partial | All 10 numerical checks matched. The software versions differed. |

The maximum absolute difference was **0.0** for predictions, loss and updated weights. Random draws, optimizer counters and learning rates matched exactly. Both the best and latest checkpoints came from step 2, so recovery from an older best checkpoint remains untested.

| Runtime | Python | NumPy | PyTorch |
| --- | --- | --- | --- |
| Colab CPU | 3.13.18 | 2.4.6 | 2.14.1+cpu |
| Kaggle CPU | 3.13.18 | 2.1.3 | 2.11.0+cpu |

Separate Colab checks verified two-way file exchange through Drive, in-memory GeoTIFF readback and coordinate transformation using GDAL 3.12.2 and PROJ 9.8.1. GPU recovery and satellite-scale memory and transfer requirements remain untested.

The local workspace stores the run registry in `06_experiments/experiment_registry.jsonl` and verification evidence under `11_verification/`. Git excludes both. The full handoff is in `00_project_management/stage_reports/FloodShift_Stage_00_Handoff.md`.

## Planned comparison

The proposed study uses [GEOID-Flood](https://github.com/links-ads/geoid-flood) v1.1 and a lightweight U-Net. Both choices remain provisional.

| Run | Inputs and method |
| --- | --- |
| E0 | Conventional radar baseline using both dates |
| E1 | U-Net with event-time VV and VH radar channels |
| E2 | E1 plus pre-event VV and VH |
| E3 | E2 plus surface elevation |
| E4 | E3 plus slope derived from elevation |

The primary comparison is **E4 minus E2**. Both runs use the same radar observations and training policy. E3 helps separate the contribution of elevation from the additional value of explicit slope.

For each held-out event with reference flooding, pool valid, nonduplicated pixels to compute flood intersection over union (IoU). Subtract the E2 score from the E4 score within each event, then average the differences with equal weight per event. This prevents large events from dominating the comparison. Probability calibration will be assessed separately.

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
