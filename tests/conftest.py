import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'04_src'/d) for d in ('geospatial','data')]
# Archived failed boundary calculation. Kept for audit, replaced by v2.
collect_ignore=['scientific/test_d10_v1.py']
