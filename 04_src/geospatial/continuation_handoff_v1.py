"""Package read-only continuation evidence once. No real image access."""
import csv,hashlib,json,platform,resource,sys,time
from collections import Counter
from pathlib import Path as P
sys.path.insert(0,'04_src/geospatial')
import terrain_v1 as terrain
from checkpoint_v3 import sha,read,save,require,check,reg,out,rid,now,start,checks,rev
from geometry_v1 import protocol
base=P('00_project_management/stage_reports')
qc=base/'FloodShift_Stage_02_Continuation_QC.md'
handoff=base/'FloodShift_Stage_02_Continuation_Handoff.md'
prior='20261224T115200Z_07b6847983'
a,b,f,t,c,d=ids=['20261226T133227Z_f8f37c7d49','20261226T133626Z_e09565f2c0','20261226T133924Z_2b191993d5','20261226T133925Z_4a1f35b74e','20261226T134211Z_7b7b476922','20261226T134914Z_4a8c668dee']
last='38b37950702d787cd74cb93710b40862253250c2b2bc962dc61e85de660a567a'
baseline=sha(reg)
require(not qc.exists() and not handoff.exists(),'existing report')
rows={x['run_id']:x for x in map(json.loads,reg.read_text().splitlines())}
require(list(rows)[-6:]==ids,'registry order')
sources=terrain.guard()
sources['04_src/geospatial/continuation_handoff_v1.py']=sha(__file__)
evidence={}
index=[]
def path(k,name):return out.parent/k/name
def table(k,name):
    with path(k,name+'.csv').open() as stream:return list(csv.DictReader(stream))
for k in ids:
    row=rows[k]
    p=path(k,'receipt.json')
    doc=read(p)
    require(row['artifacts'][str(p)]==sha(p) and row['config_sha256']==sha(protocol),'config or receipt')
    require(row['source_sha256']==hashlib.sha256(json.dumps(doc['source'],sort_keys=True).encode()).hexdigest(),'aggregate source')
    for file,h in (doc['source']|row['artifacts']).items():
        require(sha(file)==h,'drift '+file)
        evidence[file]=h
    index.append(f"| {k} | {row['status']} | {row['duration_seconds']:.2f} | {sha(p)} |")
check('final_colab',sha(path(d,'receipt.json')),last)
check('synthetic_controls',sum(read(path(d,'controls.json')).values()),14)
pairs=table(d,'pairs')
check('pair_counts',dict(Counter(x['kind'] for x in pairs)),{'NS':34,'EW':33,'corner':52,'gap':962})
check('unique_pairs',len({tuple(sorted([x['a'],x['b']])) for x in pairs}),1081)
seams=read(path(d,'seams.json'))
edges=seams['edges']
check('adjacency',{(x['a'],x['b']) for x in pairs if x['kind'] in ('NS','EW')}=={tuple(sorted([x['a'],x['b']])) for x in edges},True)
check('seam_flags',sum(x['absolute'][1]>x['inner_absolute'][2] for x in edges),0)
check('valid_pairs',[sum(x[k] for x in edges) for k in ('valid','interior_valid')],[68608,686080])
check('unresolved_edges',seams['unresolved'],[])
stats=table(d,'slope_stats')
check('slope',len(stats)==47 and all(int(x['excluded'])==4092 and int(x['supported'])==1022**2 and int(x['interior_invalid'])==0 and float(x['interior_error'])<=1e-6 and 0<=min(json.loads(x['degrees']))<=max(json.loads(x['degrees']))<90 for x in stats),True)
before=read(path(c,'input_hashes.json'))
after=read(path(d,'support_hashes.json'))
check('mask_lineage',len(after)==47 and set(after)==set(before) and all(v['common']==before[k]['common'] for k,v in after.items()),True)
post=table(d,'post_slope')
pre=table(c,'coverage')
check('rows',[len(pre),len(post)],[4230,705])
for data,summary in [(pre,table(c,'summary')),(post,table(d,'post_summary'))]:
    for x in data:
        require(int(x['n'])==int(x['retained'])+int(x['lost']),'denominator')
    for s in summary:
        subset=[x for x in data if x['area'] in (s['area'],) or s['area']=='all']
        subset=[x for x in subset if all(x[k]==s[k] for k in ('group','scenario'))]
        for k in ('n','lost','retained','additional_loss','recovered','components','border5'):
            require(sum(int(x[k]) for x in subset)==int(s[k]),'sum '+k)
