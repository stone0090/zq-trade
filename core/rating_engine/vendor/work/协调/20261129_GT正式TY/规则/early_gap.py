from math import isclose
from statistics import median

def find(m,primary,o):
    g=primary['grades']
    if (o['ty']!='A' or o['bar']!=primary['bar'] or o['entry_sha']!=primary['entry_sha']
            or g['dl']!='S' or g['sf']!='2nd'
            or any(g[k] not in ('S','A','B') for k in ('pt','lk'))
            or not o['span'] or o['span'][1]-o['span'][0]+1!=3):
        return None
    start,end=o['span']; launch=o['launch']
    if start<40 or end+1!=launch or launch!=o['bar']:
        return None
    sign=1 if o['direction']=='long' else -1
    price=m['bars']
    prev=[sign*q[k] for q in price[start-4:start] for k in ('Open','Close')]
    edge=max(prev)
    event=price[start]
    appear=sign*event['Open']
    conclude=sign*event['Close']
    if not edge<appear<conclude:
        return None
    adverse=min(sign*q[k] for q in price[start:launch+1] for k in ('Open','Close'))
    if adverse<=edge:
        return None
    return dict(initial=start,old_edge=edge,open=appear,close=conclude,farthest_return=adverse)
