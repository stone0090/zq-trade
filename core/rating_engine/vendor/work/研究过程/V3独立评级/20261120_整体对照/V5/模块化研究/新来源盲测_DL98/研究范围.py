from pathlib import Path
import sys
from scripts.v3_benchmark.gt_development_scope import select_rows
from scripts.v3_benchmark.modular_v5.contracts import Context, digest
OUT = Path(__file__).resolve().parent
H = OUT.parent/'180例_DL逐层优化'
STUDY = H.parents[2]
MARKET = STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json'
MANIFEST = H/'正式180例清单.json'
CHECKSUM = 'c49658197900e16eff46924a051bda1640ba49cbf3b6acdaa79586189cb39a33'

def scope(mode):
    rows = select_rows(MANIFEST,mode=mode,receipt_dir=OUT/'样本范围回执',expected_sha=CHECKSUM)
    if len(rows) != {'development':132,'regression':180}[mode]:
        raise ValueError('Unexpected membership')
    return rows
