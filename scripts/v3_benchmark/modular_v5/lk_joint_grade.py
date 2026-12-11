"""Independent string-letter LK grading on the existing partial15 facts.

Missing local facts retain the existing mask. Missing parent or insufficient
confidence gives no joint letter; it never means C. Classes absent from a
source-heldout fitted head are not invented at inference.
"""
import numpy as np
from .contracts import ModuleResult
from .lk_partial import FEATURES,partial

THRESHOLD=.65


def evaluate(observation,model):
    if model is None:return dict(status='disabled',grade=None,probabilities=None,confidence_policy=THRESHOLD)
    classes=np.asarray(model.classes_)
    if model.n_features_in_!=15 or classes.ndim!=1 or not len(classes) or classes.dtype.kind not in 'USO' or not set(classes.tolist())<=set('ABCS'):
        raise ValueError('15-column string-letter LK model required, not boolean C head')
    if observation is None:return dict(status='missing_parent_observation',grade=None,probabilities=None,classes=classes.tolist(),confidence_policy=THRESHOLD)
    if tuple(observation['facts'])!=FEATURES:raise ValueError('Named partial15 facts required')
    values=np.asarray(list(observation['facts'].values()),dtype=float)
    if not np.isfinite(values).all() or values[-1] not in (0.,1.):raise ValueError('Finite masked observations required')
    p=np.asarray(model.predict_proba([values])[0],dtype=float)
    if p.shape!=(len(classes),) or not np.isfinite(p).all() or np.any((p<0)|(p>1)) or not np.isclose(p.sum(),1.):raise ValueError('Valid letter probabilities required')
    i=int(np.argmax(p));grade=str(classes[i]) if p[i]>=THRESHOLD else None
    return dict(status='measured',grade=grade,probabilities=p.tolist(),classes=classes.tolist(),confidence_policy=THRESHOLD,scope='Independent LK proposal; low-confidence fallback belongs to the external compatibility assembly.')


def assess(context,model):
    observation=partial(context);result=evaluate(observation,model)
    return ModuleResult('lk',context.key,'LK_joint_partial15_v1',
        'graded' if result['grade'] is not None else ('missing_evidence' if observation is None else 'measured'),
        dict(observation=observation,evidence=result),dict(parent=context.parent),result['grade']).validate(context)
