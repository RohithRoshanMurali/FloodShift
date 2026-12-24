"""Package the Stage 02 partial handoff once, preserving immutable records."""
from pathlib import Path as P
import json,sys,platform,time
sys.path.insert(0,'04_src/geospatial')
import checkpoint_v3 as cp
from checkpoint_v3 import sha,reg,read,require,out,rid
base=P('00_project_management/stage_reports')
qc=base/'FloodShift_Stage_02_QC.md'
handoff=base/'FloodShift_Stage_02_Handoff.md'
baseline=sha(reg)
runs=[x for x in map(json.loads,reg.read_text().splitlines()) if x['stage']=='02']
require(len(runs)==10 and not qc.exists() and not handoff.exists(),'snapshot changed')
files={}
index=[]
for row in runs:
    k=row['run_id']
    p=out.parent/k/'receipt.json'
    for path,h in row['artifacts'].items():
        require(sha(path)==h,'artifact drift')
        files[path]=h
    r=read(p)
    if isinstance(r.get('source'),dict):
        for path,h in r['source'].items(): require(sha(path)==h,'source drift')
    index.append(f"| {k} | {row['status']} | {sha(p)} |")
require(sha(p)=='f31d34dd523be709c69a2d38c2ae728783be3dce821a7384c6cdca80d13ac0c1','final pin')
windows=read(p.parent/'windows.json')
for key,w in windows.items():
    i,j=w['row'],w['col']
    n=sum(1 for y in range(i,i+256) for x in range(j,j+256) if y%53 and (y>=256 or x>=256) and (y,x)!=(512,512) and (x+2*y)%97 in range(1,92))
    require(w['score_count']==n,'independent area')
require(len(windows)==16 and sum(v['score_count'] for v in windows.values())==904193,'support')
for path in [base/'FloodShift_Stage_02_Alignment_114441.md',base/'FloodShift_Stage_02_Support_113910.md',P('05_configs/alignment_v1.json'),cp.cfg,P('00_project_management/scientific_gates/FloodShift_Gate_01.md')]:
    files[str(path)]=sha(path)
