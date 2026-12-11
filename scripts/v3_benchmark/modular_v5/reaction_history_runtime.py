"""Replace only the numerical current-price clock fact and its17 head."""
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
import numpy as np
from .audit import read
from .contracts import digest,MARKET_KEYS
from .parent_count_fit import sha
from .reaction_history_benchmark import DEST
from .reaction_history_source import ARMS
from .clock_cohort_coverage import install_clocks
from .research_runtime_v14 import predict as original_predict
from . import clock_measured_gate


class SourceClockFacts:
    def __init__(self,rows):self.rows=rows

    @classmethod
    def from_files(cls,out,arm):
        if arm not in ARMS:raise ValueError('Explicit frozen source factor required')
        rows={}
        for path in sorted((out/DEST/'source_facts').glob('*.json')):
            r=read(path);rawpath=out/'入口启动前原父窗长度/market_facts'/path.name
            if sha(rawpath)!=r['raw_cache_sha']:raise ValueError('Original16 source SHA mismatch')
            raw=read(rawpath)
            if raw['market_sha']!=r['market_sha'] or raw['coords']!=r['coords']:raise ValueError('Frozen source coordinates mismatch')
            values=[p['source']['arms'][arm]['observation']['facts']['value'] for p in r['records']];data=dict(coords=r['coords'],original16=np.asarray(raw['original16']),extra=np.asarray([np.nan if v is None else v for v in values]))
            if r['market_sha'] in rows:
                prior=rows[r['market_sha']];assert prior['coords']==data['coords'];np.testing.assert_array_equal(prior['original16'],data['original16']);np.testing.assert_array_equal(prior['extra'],data['extra'])
            rows[r['market_sha']]=data
        return cls(rows)

    def enrich(self,dataset,coords,old):
        if set(dataset)-MARKET_KEYS:raise ValueError('Market only')
        r=self.rows.get(digest(dataset));X=np.asarray(old)
        if r is None or [list(c) for c in coords]!=r['coords'] or not np.array_equal(X,r['original16']):raise ValueError('Exact market/ordered pool/original16 required')
        return np.column_stack((X,r['extra']))

    @contextmanager
    def scope(self):
        # Only the clock's lookup changes. Grading PT and other source scopes
        # retain their original code, objects, parents and policy.
        with patch.object(clock_measured_gate,'enrich',self.enrich):yield


def install(bundle,head):
    if head is None:return bundle
    if head.n_features_in_!=17 or not np.array_equal(head.classes_,[False,True]):raise ValueError('Original17 Boolean clock schema required')
    b13=bundle.previous;b12=install_clocks(b13.previous,head17=head)
    return replace(bundle,previous=replace(b13,previous=b12))


def predict(snapshot,bundle,head,arm):
    if arm not in ARMS:raise ValueError('Explicit source factor required')
    r=original_predict(snapshot,install(bundle,head))
    return {**r,'source_research_variant':r.get('research_variant'),'research_variant':'modular-reaction-history-'+arm,'reaction_history_clock_scope':'Same current signed price distance; no carry/episodeage feature. Source hypotheses ungraded. Original16 fallback, observed-value gate and all other grading models/parents fixed.'}
