"""Reuse sealed market-only clock facts with exact input/matrix checks.

No locator outputs, labels, supplied clocks or grades enter this cache.
Native missing values remain NaN at the unchanged HGB model boundary.
"""
from contextlib import contextmanager
from unittest.mock import patch
from pathlib import Path
import hashlib
import numpy as np
from .audit import read
from .contracts import digest
from .clock_reaction_price_tie import FEATURE
from . import clock_measured_gate


class CachedClockFacts:
    def __init__(self,rows):
        self.rows=rows;self.calls=[]

    @classmethod
    def from_files(cls,out):
        rows={}
        for path in sorted((out/'入口几何反应价距离_单位化并列/market_facts').glob('*.json')):
            r=read(path);oldpath=out/'入口启动前原父窗长度/market_facts'/path.name;o=read(oldpath)
            assert r['feature']==FEATURE and r['market_sha']==o['market_sha'] and r['coords']==o['coords'];assert r['raw_parent_cache_sha']==hashlib.sha256(oldpath.read_bytes()).hexdigest()
            sourcepath=Path(r['original_fact_cache']);assert hashlib.sha256(sourcepath.read_bytes()).hexdigest()==r['original_fact_cache_sha']
            assert len(r['coords'])==len(r['observations'])==len(o['original16']);values=[]
            for coord,obs in zip(r['coords'],r['observations']):
                assert coord[:2]==[obs['at'],obs['side']];values.append(obs['facts']['value'])
            key=r['market_sha'];assert key not in rows;rows[key]=dict(coords=r['coords'],original16=np.asarray(o['original16'],dtype=float),extra=np.asarray([np.nan if v is None else v for v in values],dtype=float),source=str(path))
        return cls(rows)

    def enrich(self,dataset,coords,old):
        key=digest(dataset)
        if key not in self.rows:raise ValueError('Unregistered exact market cache input')
        r=self.rows[key];old=np.asarray(old,dtype=float)
        if [list(c) for c in coords]!=r['coords'] or not np.array_equal(old,r['original16']):raise ValueError('Clock candidate or original16 cache mismatch')
        result=np.column_stack((old,r['extra']))
        if result.shape!=(len(coords),17) or not np.isfinite(result[:,:16]).all() or np.isinf(result).any():raise ValueError('Invalid cached17 clock facts')
        self.calls.append(dict(market_sha=key,rows=len(coords),source=r['source']));return result

    @contextmanager
    def scope(self):
        with patch.object(clock_measured_gate,'enrich',self.enrich):yield
