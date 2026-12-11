"""Training-only case balance; market parent inference is unchanged."""
from collections import Counter
import numpy as np


def weights(case_order):
    if not case_order:raise ValueError('Nonempty original training case order required')
    counts=Counter(case_order)
    average=len(case_order)/len(counts)
    return np.asarray([average/counts[n] for n in case_order],dtype=float)
