"""Market-only arbitration of two frozen locator views."""
import numpy as np
from . import research_runtime_v4
from v5_event_clock_detail import event_views


def design(coords,views,old_head,retrieval_head):
    old=old_head.predict_proba(views['old'])[:,1]
    alternative=retrieval_head.predict_proba(views['retrieval'])[:,1]
    i=int(np.argmax(old));j=int(np.argmax(alternative))
    logit=lambda p:float(np.log(np.clip(p,1e-6,1-1e-6)/np.clip(1-p,1e-6,1-1e-6)))
    x=np.r_[views['old'][j]-views['old'][i],
             [logit(old[i]),logit(old[j]),logit(alternative[i]),logit(alternative[j]),
              (coords[j][0]-coords[i][0])/100.,float(coords[j][1]==coords[i][1])]]
    return i,j,x


def choose(coords,views,old_head,retrieval_head,gate,threshold):
    if threshold not in (.5,.75):raise ValueError('Use a frozen arbitration policy')
    i,j,x=design(coords,views,old_head,retrieval_head)
    p=0. if gate is None or i==j else float(gate.predict_proba([x])[0,list(gate.classes_).index(True)])
    return (j if p>=threshold else i),dict(old=i,retrieval=j,p_retrieval=p)


class ArbitratedClock:
    def __init__(self,dataset,old_head,retrieval_head,gate,threshold):
        self.dataset=dataset;self.old_head=old_head;self.retrieval_head=retrieval_head;self.gate=gate;self.threshold=threshold
    def predict_proba(self,X):
        coords,views=event_views(self.dataset);np.testing.assert_array_equal(X,views['old'])
        index,_=choose(coords,views,self.old_head,self.retrieval_head,self.gate,self.threshold)
        p=np.column_stack((np.ones(len(X)),np.zeros(len(X))));p[index]=[0.,1.]
        return p
