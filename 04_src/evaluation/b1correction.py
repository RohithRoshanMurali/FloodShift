import csv
a=out.parent/'20261228T070608Z_9640dc6a00'
g={r['event']:r for r in csv.DictReader(open(a/'components.csv'))}
s={r[k] for r in csv.DictReader(open(a/'flagged.csv')) if r['positive']=='True' for k in 'ab'}
assert len(s)==134 and sum('Europe' not in g[e]['regions'] for e in s)==23
for line in lines[35:]:
 r=json.loads(line)
 for p,h in (r['artifacts']|r['source_sha256']).items():assert digest(p)==h
p=reports/'FloodShift_Stage_03B1_Correction.md'
with p.open('x') as stream:
 stream.write("""# Stage 03B1 | Required correction for Master Chat

28 December 2026. Applies to §3 of both immutable reports in package 20261228T070923Z_b973e91fed. The prose counted 21 non-European IDs with positive ground overlap. The correct count is 23. The 118 positive pairs have 134 distinct endpoints, 111 tagged Europe and 23 without that tag, including EMSR712 in the European total. This is a ground-only screen in the sense of using positive intersections as the sole criterion, regardless of other flags. It is distinct from the 69 quarantined IDs whose only flag type is ground. The saved representation table was correct. No change to holds, decisions or results.

Readback verified prior receipts and artifact hashes. The earlier technical PASS for 20261228T070507Z_3201b2ebd7 is scientifically superseded, use 20261228T070608Z_9640dc6a00. Gate 2 pending. No release.
""")
extra.append(p)