check('totals_reaggregated',True,True)
before_counts={(x['tile'],x['group']):int(x['retained']) for x in pre if x['scenario']=='common'}
for x in post:
    if x['scenario']=='with_slope':
        require(before_counts[x['tile'],x['group']]==int(x['retained'])+int(x['additional_loss']) and int(x['recovered'])==0,'single counting')
def total(group,field,area='all'):
    return sum(int(x[field]) for x in post if x['scenario']=='with_slope' and x['group']==group and area in ('all',x['area']))
check('retained',[total(k,'retained') for k in ['input','eligible','0','1','2']],[49018846,29993531,28257670,536957,1198904])
check('incremental',[total(k,'additional_loss') for k in ['input','eligible','0','1','2']],[192033,110979,104197,2406,4376])
check('flood_loss',[total('2','lost',k) for k in ('EMSR712-10','EMSR712-3')],[11500,4527])
check('eligible_loss',total('eligible','lost'),165310)
check('overlap',47*(1024**2-1022**2)-total('input','additional_loss'),291)
check('paired',sum(int(x['paired_difference']) for x in table(c,'invariance')),0)
signals=table(c,'signals')
check('zeros',[sum(int(x[k]) for x in signals) for k in ('zeros','zero_native_invalid','nonfinite','negative')],[72382,0,2,0])
check('neighbors',sum(int(x['neighbor_n'])>0 and float(x['neighbor_median'])<float(x['positive_median']) for x in signals),113)
check('reference',read(path(b,'screen.json'))['accepted_sites'],0)
check('product_links',len(table(a,'tile_links')),47)
out.mkdir(parents=True)
save('evidence.json',evidence)
save('checks.json',checks)
header="""# FLOODSHIFT STAGE COMPLETION REPORT

Stage 02 continuation | Geospatial processing and data quality control

26 December 2026 IST · PARTIAL · HOLD for Master review under D19  
Confirmed FloodShift repository and /content/drive/MyDrive/My_Projects/Repositories/FloodShift on Colab CPU. Paths below are relative to the project root. Private EMSR712 development evidence only.
"""
text=header+f"""
## 1. Original objectives

Audit acquisition geometry, the availability of independent control, selective radar coverage and terrain seams under D15–D19. The primary question remains E4 minus E2 over identical observed support. No model scores are available.

## 2. Completed tasks

| Decision and check | Status | Evidence and consequence |
|---|---|---|
| D15 · Product identities, orbit, pass and footprint availability | PASS | Five exact metadata matches, 47 tile links, 94 tile dates and 100 source links with positive intersection. |
| D15 · Incidence, calibration history and exact mosaic seams | UNVERIFIED | No incidence fields returned. No assignment of a scene angle to pixels. |
| D17 · Synthetic controls | PASS | 49 translations across both axes and two abstentions. These test Gaussian localization, not real radar landmarks. |
| D17 · Independent physical correspondence | UNVERIFIED | Inconclusive in both areas. No accepted sites, blocks or independent reference uncertainty bounds. |
| D16 · Target-independent support bookkeeping | PASS | 18 scenarios, frozen per-tile hashes, target removal and permutation, no paired differences. |
| D16 · Meaning of zeros and extreme return | PARTIAL | Observed concentration and tail statistics. Physical mechanisms unresolved. |
| D18 · Source units, grid, seam screen and private interior slope | PASS | Metre documentation, historical D10 plus verified DSM tags, 14 controls, 67 shared edges, 47 interiors. |
| D18 · Distributed vertical datum, kernel and real halo | UNVERIFIED | No halo assumed. No derivative saved. |
| D19 · Real product readiness | PARTIAL | Hold. No real stack, patch generation, loader, training, split assignment or release. |

## 3. Verified execution results

### Acquisition and independent control

The three pre-event Sentinel-1A IW GRDH VV/VH sources on 8 September 2023 are ascending, absolute orbit 50239, relative track 117, IPF 003.61. The two event sources on 3 January 2024 are descending, absolute orbit 51938, track 66, IPF 003.71. Calendar separation is 117 days. Pre-product starts lag the 6 September delineation by 196,986–197,621 seconds assuming UTC. Event starts are 19 seconds before or 6 seconds after the recorded 05:34 time. Timestamp precision and delineation provenance limit temporal attribution. Season, pass and flooding vary together.

Three tile dates per acquisition list two sources. The minimum projected footprint-union coverage was about 99.899% of a tile. Intersection alone cannot identify the contributing scene at each pixel. The product JSONs record lookup URLs, times, response digests, revisions and attributes. Raw HTTP bodies were not archived for an independent byte replay.

The publisher describes pre-event optical mosaics. All 47 cloud and optical source sets matched and each tile listed a single acquisition timestamp. Of 752 cells, 748 were fully clear with valid RGB and four partially clear. The screen tagged 46 cells for prior visual exposure. Cloud screening alone does not establish independent ground control. No real landmarks were examined or localized. The script preassigned the hold because no independently bounded reference or second blind measurement was supplied. Radar-to-radar, radar-to-reference and terrain-to-reference remain unresolved.

Both areas have zero accepted independent sites and blocks. Neither meets the minimum of 12 sites across six nonadjacent tiles, six independent blocks, three sectors and all contributing products. Signed residuals, radial median and p90, block spread, boundary hits, method disagreement, leave-one-block-out checks and 2,000 block resamples are undefined. The ±0.5 pixel component and 1 pixel radial p90 limits were never tested on real controls. Do not report zeros for missing residuals. Earlier correlation peaks remain exploratory only.

### Coverage, counts and signal quality

Input support was fixed before crossing with targets. Label eligibility excludes 255 regardless of validity, retaining 30,158,841 of 49,283,072 tile pixels. The 17 conflicts remain ignored. Counts describe tile pixels before geographic deduplication. They are not unique ground-area estimates.

| Class | Eligible | Radar + DSM lost | Additional border loss | Retained | Total loss |
|---|---:|---:|---:|---:|---:|
| Background | 28,377,652 | 15,785 | 104,197 | 28,257,670 | 0.423% |
| Permanent water | 566,258 | 26,895 | 2,406 | 536,957 | 5.175% |
| Temporary flood | 1,214,931 | 11,651 | 4,376 | 1,198,904 | 1.319% |
| All | 30,158,841 | 54,331 | 110,979 | 29,993,531 | 0.548% |

| Area | Eligible flood | Radar + DSM lost | Increment | Total lost | Final loss |
|---|---:|---:|---:|---:|---:|
| 10 | 252,175 | 10,563 | 937 | 11,500 | 4.560% |
| 3 | 962,756 | 1,088 | 3,439 | 4,527 | 0.470% |

The 4.090 percentage point gap warrants a coverage hold. Differential coverage does not quantify model bias. The incremental loss across eligible classes is 0.368 percentage points. Pre-only and event-only lose 36,867 and 17,617 eligible pixels. Four positive channels retain 30,104,510 with or without DSM. Omitting pre VV, pre VH, event VV or event VH would leave 53,967, 18,012, 54,331 or 36,867 eligible losses. These are descriptive scenarios only. Event VH accounts for 11,443 of 11,651 flood exclusions before the border rule.

All 72,382 zeros passed the native masks. Two nonfinite entries share an ignored location. The union is 72,193 tile pixels. Nonnegative accounting retains all eligible pixels before slope but zero cannot enter log-power conversion. No clipping, substitution or recoding. Of the zero entries 1,536 are within five cells of a tile edge and 2,608 are in tile-band records with multiple sources. No exact source seam attribution is possible. In all 113 tile-band cases with positive neighbors of zeros, their median was below the tile-band positive median. Positive float32 values had the low 13 fraction bits clear, consistent with the documented 10-bit mantissa. Neither observation establishes why zeros arose.

Positive maxima by pre VV, pre VH, event VV and event VH were 1,762, 253.875, 15,928 and 263.25. The event VV peak at 3-10 row 667 column 193 has a bright neighborhood. Its physical cause is unknown. See signals.csv for the 99.9th and 99.99th percentiles, contributing products and connected components. Eight-neighbor components are counted within each tile. Area totals sum tile components without merging across edges.

### Terrain

The pinned GEOID-Flood card documents metre heights from Copernicus GLO-30 resampled to a 10 m grid. [Copernicus source documentation](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM) describes an edited surface referenced to EGM2008. Buildings, vegetation and water editing affect interpretation. The distributed rasters lack explicit vertical metadata and the upstream kernel remains unknown. Do not treat these as native 10 m terrain or bare earth.

Of 1,081 tile pairs, 34 shared north–south edges, 33 east–west edges, 52 touched at corners and 962 were separated. The latter are nonadjacent pairs, not 962 missing strips. No geometric overlap exceptions. All 68,608 cross-edge pairs and 686,080 interior pairs were valid. Zero edges exceeded the frozen test of seam absolute p90 above parallel interior absolute p99. Still, 730 individual steps exceeded their interior p99. The longest run was 25 cells and the maximum absolute step was 19.80 m. This screen cannot certify source continuity.

Central differences in float64 used physical spacing and all nine neighbors. The one-cell border remained invalid. Tile median diagnostic slopes ranged from 0.817° to 6.992°, with maximum 67.037°. All 47 interiors had 1,044,484 supported cells and no interior exclusions. The reference expression agreed within 1e-6 degrees. It tests the same finite difference, not independent elevation accuracy. Real cross-tile halo comparisons were withheld. The known-plane synthetic halo comparison passed.

Across 47 tiles, 192,324 border pixels include 291 already outside radar support. The 192,033 new exclusions leave 49,018,846 input-supported pixels. Only 110,979 of the new exclusions were label eligible. E2 and E4 share this prospective scoring domain. No real inputs were assembled.

## 4. Files and directories produced

Run directories are under 11_verification/audit_reports/stage02/<run_id>/. Each has receipt.json. The index below gives its SHA-256. The first run contains products.csv, tile_links.csv and five product JSONs. The second has footprints.csv, optical.csv, sampling_frame.csv and screen.json. The fifth contains coverage.csv, summary.csv, signals.csv, combinations.csv, conflicts.csv, invariance.csv and input_hashes.json. The sixth contains pairs.csv, seams.json, tags.json, slope_stats.csv, provenance.json, support_hashes.json, post_slope.csv, post_summary.csv and controls.json. No new real imagery, derivative rasters or training fixtures were exported.

| Run | Status | Wall seconds | Receipt SHA-256 |
|---|---|---:|---|
"""+'\n'.join(index)+f"""

## 5. Dataset and software versions

GEOID-Flood v1.1 {rev}. Colab Python 3.13.18 CPU, NumPy 2.4.6, PyTorch 2.14.1+cpu, Rasterio 1.5.2, GDAL 3.12.2, PyProj 3.8.0, SciPy 1.16.3 and Shapely 2.2.0. Local source and runtime specifics are in the registry. Preserve 02_data/metadata/access_20261224T105341Z_988969f541.md and its notices.

## 6. Scientific decisions made

Apply D15–D19 without amendment. Retain the mixed-track flag, positive finite input domain only provisionally, no real halo or registration correction. No accepted loss cutoff, geometry normalization or label-based feature choice.

## 7. Validation checks performed

Rehashed source mappings, artifacts, configuration and receipts. Reaggregated 4,230 pre-slope and 705 post-slope rows, reconciled transitions and checked the 47 baseline mask digests. Cell 10 rebuilt prior support from the saved anomaly coordinates, without using label fields, and matched Cell 9 before crossing with targets. The permutation checks cover these mask functions only. Neither the paired equality check nor the synthetic loader exercise is a real model validation.

## 8. Computational resources used

Four Colab CPU runs took 338.55 seconds wall time in aggregate and approximately 142 CPU seconds. Highest recorded process peak was 707,060 KiB. No GPU, paid service or extra imagery. Existing Stage 02 capacity scenarios remain illustrative. No training rate measured.

## 9. Errors encountered

FAILED local synthetic expectation of 17 scenarios. A Shapely deprecation warning occurred during the successful footprint calculation. Historical grid failures and original exceptions remain intact.

## 10. Corrective actions

Preserved the failed run. Corrected the test count to 18 including DSM-only and passed the revised fixture without changing the support rule. Keep the historical Shapely call intact. Test a newer interface separately before any future migration.

## 11. Outstanding issues

Physical accuracy, independence, incidence, full processing lineage, zero semantics, extreme returns, selective coverage, resampling kernel, distributed vertical datum and real cross-tile source continuity remain unresolved.

## 12. Scientific limitations

One development activation, two different viewing geometries and seasons. No causal attribution, area-wide inference, independent performance or absolute alignment claim.

## 13. Changes from the original plan

Limited to the continuation brief. No real point estimates or bootstrap without admissible sites. Border-only treatment replaces any unverified halo. No change to frozen thresholds.

## 14. Artifact verification

Packaging run {rid}. See evidence.json and checks.json there. Registry controls the handoff digest. Last Colab receipt {last}.

## 15. Recommended readiness decision, Gate 2 pending

PARTIAL. Hold real product release. Gate 1 remains conditional. No Stage 03 authorization.

## 16. Recommended next stage

Master review under D19. Request a choice between separately authorized independent control and continued hold. Do not progress automatically.

## 17. Information the Master Chat must retain

Keep EMSR712 entirely developmental, protect EMSR215/261/713 and independent outcomes. For a future authorized design, report same versus mixed geometry, unknown metadata and event-level coverage sensitivity. No post hoc exclusions. Keep E4 minus E2 paired on identical support.
"""
def write_new(p,s):
    with p.open('x') as file:file.write(s)
    require(p.read_text()==s,'readback')
