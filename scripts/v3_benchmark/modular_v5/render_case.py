"""Render unannotated evidence to the research folder at an explicit cutoff."""
import argparse
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from .audit import read


def render(source,out,n,end,span):
    ds=read(source/'读图行情.json')[str(n)];bars=ds['bars']
    assert 0<=end<len(bars) and span>0
    start=max(0,end-span+1);rows=bars[start:end+1]
    fig,(ax,vol)=plt.subplots(2,1,figsize=(14,6.4),sharex=True,height_ratios=[4,1])
    for i,b in enumerate(rows,start):
        o,h,l,c=[b[k] for k in ('Open','High','Low','Close')];color='#08785b' if c>=o else '#b3413c'
        ax.vlines(i,l,h,color=color,linewidth=.9)
        if o==c:ax.hlines(o,i-.34,i+.34,color=color)
        else:ax.add_patch(Rectangle((i-.34,min(o,c)),.68,abs(c-o),color=color,linewidth=0))
        vol.bar(i,b.get('Volume',0),color=color,width=.68)
    ax.set_title(f"{ds['symbol']} {ds['period']} {ds['timezone']} | {rows[0]['time']} to {rows[-1]['time']}")
    vol.set_xlabel('Frozen bar index (zero-based)');ax.grid(axis='y',alpha=.25)
    ax.set_xlim(start-1,end+1);fig.tight_layout();out.mkdir(parents=True,exist_ok=True)
    path=out/f'{n:03}_K{start}-K{end}.png';fig.savefig(path,dpi=110);plt.close(fig)
    return path


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('out',type=Path)
    for a in ('n','end','span'):p.add_argument(a,type=int)
    print(render(**vars(p.parse_args())))
