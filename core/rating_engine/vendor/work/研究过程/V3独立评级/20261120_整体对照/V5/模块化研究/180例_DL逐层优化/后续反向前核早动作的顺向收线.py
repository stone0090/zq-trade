from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save
import sys
REV=ROOT/'公共入口_反向候选能否收复前一次启动'
sys.path.insert(0,str(REV))
from 启动逆侧的逐根核对 import measure_entry


def confirm(bars,early,late,start):
    at,s=early;u,v=late;sign=1 if s=='long' else -1
    if start is None or s==v or at+1>=start or not (at<start<=u):return dict(close=False,range=False)
    a,b=bars[at:at+2];outer='High' if sign==1 else 'Low';inner='Low' if sign==1 else 'High'
    active=sign*(a['Close']-a['Open'])>0
    return dict(close=active and sign*(b['Close']-a[outer])>=0,range=active and sign*(b[inner]-a[outer])>=0,
                first=at+1,extreme=a[outer],next_range=[b['Low'],b['High']])


def main():
    meta=read(HERE/'正式180例清单.json');base=read(HERE/'同次突破重复起算去重的完整180例.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    active=read(REV/'反向动作行情选择.json');pairs=read(REV/'前六名的市场反向组合.json')
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    given=read(HERE/'早试价另一端是否守住的冻结市场输出.json')['given']
    out={}
    for m in meta:
        k=str(m['n']);ds=src[k];p=base[k];old=[p['bar'],p['direction'],p['entry_sha']];bars=ds['bars']
        assert digest(ds)==pairs[k]['sha']==m['sha'] and digest(Context.freeze(ds,*old[:2]).dataset)==old[2]
        picks={a:old for a in ('close','range')};z=active.get(k);audit=[]
        if z and z['prior']!=z['choices']['body'] and z['choices']['body']==old[:2]:
            a=z['prior'];b=z['choices']['body'];e=z['evidence']
            assert z['source_sha']==m['sha'] and e['body']
            result=confirm(bars,a,b,e['later_first'])
            for arm in picks:
                if result[arm]:picks[arm]=[*a,digest(Context.freeze(ds,*a).dataset)]
        for pair in pairs[k]['pairs']:
            a=pair['early'];b=pair['late']
            audit.append(dict(early=a,late=b,body=pair['body']))
        out[k]=dict(old=old,picks=picks,comparisons=audit)
    # Compute machine launch start at the late prefix exactly as in the original reversal module.
    for k,z in out.items():
        bars=src[k]['bars']
        for row in z['comparisons']:
            at,side=row['late'];length=int(measure_entry(bars[:at+1],side)['proposal_bars'])
            start=at+1-length
            facts=confirm(bars,row['early'],row['late'],start)
            row['facts']=facts
    save('反向前早动作确认的全部市场配对.json',out)
    stats=defaultdict(Counter);changes=defaultdict(list);role_sets=defaultdict(set)
    for m in meta:
        k=str(m['n']);r=refs[k];v=out[k];truth=r['target'];grade=given[k]['grades']['close']==r['expected'];old=v['old']==truth and grade
        for arm,pt in v['picks'].items():
            hit=pt==truth and grade
            for scope in ('all',m['split']):
                stats[arm+'/'+scope].update(n=1,prior=old,dl=hit,entry=pt==truth,changed=pt!=v['old'])
            if old!=hit:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(m['n'])
        for row in v['comparisons']:
            for arm in ('range','close'):
                if not row['facts'][arm]:continue
                role='early' if row['early']==truth[:2] else 'late' if row['late']==truth[:2] else 'neither'
                for scope in ('all',*(['outside'] if m['n'] not in (17,47) else [])):
                    for requirement in ('any',*(['body'] if row['body'] else [])):
                        role_sets['/'.join((arm,scope,requirement,m['split'],role))].add(m['n'])
    roles={tag:sorted(ids) for tag,ids in role_sets.items()}
    save('早动作确认的严格DL与范围外证据.json',dict(counts=stats,changes=changes,roles=roles))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print(dict(changes));print({k:v for k,v in roles.items() if k.startswith('range/outside/body')})
if __name__=='__main__':main()
