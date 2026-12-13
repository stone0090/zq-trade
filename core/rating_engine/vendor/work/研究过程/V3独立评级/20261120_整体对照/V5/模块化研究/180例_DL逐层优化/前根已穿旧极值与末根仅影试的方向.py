from 末根连续影试区间外沿后仍收回 import choose as trial
from 基于固定入口的独立选点评分 import test_points


def choose(bars,t,s,coords):
    arms,ev=trial(bars,t,s,coords);other=arms['two_probes'];stay=(t,s)
    sign=1 if s=='long' else -1
    accepted=other!=stay and sign*bars[t-1]['Close']>ev['prior']
    returned=accepted and sign*bars[t]['Close']<ev['prior']
    return {'accepted':other if accepted else stay,'returned':other if returned else stay},ev
if __name__=='__main__':test_points('双次突破间回测原低点完整180例.json','已收过旧边界再影试的方向',choose)
