"""Install only the frozen current-or-prior distance17 clock readout/head."""
import numpy as np
from .audit import read
from .parent_count_fit import sha
from .reaction_history_source import ARMS
from .reaction_history_runtime import SourceClockFacts, install
from .research_runtime_v14 import predict as original_predict
from .valid_prior_price_preflight import DEST


class PriorClockFacts(SourceClockFacts):
    @classmethod
    def from_files(cls, out, arm):
        if arm not in ARMS:
            raise ValueError('Explicit frozen source arm required')
        source = SourceClockFacts.from_files(out, arm)
        sealed = read(out/DEST/'market_readouts_sealed.json')
        assert sealed['current_observed_values_all_exact']
        seen = set()
        for path in sorted((out/DEST/'market_readouts').glob('*.json')):
            if sha(path) != sealed['readouts_sha256'][str(path)]:
                raise ValueError('Readout receipt changed after market seal')
            record = read(path)
            row = source.rows[record['market_sha']]
            if record['coords'] != row['coords']:
                raise ValueError('Frozen coordinate order mismatch')
            current = np.asarray([np.nan if p['readouts'][arm]['current_only'] is None
                                  else p['readouts'][arm]['current_only']
                                  for p in record['records']])
            extra = np.asarray([np.nan if p['readouts'][arm]['current_or_valid_prior'] is None
                                else p['readouts'][arm]['current_or_valid_prior']
                                for p in record['records']])
            # Multiple identical market snapshots must produce identical readouts.
            if record['market_sha'] in seen:
                np.testing.assert_array_equal(row['extra'], extra)
                np.testing.assert_array_equal(row['current_only_extra'], current)
                continue
            np.testing.assert_array_equal(row['extra'], current)
            observed = ~np.isnan(current)
            np.testing.assert_array_equal(extra[observed], current[observed])
            if np.isinf(extra).any():
                raise ValueError('Finite measured values or native missing required')
            row['current_only_extra'] = current
            row['extra'] = extra
            seen.add(record['market_sha'])
        if seen != set(source.rows):
            raise ValueError('Complete frozen market coverage required')
        return cls(source.rows)


def predict(snapshot, bundle, head, arm):
    if arm not in ARMS:
        raise ValueError('Explicit frozen source arm required')
    result = original_predict(snapshot, install(bundle, head))
    return {**result, 'source_research_variant': result.get('research_variant'),
            'research_variant': 'modular-valid-prior-price-'+arm,
            'valid_prior_clock_scope': 'Distance17 only. Current observed values exact; '
            'only missing values can inherit a still-valid prior bound object. '
            'No age feature, source replay, grade or parent policy changes.'}