write_new(qc,text)
art={str(p):sha(p) for p in (qc,out/'checks.json',out/'evidence.json')}
end=now()
row=dict(schema=1,stage='02',run_id=rid,batch_id=rid,parent=d,scope='D19 continuation evidence and QC before handoff',platform=platform.system(),device='cpu',runtime=dict(python=platform.python_version(),cpu_seconds=time.process_time(),peak_rss_native=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),start_utc=start.isoformat(),end_utc=end.isoformat(),duration_seconds=(end-start).total_seconds(),dataset_revision=rev,source_sha256=hashlib.sha256(json.dumps(sources,sort_keys=True).encode()).hexdigest(),config_sha256=sha(protocol),status='PARTIAL',errors=[],artifacts=art,seed=42,split='N/A')
h=save('receipt.json',dict(row,parents=ids,source=sources,checks=checks,holds=['physical correspondence','selective coverage','terrain provenance']))
write_new(handoff,header+f"""
Packaging run {rid}  
Receipt {out}/receipt.json  
SHA-256 {h}

**Recommendation · Continue the hold.** The engineering checks support limited diagnostic conclusions. Master Chat must decide how to address the lack of independent control and selective losses before any real products.

## 1. Original objectives

Evaluate physical correspondence, coverage sensitivity and conditional DSM-only terrain diagnostics. Return to Master under D19.

## 2. Completed tasks

D15 product and pass audit, D16 input-only accounting, D17 reference screening and synthetic localization, D18 seams and private slope summaries. No real landmark picks or feature products.

## 3. Verified execution results

| Check | Status | Finding |
|---|---|---|
| Product linkage | PASS | Five Sentinel-1A sources, 47 tiles. Ascending track 117 versus descending track 66, 117 calendar days apart. |
| Viewing geometry | PARTIAL | Pass and footprint confirmed. Incidence unavailable. |
| Physical correspondence | UNVERIFIED | Inconclusive in both areas. Zero accepted controls. No absolute or relative clearance. |
| Coverage | PASS | Matched support, unchanged hashes with targets absent or permuted. |
| Signal interpretation | PARTIAL | Native masks retain all 72,382 zeros. Their meaning and the VV peak of 15,928 remain unresolved. |
| DSM diagnostics | PASS | 14 controls and 67 edges screened, no flags. No interior invalid cells. |
| Real terrain provenance | PARTIAL | Units supported. Kernel and distributed datum unverified. No real halo. |

The one-cell rule removed 110,979 additional eligible pixels. Retained 29,993,531 / 30,158,841 (99.452%). Flood loss was 11,500 / 252,175 in area 10 (4.560%) versus 4,527 / 962,756 in area 3 (0.470%). Permanent water lost 5.175% overall. No model bias estimate.

## 4. Files and directories produced

See 00_project_management/stage_reports/{qc.name} for all six run IDs, exact digests, evidence filenames and technical interpretation. Scripts are in 04_src/geospatial and tests/scientific. Frozen protocol {protocol}. Private evidence in {out}.

## 5. Dataset and software versions

GEOID-Flood v1.1 {rev}. Colab Python 3.13.18, NumPy 2.4.6, Rasterio 1.5.2, GDAL 3.12.2. Full versions in QC and receipts.

## 6. Scientific decisions made

No amendments. Retain D15–D19 and the provisional paired positive finite domain. No corrections, zero replacement, feature selection or tuning.

## 7. Validation checks performed

51 synthetic alignment cases, 752 reference eligibility cells, 18 coverage scenarios, 1,081 tile pairs and 47 slope interiors. All recorded pre-slope mask hashes matched. No synthetic test substitutes for physical correspondence.

## 8. Computational resources used

Free CPU. Four Colab batches totaled about 5 minutes 39 seconds. No imagery acquisition or model execution.

## 9. Errors encountered

FAILED fixture expected 17 scenarios. Nonfatal Shapely warning. Prior failures and partial statuses remain unchanged.

## 10. Corrective actions

Preserved {f}. Corrected the test expectation to 18 and verified {t}. No acceptance criteria changed.

## 11. Outstanding issues

No independent blinded locations or reference error bounds. Unknown incidence, upstream radar processing, zero origin, terrain kernel and real halo continuity. Selective coverage remains material.

## 12. Scientific limitations

Shared grids and seam statistics do not prove alignment. Scene, season and track effects are inseparable here. Evidence covers one development activation.

## 13. Changes from the original plan

No real multichannel stacks, patches, real loader, slope outputs or halo. No bootstrap or residual estimates without qualifying sites.

## 14. Artifact verification

Last Colab run {d}, receipt SHA-256 {last}. The packaging receipt above binds the QC report and evidence index. The appended registry entry separately binds this handoff.

## 15. Recommended readiness decision, Gate 2 pending

PARTIAL. Real product release withheld. Gate 1 conditional. No Stage 03 or Gate 2 decision.

## 16. Recommended next stage

Return to Master. Option A is to retain the hold until separately authorized independent localization, source geometry and reference uncertainty evidence are available. Option B is to narrow the scientific claim to the distributed grids and observed support under an explicit Master amendment. Option B does not establish physical accuracy or grant release. No external control acquisition has been authorized.

## 17. Information the Master Chat must retain

Preserve D01–D19, all failures, EMSR712 development-only and EMSR215/261/713 holds. Maintain E4 minus E2 on identical support. Consider event-level same/mixed geometry and coverage sensitivity under future design approval. No automatic progression.
""")
art[str(out/'receipt.json')]=h
art[str(handoff)]=sha(handoff)
require(sha(reg)==baseline,'concurrent writer')
with reg.open('a') as stream:stream.write(json.dumps(row)+'\n')
require(json.loads(reg.read_text().splitlines()[-1])==row and all(sha(k)==v for k,v in art.items()),'closure verification')
print(rid,h,len(checks),len(evidence),art)