out.mkdir(parents=True)
cp.save('evidence.json',files)
doc="""# FloodShift Stage 02 | QC and exception register

24 December 2026 IST. Private development only. **PARTIAL. Hold real products for Master review.** All paths relative to FloodShift. Read with FloodShift_Stage_02_Support_113910.md and FloodShift_Stage_02_Alignment_114441.md for breakdowns and visual findings. Retain notices in 02_data/metadata/access_20261224T105341Z_988969f541.md. No redistribution.

## Gate 1 conditions

| Condition | Verified evidence | Remaining hold |
|---|---|---|
| 1 · D10 | Original strict failure 20261224T110419Z_556c7ab121 and diagnostic 20261224T110743Z_d70b82350c retained. Stage 02 113531Z confirms 518 payload digests, 18 controls, 517 headers, 42 DEM inequalities and maximum 1.86628e-9 m against 1e-6 m. All pass against both label and event VV/VH grids. | Physical alignment unresolved. No resampling or metadata changes. |
| 2 · D11–D13 | 113910Z live cross, GRD, anomalies, loss and terrain tables. 114221Z synthetic controls. | Unequal water losses, extreme returns, acquisition geometry, DEM provenance and real slopes remain open. No real patch release. |
| 3 · D14 and reconstruction | 114942Z synthetic GeoTIFFs verified. All EMSR712 development only. | Real round trip and real loader validation blocked. Hold EMSR215/261 and EMSR713. Resolve links, shared products and footprint CRS before splits. Publication provenance, rights and missing paper hashes remain open. |
| 4 · Stop and review | 114441Z directional evidence and class-specific losses documented. No independent pixels, training, inference or split assignments. | Master review required. Keep original rasters and flags. No blanket offset, label-driven filtering, clipping or filling. |

## Acquisition evidence

Pinned publisher README describes linear sigma0, VV then VH. Tags and catalog agree on three pre and two event S1A IW GRDH products. Raster units absent. Calibration chain and pass direction unverified. RTC excluded. Pre acquisition 8 September 2023 17:08:41–17:09:56 UTC, event acquisition 3 January 2024 05:33:41–05:34:31 UTC. Dates differ by 117 calendar days. Catalog pre delineation is 6 September at 10:15 or 10:26, event delineation 3 January 05:34. Minute-level correspondence does not establish exact simultaneity.

Across 47 tiles the source IDs in acquisitions.json give absolute orbits 50239 and 51938. Relative orbit = ((absolute − 73) mod 175) + 1 for Sentinel-1A. This yields 117 and 66 respectively. See [ESA Sentinel-1 Product Specification 3.16.3, relative orbit definition](https://sentiwiki.copernicus.eu/__attachments/1673968/S1-RS-MDA-52-7441-Sentinel-1-Product-Specification-2025-3.16.3.pdf#page=69). Different tracks, seasonal change and flooding confound temporal comparisons. The 1,128 window comparisons cannot distinguish those effects or establish ground registration. Most area 3 tiles had positive median horizontal offsets in both bands considered separately. Never interpret a peak as an instruction to shift data.

## Support and terrain

28,377,652 background, 566,258 permanent water, 1,214,931 temporary flood, 19,124,231 ignored. Exclude 255 even for the 17 discordances. All 49,283,072 DSM cells supported. Raw label eligibility 30,158,841. Positive finite radar plus DSM retains 30,104,510 eligible cells before slope. Loss 0.056%, 4.750%, 0.959% respectively by eligible class. Area 10 loses 4.189% of flood versus 0.113% in area 3. Of 11,651 flood losses, 11,443 are event VH zeros. This is differential coverage, with unknown impact on any future model. Retain input-only support separately. No target or reference mask enters input processing.

113301Z footprint union 4,928.3072 projected km² from a sweep over stored tile bounds. Largest intersection 0.0000191 m². No pair overlaps by more than 1 micrometre in both dimensions. At 100 m² nominal pixel area, label support represents 3,015.8841 km² of tile pixels, not a unique-ground flood estimate. Use the union for extent.

Publisher describes GLO-30 surface heights in metres resampled to the 10 m grid. Source EGM2008 and water editing from Stage 01 access record, vertical metadata and kernel unconfirmed in sample. Buildings and vegetation affect heights. Synthetic derivative only, central differences (E−W)/20 and (N−S)/20, slope in degrees from atan of gradient magnitude. All nine neighbors supported, one-cell borders invalid. Known planes and missing-neighbor tests passed. Real seam and halo checks, real slope and final common mask remain held.

## Engineering and cost

114221Z verified synthetic E1–E4, integer targets, common masks, empty cases and inference without targets. 114942Z tested 16 row-major 256-square windows plus 49 overlapping windows at stride 128. Exact copies, mean synthetic score tolerance 1e-6 absolute and zero relative. Four GeoTIFFs reread window by window. Independent modular count matched all 16 windows and 904,193 × 100 = 90,419,300 m². Synthetic only. No model predictions.

| CPU run | Wall s | CPU s | Peak RSS MiB |
|---|---:|---:|---:|
| Integrity and grids | 119.15 | 12.99 | 363.3 |
| Pixel QC including repeat integrity | 51.28 | 41.36 | 457.5 |
| Synthetic loader | 3.05 | 2.29 | 247.5 |
| Spatial diagnostics | 128.32 | 123.02 | 522.5 |
| Synthetic export | 5.79 | 5.40 | 535.8 |

Sample 1,281,022,251 bytes. Integrity run effective 10.75 MB/s including metadata, pixel QC 0.92 tiles/s and spatial scan 0.37 tiles/s. These include overhead and cache effects. Physical network I/O unknown. Ten pre-handoff registry rows reference 17,864,188 bytes in outputs including receipts. Drive filesystem space is not verified quota.

Sensitivity only. Assuming 47 tiles per activation, one repeat of the three real CPU runs takes roughly 299 s per activation. At 0.5–2 times that elapsed time, 60 activations take 2.5–10 h and 120 take 5–20 h. Full sample-equivalent sources scale to 76.9 or 153.7 GB. Six float32 channels plus nine byte masks and one byte label cost 34 bytes/cell or 1.676 GB per activation uncompressed. With one source copy and one such cache, about 177 or 355 GB, doubling for one full backup, plus ~3 GB for a single activation staged at a time. Extra shards, duplicated patches, checkpoints and overhead unknown. These exceed the last confirmed minimum free space. No scaling authorization. Synthetic export size does not predict real compression.

Illustrative 752 windows per activation and 10–50 epochs over every window once give 451,200–2,256,000 sample presentations for 60 and 902,400–4,512,000 for 120 per model and seed. Divide by a future measured training rate in samples/s for seconds. Actual assigned training fraction, hardware rate, memory, checkpoint sizes and cost unknown. No training benchmark or cohort choice.

## Receipt index

Paths follow 11_verification/audit_reports/stage02/<run_id>/receipt.json. Full file mapping in the packaging run evidence.json. Failed attempts preserved. The mount failure was logged retrospectively without exact timing. Read-only preflight and manual connection retries have no separate measured receipt.

| Run ID | Status | Receipt SHA-256 |
|---|---|---|
"""+"\n".join(index)+"\n"
with qc.open('x') as f:f.write(doc)
require(qc.read_text()==doc,'QC readback')
evidence=out/'evidence.json'
h=cp.save('receipt.json',dict(run_id=rid,stage='02',scope='pre-handoff verification',status='PARTIAL',seed=42,split='N/A',source_sha256=sha(__file__),config_sha256=sha(cp.cfg),parents=[x['run_id'] for x in runs],artifacts={str(evidence):sha(evidence),str(qc):sha(qc)},checks=dict(synthetic_pixels=dict(expected=904193,observed=904193,status='PASS'),real_release='UNVERIFIED'),utc=cp.now().isoformat()))
report=f"""# FLOODSHIFT STAGE COMPLETION REPORT

Stage 02 | Geospatial processing and data quality control

**PARTIAL · HOLD FOR MASTER REVIEW** · 24 December 2026 IST. Confirmed synced FloodShift root and /content/drive/MyDrive/My_Projects/Repositories/FloodShift on Colab CPU. Packaging run {rid}. Receipt {out}/receipt.json  
SHA-256 {h}

All ten preceding IDs and receipt hashes are indexed in FloodShift_Stage_02_QC.md. The registry covers this handoff separately.

1. **Original objectives.** Verify integrity, spatial correspondence, radar and terrain support, label accounting, preprocessing and reconstruction for the private EMSR712 sample.
2. **Completed tasks.** Live integrity, grid tests, metadata inventory, anomaly locations, support attrition, visual review, resource sensitivity, synthetic slope, loader and export checks.
3. **Verified execution results.** 518 files, 517 TIFFs, 47 tiles. D10 numerical checks passed. Of 30,158,841 eligible pixels, 54,331 lost before slope. All four synthetic exports passed. Physical alignment remains unresolved.
4. **Files and directories produced.** 04_src/geospatial, 04_src/data, 05_configs, tests, 03_notebooks/02_preprocessing, 09_figures/maps/stage02, 02_data/processed/stage02 and 11_verification/audit_reports/stage02. Read the QC report and the Support_113910 and Alignment_114441 companion notes in this directory.
5. **Dataset and software versions.** GEOID-Flood v1.1 revision {cp.rev}, upstream {cp.c['code']}. Colab Python 3.13.18, NumPy 2.4.6, Rasterio 1.5.2, GDAL 3.12.2, PyProj 3.8.0 and PyTorch 2.14.1+cpu.
6. **Scientific decisions made.** Retain D10–D14. Separate target eligibility from input coverage. Exclude 255 unconditionally. Preserve source power and extreme returns. No new filtering or correction rules.
7. **Validation checks performed.** 18 grid controls, 25 live QC checks, six offset controls, four synthetic test groups, 22 export checks and independent count of 904,193 synthetic scoring cells. No real patch validation.
8. **Computational resources used.** Free CPU only. Five Colab batches used about 308 seconds elapsed in aggregate. See QC for I/O assumptions, memory, storage and sensitivity.
9. **Errors encountered.** Initial micrometre boundary control failed due to cancellation. Drive mount failed before script execution. Original strict DEM mismatch retained.
10. **Corrective actions.** Evaluate affine coefficient differences before corner displacements, unchanged tolerance. Manual Drive authorization recovered access. No raster shifted or overwritten.
11. **Outstanding issues.** Different tracks 117 and 66, unresolved pass direction and alignment, clustered VH zeros, extreme VV return, unequal class and area losses, terrain metadata, seams, final support and real round trips.
12. **Scientific limitations.** One development activation. Neither offset peaks nor support attrition prove model bias. No independent outcome evidence.
13. **Changes from the original plan.** Real derivatives and real patches withheld under Gate 1 conditions. Synthetic fixtures only. No Stage 03 execution.
14. **Artifact verification.** Rehashed prior registered outputs and checked recorded source mappings. Packaging evidence and receipt use relative paths. Historical failed runs remain unchanged.
15. **Recommended readiness decision, Gate 2 pending.** HOLD. Master Chat owns progression. Gate 2 follows Stage 03.
16. **Recommended next stage.** Remain in Stage 02. Review independent stable landmarks and geometry within permitted data, decide whether restricted common coverage is scientifically defensible and verify terrain provenance. If unresolved, retain the hold. If cleared, finish real seam, slope, coverage, loader and reconstruction checks before returning to Master.
17. **Information the Master Chat must retain.** E4 minus E2 remains primary on matched support. Flood loss 4.189% versus 0.113% by area, permanent water loss 4.750% overall. No alignment correction justified. EMSR712 permanently development only. Keep EMSR215, EMSR261 and EMSR713 protected. No split, training, larger download, publication or push.
"""
with handoff.open('x') as f:f.write(report)
require(handoff.read_text()==report,'handoff')
end=cp.now()
row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,scope='partial handoff review',platform=platform.system(),device='cpu',runtime=dict(python=platform.python_version(),cpu_seconds=time.process_time()),start_utc=cp.start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-cp.start).total_seconds(),dataset_revision=cp.rev,source_sha256=sha(__file__),config_sha256=sha(cp.cfg),status='PARTIAL',errors=['Alignment and coverage holds'],artifacts={str(p):sha(p) for p in (qc,handoff,evidence,out/'receipt.json')})
require(sha(reg)==baseline,'registry changed')
with reg.open('a') as f:f.write(json.dumps(row)+'\n')
require(json.loads(reg.read_text().splitlines()[-1])==row,'registry')
print(row['artifacts'])
