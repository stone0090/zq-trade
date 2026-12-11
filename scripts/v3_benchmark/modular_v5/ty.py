"""TY grader bridge with no downstream momentum features in the classifier."""
import numpy as np

KEEP=(0,1,2,3,4,5,6,7,8,11,13)
NAMES=('length','gap','slope','body_span','body_max','close_dispersion','overlap',
       'range','edge_distance','median_body','four_candidate_strength_ratio')


class PriorOnlyTYHead:
    def __init__(self,model):self.model=model

    def predict(self,legacy_vectors):
        # Compatibility with joint.score_entry. Ignored columns never reach the head.
        X=np.asarray(legacy_vectors)
        if X.ndim!=2 or X.shape[1]!=14:raise ValueError('Expected frozen TY observation schema')
        return self.model.predict(X[:,KEEP])

    def grade_facts(self,facts):
        if set(facts)!=set(NAMES):raise ValueError('TY facts must contain only the declared fields')
        return str(self.model.predict([[facts[k] for k in NAMES]])[0])
