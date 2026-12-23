# FloodShift

Does adding elevation and slope to Sentinel-1 radar imagery improve temporary floodwater maps for events the model has never seen? FloodShift also asks whether the predicted flood probabilities become more reliable.

**Stage 00 · Workspace setup**
Local and Colab file exchange has been verified through Google Drive. Dataset selection, training and evaluation are pending. No results are available.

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
