"""Public bounded capture; no production writes or credentials."""
import argparse,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core.data.stock_trades import fetch_nasdaq_prefix
p=argparse.ArgumentParser();p.add_argument('--day',required=True);p.add_argument('--symbol',required=True);p.add_argument('--cutoff',required=True);p.add_argument('--output',required=True);p.add_argument('--max-bytes',type=int,default=8388608);a=p.parse_args()
r=fetch_nasdaq_prefix(a.output,a.day,a.symbol,a.cutoff,a.max_bytes)
print(json.dumps({'symbol':r['symbol'],'trades':len(r['rows']),'raw_sha256':r['raw_sha256'],'qualification':r['qualification']},ensure_ascii=False))
