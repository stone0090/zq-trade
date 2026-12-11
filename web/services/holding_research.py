"""Isolated, append-only holding research ledger. No scanner/trader imports or orders."""
import hashlib
import json
import math
import sqlite3
import uuid
from decimal import Decimal, ROUND_FLOOR, ROUND_CEILING
from datetime import datetime, timezone
from pathlib import Path

class Conflict(ValueError): pass

def encode(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def stamp(x):
    try: d=datetime.fromisoformat(x.replace('Z','+00:00'))
    except (ValueError,AttributeError): raise ValueError('时间必须为带时区的 ISO 时间')
    if d.tzinfo is None: raise ValueError('时间必须包含时区')
    return d.astimezone(timezone.utc)
def number(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<=0: raise ValueError('价格、数量必须为有限正数')
    return x

def nonempty(x):
    if not isinstance(x,str) or not x.strip(): raise ValueError('来源、复核人和说明不能为空')
    return x.strip()

def holding_extrema(lot, observations):
    """Recompute a conservative projection from raw intervals, never legacy peak fields.

    Closed, explicitly labelled buckets wholly held by the lot prove extrema.
    The interval union must cover entry through cutoff to claim a complete peak.
    Missing/crossing buckets remain audit evidence; a reliable lower bound survives.
    """
    entry=stamp(lot['entry_time']);cutoff=stamp(observations[-1]['cutoff'])
    sign=1 if lot['direction']=='long' else -1
    mode=lot.get('peak_scope',{}).get('mode','all_time')
    expected=[(entry,cutoff)];scope_issues=[]
    if mode=='regular_session':
        try:
            from web.services.market_clock import calendar
            expected=[]
            for year in range(entry.year,cutoff.year+1):
                cal=calendar(lot['market'],year)
                for day,row in cal.schedule.iterrows():
                    if day.year!=year:continue
                    opening=row['open'].to_pydatetime();closing=row['close'].to_pydatetime()
                    if closing<=entry or opening>=cutoff:continue
                    import pandas as pd
                    segments=[(opening,closing)] if pd.isna(row['break_start']) else [(opening,row['break_start'].to_pydatetime()),(row['break_end'].to_pydatetime(),closing)]
                    expected.extend((max(start,entry),min(end,cutoff)) for start,end in segments if end>entry and start<cutoff)
            expected.sort()
        except (KeyError,ValueError,ImportError,OverflowError):
            expected=[(entry,cutoff)];scope_issues.append('市场日历不可核验，不能认定常规时段覆盖完整')
    intervals={};issues=list(scope_issues);excluded=[]
    for o in observations:
        for b in o['bars']:
            try:
                start=stamp(b['bar_start']);end=stamp(b['bar_end']);label=b['time_label']
                if label not in ('start','end') or start>=end or stamp(b['time'])!=(start if label=='start' else end):
                    raise ValueError('桶起止与时标不一致')
                if b.get('closed') is not True or end>stamp(o['cutoff']):raise ValueError('桶未收完或结束晚于可见截止')
            except (KeyError,ValueError,TypeError):
                excluded.append({'bar_id':b['id'],'reason':'缺少有效桶起止、start/end时标或收线证据'})
                continue
            if end<=entry:continue
            if start<entry:
                excluded.append({'bar_id':b['id'],'reason':'跨入场桶：整桶极值无法归属入场后'})
                continue
            if mode=='regular_session' and not any(lo<=start and end<=hi for lo,hi in expected):
                excluded.append({'bar_id':b['id'],'reason':'桶超出冻结常规交易时段范围'})
                continue
            key=(start,end);values=(b['high'],b['low'])
            if key in intervals and intervals[key]!=values:issues.append('同一持仓桶存在冲突极值')
            intervals[key]=values
    reliable=[lot['entry']]+[x[0 if sign==1 else 1] for x in intervals.values()]
    peak=max(reliable) if sign==1 else min(reliable)
    gaps=[]
    for lo,hi in expected:
        cursor=lo
        for start,end in sorted(intervals):
            if end<=lo or start>=hi:continue
            if start>cursor:gaps.append({'start':cursor.isoformat(),'end':min(start,hi).isoformat()})
            cursor=max(cursor,min(end,hi))
        if cursor<hi:gaps.append({'start':cursor.isoformat(),'end':hi.isoformat()})
    complete=not gaps and not issues
    r=sign*(peak-lot['entry'])/lot['R0']
    if gaps:issues.append('入场至截止的峰值覆盖不完整；不能据可靠下界认定完整峰值')
    return {'extrema_version':'holding-interval-v1','peak':peak if complete else None,
            'peak_r':r if complete else None,'reliable_peak':peak,'reliable_peak_r':r,
            'peak_scope':{'mode':mode,'source_ref':lot.get('peak_scope',{}).get('source_ref'),'source_scope_independently_verified':False,'extended_hours_included':mode=='all_time','label':'仅常规交易时段峰值；盘前盘后未纳入，全天风险未核' if mode=='regular_session' else '全天覆盖；未默认排除休市/盘前盘后缺证'},
            'peak_coverage':{'state':'complete' if complete else 'unknown','gaps':gaps,
                             'excluded_bars':excluded,'issues':issues,'qualified_bucket_count':len(intervals)},
            'ttp_reference':round(peak-sign*.36*abs(peak-lot['entry']),8) if complete else None}

class Store:
    def __init__(self,path): self.path=Path(path)
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        c=sqlite3.connect(self.path,timeout=10);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON')
        c.executescript('''CREATE TABLE IF NOT EXISTS lots(id TEXT PRIMARY KEY,data TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE NOT NULL,lot_id TEXT NOT NULL REFERENCES lots(id),kind TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS commands(key TEXT PRIMARY KEY,digest TEXT NOT NULL,response TEXT NOT NULL);
          CREATE TRIGGER IF NOT EXISTS immutable_lots_update BEFORE UPDATE ON lots BEGIN SELECT RAISE(ABORT,'immutable lot'); END;
          CREATE TRIGGER IF NOT EXISTS immutable_lots_delete BEFORE DELETE ON lots BEGIN SELECT RAISE(ABORT,'immutable lot'); END;
          CREATE TRIGGER IF NOT EXISTS immutable_events_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;
          CREATE TRIGGER IF NOT EXISTS immutable_events_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'immutable event'); END;''')
        return c
    def event(self,c,lot_id,kind,data):
        eid=str(uuid.uuid4());c.execute('INSERT INTO events(id,lot_id,kind,data,created_at) VALUES(?,?,?,?,?)',(eid,lot_id,kind,encode(data),datetime.now(timezone.utc).isoformat()));return eid
    def view(self,c,lot_id):
        row=c.execute('SELECT * FROM lots WHERE id=?',(lot_id,)).fetchone()
        if not row: raise KeyError('逐笔记录不存在')
        lot=json.loads(row['data']);events=[{**dict(r),'data':json.loads(r['data'])} for r in c.execute('SELECT * FROM events WHERE lot_id=? ORDER BY seq',(lot_id,))]
        revoked={e['data']['target_id'] for e in events if e['kind']=='correction'}
        remaining=lot['quantity']-sum(e['data']['quantity'] for e in events if e['kind']=='fill' and e['id'] not in revoked)
        # A disputed protection remains effective in the research projection; never silently relax it.
        protections=[e for e in events if e['kind']=='protection']
        protection=protections[-1]['data']['price'] if protections else lot['initial_stop']
        observations=[e for e in events if e['kind']=='observation']
        view={'id':lot_id,**lot,'events':events,'version':events[-1]['seq'] if events else 0,'remaining':remaining,'protection':protection,
                'protection_disputed':bool(protections and protections[-1]['id'] in revoked),'latest_observation':observations[-1] if observations else None}
        if observations:
            projected=holding_extrema(lot,[e['data'] for e in observations])
            view['latest_observation']={**observations[-1],'data':{**observations[-1]['data'],**projected}}
        view['management_scope']=self.management_scope(view,view['latest_observation']['data']['peak_r'] if view['latest_observation'] else None)
        view['candidate_coverage_issues']={e['id']:['当前持仓峰值覆盖缺证，旧核验不能放行'] for e in events if e['kind']=='candidate' and view['latest_observation'] and view['latest_observation']['data']['peak_r'] is None}
        view['exit_policy']=next((e for e in reversed(events) if e['kind']=='exit_policy'),None)
        view['current_ttp_assessment']=next((e for e in reversed(events) if e['kind']=='ttp_assessment'),None)
        view['ttp_candidate_issues']={e['id']:self.ttp_issues(view,e['data']) for e in events
                                     if e['kind']=='candidate' and e['data']['type']=='ttp'}
        active,state=self.active_review(view)
        view['current_active_review']={**active,'current_state':state} if active else None
        view['exit_suggestions']=[{**e,'current_issues':self.suggestion_issues(view,e),
                                  'available':not self.suggestion_issues(view,e)} for e in events if e['kind']=='exit_suggestion']
        return view

    def management_scope(self,lot,peak_r=None):
        """Read projection from frozen lot evidence; never rewrite historical observations."""
        from web.services.ttp_branches import fx_branch_matches
        if lot['style']=='trend':
            gate=5;branch='trend_5r_reference';note='趋势5R管理参考；原声与精确等号待核'
        elif fx_branch_matches(lot):
            gate=lot['ttp_branch']['management_gate'];branch='frozen_fx_3r';note='本笔已冻结匹配方向的外汇3R研究分支；原声与精确等号待核'
        else:
            gate=None;branch='unverified';note='本市场波段TTP分支未核，管理门槛尚未适用；不套用通用3R'
        state='not_applicable' if gate is None else ('unknown' if peak_r is None else
            ('unresolved_equal' if math.isclose(peak_r,gate,rel_tol=0,abs_tol=1e-10) else ('above' if peak_r>gate else 'below')))
        sign=1 if lot['direction']=='long' else -1
        return {'policy_version':'holding-management-scope-v2','branch':branch,'management_gate':gate,'gate_state':state,
                'note':note,'research_only':True,'fixed_target':lot['entry']+sign*5*lot['R0'] if lot['style']=='swing5' else None,
                'fixed_target_note':'预选波段固定5R价格参考；不代表TTP门槛或已具备出场资格'}

    def ttp_issues(self,v,candidate):
        """Recheck current manual scope evidence; never infer pivot absence from OHLC."""
        issues=[];obs=v['latest_observation'];assessment=v.get('current_ttp_assessment')
        if not obs or candidate.get('observation_id')!=obs['id']:
            issues.append('已有新观察，TTP须重新评估当前证据')
        if not assessment or candidate.get('ttp_assessment_id')!=assessment['id']:
            issues.append('TTP缺少当前具体移动获利点评估，通用启用勾选不能代替')
        else:
            a=assessment['data'];o=obs['data'] if obs else {}
            if (a.get('policy_version')!='ttp-pivot-assessment-v1' or
                a['observation_id']!=candidate.get('observation_id') or
                a['input_sha256']!=o.get('input_sha256') or a['cutoff']!=o.get('cutoff')):
                issues.append('TTP评估与当前观察、输入哈希或截止不一致')
            if a['state']!='no_suitable':issues.append('存在合适移动获利点或尚不确定，不启用TTP')
        if v['style']!='trend':
            from web.services.ttp_branches import fx_branch_matches
            if not fx_branch_matches(v):issues.append('3R TTP须逐笔冻结匹配市场、方向的FX课堂分支来源；其他市场或缺来源仍待复核')
        if obs and v['management_scope']['gate_state']!='above':issues.append('TTP门槛未超过或精确等号未裁定')
        return issues

    def active_review(self,v):
        """Latest assessment wins; a revocation never silently revives an older approval."""
        roots=[e for e in v['events'] if e['kind']=='active_exit_review' and not e['data'].get('review_id')]
        if not roots:return None,None
        latest=roots[-1]
        updates=[e for e in v['events'] if e['kind']=='active_exit_review' and e['data'].get('review_id')==latest['id']]
        return latest,updates[-1]['data']['state'] if updates else latest['data']['state']

    def suggestion_issues(self,v,s):
        d=s['data'];issues=list(d['issues']);review,state=self.active_review(v)
        if v['latest_observation'] and v['latest_observation']['data']['peak_r'] is None:issues.append('当前持仓峰值覆盖缺证，历史建议不能放行')
        if not review or review['id']!=d['review_id'] or state!='verified':issues.append('主动拐点复核已撤回、被替代或未通过')
        if not v['latest_observation'] or v['latest_observation']['id']!=d['observation_id']:issues.append('已有新观察，须重新复核')
        if not v.get('exit_policy') or v['exit_policy']['id']!=d['policy_id']:issues.append('数量政策已变更，须重新生成建议')
        corrected={e['data']['target_id'] for e in v['events'] if e['kind']=='correction'}
        fills=[e for e in v['events'] if e['kind']=='fill' and e['id'] not in corrected]
        if any(e['data'].get('suggestion_id')==s['id'] for e in fills):issues.append('该建议已记录成交')
        if not math.isclose(v['remaining'],d['remaining_at_suggestion'],rel_tol=0,abs_tol=1e-9):issues.append('本笔余量已变化，须重新生成建议')
        if d.get('action')=='half' and d.get('policy',{}).get('repeat_policy')=='once' and any(e['data'].get('exit_action')=='half' for e in fills):issues.append('本笔政策禁止重复半平')
        if any(e['data'].get('active_review_id')==d['review_id'] for e in fills):issues.append('同一次复核已记录成交，不能重复执行')
        return list(dict.fromkeys(issues))
    def get(self,lot_id=None):
        c=self.connect()
        try:return self.view(c,lot_id) if lot_id else [self.view(c,r['id']) for r in c.execute('SELECT id FROM lots ORDER BY rowid DESC')]
        finally:c.close()
    def command(self,key,kind,data):
        nonempty(key)
        if len(key)>128:raise ValueError('幂等键过长')
        digest=hashlib.sha256(encode([kind,data]).encode()).hexdigest();c=self.connect()
        try:
            c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT * FROM commands WHERE key=?',(key,)).fetchone()
            if old:
                if old['digest']!=digest:raise Conflict('幂等键已用于不同内容')
                return json.loads(old['response'])
            if kind=='lot':
                symbol=nonempty(data['symbol']);market=data['market'];direction=data['direction'];style=data['style'];currency=data['currency']
                if market not in ('cn','us','hk','fx','futures') or direction not in ('long','short') or style not in ('trend','swing5') or currency not in ('CNY','USD','HKD'):raise ValueError('市场、方向、币种或预定风格无效')
                entry=number(data['entry']);stop=number(data['initial_stop']);quantity=number(data['quantity']);entry_time=stamp(data['entry_time']);nonempty(data['source'])
                if entry_time>datetime.now(timezone.utc):raise ValueError('实际入场时间不能在未来')
                if (direction=='long' and stop>=entry) or (direction=='short' and stop<=entry):raise ValueError('原始止损必须位于入场亏损侧')
                if market=='futures' and (not data.get('contract') or data['contract'].endswith('9999')):raise ValueError('请填写实际交易合约；主连仅用于研究图')
                policy=data.get('breakeven_policy','user_1R')
                if policy not in ('user_1R','unspecified'):raise ValueError('平保机制选择无效')
                peak_scope=data.get('peak_scope',{'mode':'all_time'})
                if not isinstance(peak_scope,dict) or peak_scope.get('mode') not in ('all_time','regular_session'):raise ValueError('峰值覆盖范围无效')
                if peak_scope['mode']=='regular_session':
                    if market not in ('cn','hk','us'):raise ValueError('常规时段范围只支持已配置交易所日历的股票市场')
                    nonempty(peak_scope.get('source_ref'))
                    if peak_scope.get('acknowledge_extended_excluded') is not True:raise ValueError('须明确确认常规时段范围不包含盘前盘后及全天风险')
                from web.services.ttp_branches import frozen_fx_branch
                branch=frozen_fx_branch(data.get('ttp_branch_choice'),market,direction,style)
                lid=str(uuid.uuid4());lot={**data,'symbol':symbol,'R0':abs(entry-stop),'breakeven_policy':policy,'rule_version':'research-v1.2','budget_note':'逐笔输入；未套用百分比资金规则','ttp_branch':branch,'peak_scope':peak_scope}
                c.execute('INSERT INTO lots VALUES (?,?)',(lid,encode(lot)));result={'lot_id':lid}
            else:
                lid=data['lot_id'];v=self.view(c,lid);expected=data.get('expected_version')
                if isinstance(expected,bool) or not isinstance(expected,int):raise ValueError('需要整数版本号')
                if expected!=v['version']:raise Conflict('记录已更新，请刷新后重试')
                result={'event_id':self.apply(c,v,kind,data)}
            c.execute('INSERT INTO commands VALUES(?,?,?)',(key,digest,encode(result)));c.commit();return result
        except Exception:c.rollback();raise
        finally:c.close()
    def apply(self,c,v,kind,d):
        lid=v['id'];events=v['events'];byid={e['id']:e for e in events};sign=1 if v['direction']=='long' else -1
        if kind=='observation':
            cutoff=stamp(d['cutoff']);nonempty(d['source']);bars=d['bars']
            if cutoff>datetime.now(timezone.utc):raise ValueError('观察截止不能在未来')
            if cutoff<stamp(v['entry_time']):raise ValueError('观察截止早于实际入场')
            if v['latest_observation'] and cutoff<=stamp(v['latest_observation']['data']['cutoff']):raise ValueError('观察截止必须递增，历史复演另建记录')
            if not bars or len(bars)>2000:raise ValueError('需要1至2000根按时间排序的K线')
            times=[];ids=[]
            for b in bars:
                ids.append(b['id']);times.append(stamp(b['time']))
                if isinstance(b['id'],bool) or not isinstance(b['id'],int) or b['id']<0:raise ValueError('K线编号必须为非负整数')
                for k in ('open','high','low','close'):number(b[k])
                if not b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high']:raise ValueError('OHLC范围无效')
            if ids!=sorted(set(ids)) or times!=sorted(set(times)) or times[-1]>cutoff:raise ValueError('K线乱序、重复或超出可见截止')
            if d.get('quote_time') and stamp(d['quote_time'])>cutoff:raise ValueError('报价时间超出观察截止')
            if d.get('quote_status') not in ('verified','stale','unknown'):raise ValueError('报价状态无效')
            projection=holding_extrema(v,[e['data'] for e in events if e['kind']=='observation']+[d])
            current=bars[-1]['close'];current_r=sign*(current-v['entry'])/v['R0']
            scope=self.management_scope(v,projection['peak_r'])
            observation={**d,**projection,'current_r':current_r,'breakeven_reference':v['entry']+sign*v['R0'],
                         'management_gate':scope['management_gate'],'gate_state':scope['gate_state'],'management_scope_version':scope['policy_version'],'fixed_target':v['entry']+sign*5*v['R0'] if v['style']=='swing5' else None,'automatic_action':None}
            observation['input_sha256']=hashlib.sha256(encode(observation).encode()).hexdigest()
            return self.event(c,lid,kind,observation)
        if kind in ('exit_policy','active_exit_review','exit_suggestion') or (kind=='fill' and d.get('suggestion_id')):
            return self.active_exit_command(c,v,kind,d)
        if kind=='ttp_assessment':
            obs=v['latest_observation']
            if (not obs or d.get('observation_id')!=obs['id'] or
                d.get('input_sha256')!=obs['data']['input_sha256'] or
                d.get('cutoff')!=obs['data']['cutoff']):raise Conflict('移动获利点评估须绑定当前观察、输入哈希和截止')
            for k in ('reviewer','source','note','scope_reason'):nonempty(d.get(k))
            if d.get('state') not in ('no_suitable','suitable','unknown'):raise ValueError('移动获利点评估结论无效')
            ids=[b['id'] for b in obs['data']['bars']]
            scope=d.get('scope_bar_ids')
            if (not isinstance(scope,list) or any(type(x) is not int for x in scope) or scope!=ids):
                raise ValueError('请评估本次全部可见K线范围，并按顺序填写编号')
            points=d.get('considered_points')
            if not isinstance(points,list):raise ValueError('请填写考虑的移动点列表；未发现点时显式填空并说明范围依据')
            for point in points:
                if type(point.get('bar_id')) is not int or point['bar_id'] not in ids:raise ValueError('移动点编号不在可见范围')
                if point.get('state') not in ('suitable','not_suitable','unknown'):raise ValueError('逐点判断状态无效')
                nonempty(point.get('reason'))
            if d['state']=='no_suitable' and any(p['state']!='not_suitable' for p in points):raise ValueError('仍有合适或未知点，不能声明没有合适移动点')
            if d['state']=='suitable' and not any(p['state']=='suitable' for p in points):raise ValueError('请具体指出至少一个合适移动点及理由')
            assessment={**d,'policy_version':'ttp-pivot-assessment-v1','research_only':True,
                        'teacher_audio_verified':False,'algorithm_detected_absence':False,
                        'rule_source_ref':'第19课画面445.03秒：无合适移动点与36%；门槛结合本笔冻结FX分支（若有）；原声与等号待核',
                        'frozen_ttp_branch':v.get('ttp_branch'),
                        'automatic_action':None,'external_order_sent':False}
            return self.event(c,lid,kind,assessment)
        if kind=='candidate':
            obs=byid.get(d['observation_id']);ctype=d['type']
            if not obs or obs['kind']!='observation':raise ValueError('观察记录不存在')
            if obs['id']==v['latest_observation']['id']:obs=v['latest_observation']
            else:raise Conflict('候选须绑定最新观察')
            if ctype not in ('pivot','ttp','breakeven','active_exit'):raise ValueError('候选类型无效')
            number(d['price']);nonempty(d['note']);o=obs['data'];issues=[]
            if o['peak_r'] is None:issues.append('持仓峰值覆盖缺证，保护候选不能放行')
            if o['quote_status']!='verified':issues.append('报价来源/时效未核验，保留原保护')
            if not o.get('quote_time') or stamp(o['quote_time'])!=stamp(o['cutoff']):issues.append('报价时点与观察截止不一致，需对应时点来源复核')
            if ctype=='pivot':
                ids=d.get('bar_ids',[]);bars={b['id']:b for b in o['bars']}
                if len(ids)!=5 or ids!=list(range(ids[0],ids[0]+5)) or any(i not in bars for i in ids):issues.append('五根连续确认K线尚不可见')
                else:
                    side='low' if sign==1 else 'high';mid=bars[ids[2]][side];peers=[bars[i][side] for i in ids if i!=ids[2]]
                    if not (all(mid<x for x in peers) if sign==1 else all(mid>x for x in peers)):issues.append('五根明显拐点未确认或同高低点边界待裁定')
                    if not math.isclose(d['price'],mid,abs_tol=1e-8):issues.append('候选价格与中心拐点不一致')
                    breakout=bars.get(d.get('breakout_bar'));level=d.get('breakout_level');basis=d.get('breakout_basis')
                    if not breakout or breakout['id']<=ids[-1] or not level or basis not in ('wick','close'):issues.append('破高/破低时点或口径待复核')
                    else:
                        number(level);bp=breakout['close'] if basis=='close' else breakout['high' if sign==1 else 'low']
                        if sign*(bp-level)<=0:issues.append('尚未真正破高/破低')
                if sign*(d['price']-v['entry'])<=0:issues.append('移动点不在本笔实际入场盈利侧')
            elif ctype=='ttp':
                issues.extend(self.ttp_issues(v,d))
                if o['gate_state']!='above':issues.append('TTP门槛未超过或精确等号未裁定')
                if o['ttp_reference'] is None or not math.isclose(d['price'],o['ttp_reference'],abs_tol=1e-8):issues.append('价格与36%参考线不一致')
            elif ctype=='breakeven':
                if v.get('breakeven_policy')!='user_1R':issues.append('本笔尚未冻结1R平保机制选择；参考线不自动启用机制')
                if o['peak_r'] is None or o['peak_r']<1:issues.append('尚未达到1R')
                if not math.isclose(d['price'],v['entry'],abs_tol=1e-8):issues.append('平保应参考实际入场')
            elif ctype=='active_exit':
                issues.append('主动拐点请使用专用复核及出场建议，通用候选不能放行')
            for name in ('geometry','advantages','flow','activation_context'):
                if d.get('conditions',{}).get(name) is not True:issues.append({'geometry':'夹角/形态','advantages':'优势因素','flow':'流向/环境','activation_context':'本笔风格与启用条件'}[name]+'未由人工核验')
            candidate={**d,'issues':issues,'state':'pending','confirm_cutoff':o['cutoff'],'observed_input_sha256':o['input_sha256'],'automatic_action':None}
            return self.event(c,lid,kind,candidate)
        if kind=='review':
            cand=byid.get(d['candidate_id'])
            if not cand or cand['kind']!='candidate':raise ValueError('候选不存在')
            if d['state'] not in ('pending','verified','rejected','revoked'):raise ValueError('复核状态无效')
            for k in ('reviewer','source','note'):nonempty(d[k])
            if d['state']=='verified' and v['latest_observation']['data']['peak_r'] is None:raise ValueError('持仓峰值覆盖缺证，不能核验保护候选')
            if d['state']=='verified' and cand['data']['type']=='active_exit':raise ValueError('主动拐点须使用专用复核，不能沿用历史通用批准')
            if d['state']=='verified' and cand['data']['type']=='ttp' and self.ttp_issues(v,cand['data']):
                raise ValueError('TTP当前具体评估未通过：'+'；'.join(self.ttp_issues(v,cand['data'])))
            if d['state']=='verified' and cand['data']['issues']:raise ValueError('仍有缺项，不能核验通过；请追加完整候选')
            return self.event(c,lid,kind,d)
        if kind in ('protection','fill'):
            cand=byid.get(d['candidate_id']);reviews=[e for e in events if e['kind']=='review' and e['data']['candidate_id']==d['candidate_id']]
            if not cand or cand['kind']!='candidate' or not reviews or reviews[-1]['data']['state']!='verified':raise ValueError('候选需当前有效的人工核验')
            if cand['data']['type']=='active_exit':raise ValueError('主动拐点须使用专用复核及建议；历史通用批准不能绕过')
            if cand['data']['type']=='ttp' and self.ttp_issues(v,cand['data']):
                raise ValueError('TTP当前具体评估未通过：'+'；'.join(self.ttp_issues(v,cand['data'])))
            if not v['latest_observation'] or cand['data']['observation_id']!=v['latest_observation']['id']:raise Conflict('已有新观察，请重新复核当前证据')
            if v['latest_observation']['data']['peak_r'] is None:raise ValueError('持仓峰值覆盖缺证，历史批准不能启用保护或成交')
            for k in ('reviewer','source','note'):nonempty(d[k])
            at=stamp(d['execution_time'])
            if at!=stamp(cand['data']['confirm_cutoff']):raise ValueError('原型只确认本次观察截止时点，其他成交时点请追加对应观察，不能倒填未来确认')
            if v['remaining']<=0:raise ValueError('本笔已无剩余数量')
            if kind=='protection':
                if cand['data']['type']=='active_exit':raise ValueError('主动出场候选不能作为保护线')
                price=cand['data']['price']
                if sign*(price-v['protection'])<0:raise ValueError('不能倒退既有保护；不对不同候选做全域max/min')
                d={**d,'price':price,'research_only':True}
            else:
                number(d['price']);number(d['quantity'])
                if d['quantity']>v['remaining']:raise ValueError('确认数量超过本笔剩余数量')
                if any(e['kind']=='fill' and e['data']['candidate_id']==d['candidate_id'] and e['id'] not in {x['data']['target_id'] for x in events if x['kind']=='correction'} for e in events):raise Conflict('同一候选已确认成交，不自动重复半平')
                d={**d,'research_only':True,'pnl_reference':sign*(d['price']-v['entry'])*d['quantity'],'external_order_sent':False,'pnl_units':'价差乘数量；未计合约乘数、费用、汇率，不是实际账户盈亏'}
            return self.event(c,lid,kind,d)
        if kind=='correction':
            target=byid.get(d['target_id'])
            if not target or target['kind'] not in ('fill','protection'):raise ValueError('仅能更正成交/保护确认记录')
            if any(e['kind']=='correction' and e['data']['target_id']==d['target_id'] for e in events):raise Conflict('已记录更正')
            for k in ('reviewer','source','note'):nonempty(d[k])
            return self.event(c,lid,kind,{**d,'external_order_cancelled':False,'protection_preserved':target['kind']=='protection'})
        raise ValueError('操作无效')

    def active_exit_command(self,c,v,kind,d):
        """Manual research qualification and quantity proposal, never an execution engine."""
        lid=v['id'];events=v['events'];byid={e['id']:e for e in events}
        for k in ('reviewer','source','note'):nonempty(d[k])
        metadata={'research_only':True,'rule_version':'active-exit-manual-v1','teacher_audio_verified':False,
                  'source_status':'ASR/研究索引；原音与政策边界待核','external_order_sent':False,'automatic_action':None}
        if kind=='exit_policy':
            if d.get('half_basis') not in ('original','remaining'):raise ValueError('请显式选择半平基数')
            if d.get('rounding') not in ('exact','floor','ceil'):raise ValueError('请显式选择数量取整政策')
            if d.get('repeat_policy') not in ('once','per_review'):raise ValueError('请显式选择重复半平政策')
            number(d['quantity_step'])
            if d.get('acknowledge_unresolved') is not True:raise ValueError('须确认数量政策是研究者选择，未代替老师裁定')
            return self.event(c,lid,kind,{**d,**metadata})
        if kind=='active_exit_review':
            if d.get('review_id'):
                target=byid.get(d['review_id'])
                if not target or target['kind']!=kind or target['data'].get('review_id'):raise ValueError('主动拐点原复核不存在')
                if d.get('state') not in ('pending','rejected','revoked'):raise ValueError('修改复核只能待定、否决或撤回；批准须追加完整证据')
                return self.event(c,lid,kind,{**d,**metadata})
            obs=v['latest_observation']
            if not obs or d['observation_id']!=obs['id']:raise Conflict('需复核最新观察')
            o=obs['data']
            if d.get('input_sha256')!=o['input_sha256']:raise Conflict('观察输入已不匹配')
            if d.get('state') not in ('pending','verified','rejected'):raise ValueError('主动拐点复核状态无效')
            issues=[];visible={b['id'] for b in o['bars']};conditions=d['conditions']
            required=('prior_environment','profitable','adverse_price','feedback','activation_context')
            if not isinstance(conditions,dict) or set(conditions)!=set(required):raise ValueError('需逐项填写前期环境、盈利、反向价格、反馈及风格')
            for name in required:
                item=conditions[name]
                if not isinstance(item,dict) or item.get('state') not in ('satisfied','not_satisfied','unknown'):raise ValueError('条件必须为满足、不满足或待复核')
                nonempty(item['note']);ids=item.get('bar_ids')
                if not isinstance(ids,list) or any(isinstance(i,bool) or not isinstance(i,int) or i not in visible for i in ids):raise ValueError('条件编号必须来自本次可见行情，不能使用未来K线')
                if item['state']=='satisfied' and not ids:raise ValueError('满足条件需提供可见K线依据')
                if item['state']!='satisfied':issues.append({'prior_environment':'前期趋势/积累消耗环境','profitable':'盈利条件','adverse_price':'不利价格迹象','feedback':'后续反馈与流向','activation_context':'本笔风格与分支'}[name]+'未满足或待复核')
            volume=d['volume']
            if not isinstance(volume,dict) or volume.get('state') not in ('supporting','not_required','unknown'):raise ValueError('成交量只能作为辅助或明确无须量；未核则待复核')
            nonempty(volume['note'])
            volume_ids=volume.get('bar_ids',[])
            if not isinstance(volume_ids,list) or any(isinstance(i,bool) or not isinstance(i,int) or i not in visible for i in volume_ids):raise ValueError('成交量依据含不可见编号')
            if volume['state']=='supporting' and not volume_ids:raise ValueError('辅助成交量须提供可见编号')
            if volume['state']=='unknown':issues.append('成交量辅助条件待复核')
            if o['peak_r'] is None:issues.append('持仓峰值覆盖缺证，不能裁定获利管理分支')
            if o['current_r']<=0:issues.append('当前盈利环境不足，不能套用获利出场分支')
            if o['quote_status']!='verified' or not o.get('quote_time') or stamp(o['quote_time'])!=stamp(o['cutoff']):issues.append('行情来源/时效尚未核验')
            if d['state']=='verified' and issues:raise ValueError('仍有资格缺项，不能核验通过：'+'；'.join(issues))
            evidence={'M05':'第19课704.91–864.67秒','M06':'第19课864.67–1019.47秒'}
            return self.event(c,lid,kind,{**d,**metadata,'issues':issues,'cutoff':o['cutoff'],'peak_r':o['peak_r'],'current_r':o['current_r'],'style':v['style'],'source_refs':evidence})
        if kind=='exit_suggestion':
            review,state=self.active_review(v);policy=v['exit_policy'];obs=v['latest_observation']
            if not review or review['id']!=d.get('review_id') or state!='verified':raise ValueError('需当前有效的专用主动拐点复核')
            if not obs or review['data']['observation_id']!=obs['id']:raise Conflict('已有新观察，请重新复核')
            if not policy or policy['id']!=d.get('policy_id'):raise ValueError('须显式配置并引用当前数量政策')
            if v['remaining']<=0:raise ValueError('本笔已无剩余数量')
            o=obs['data'];p=policy['data'];issues=[];action=None;quantity=None
            if v['style']!='trend':issues.append('本笔为预选波段：保留3R管理/固定5R来源版本，不套用趋势全半平')
            elif o['peak_r'] is None:issues.append('持仓峰值覆盖缺证，不能生成全半平建议')
            elif math.isclose(o['peak_r'],5,rel_tol=0,abs_tol=1e-10):issues.append('峰值恰为5R，等号政策未裁定')
            else:
                action='full' if o['peak_r']>5 else 'half'
                remaining=Decimal(str(v['remaining']));step=Decimal(str(p['quantity_step']))
                raw=remaining if action=='full' else Decimal(str(v['quantity'] if p['half_basis']=='original' else v['remaining']))/2
                units=raw/step
                if action=='full':quantity=float(raw)
                elif p['rounding']=='exact':
                    if units!=units.to_integral_value():issues.append('半平数量不能整除最小单位；请明确新的取整政策')
                    else:quantity=float(raw)
                else:quantity=float(units.to_integral_value(rounding=ROUND_FLOOR if p['rounding']=='floor' else ROUND_CEILING)*step)
                if quantity is not None and (quantity<=0 or quantity>v['remaining'] or (action=='half' and quantity>=v['remaining'])):issues.append('半平取整后为零、超余量或等于全部余量，需重新复核数量')
            suggestion={**d,**metadata,'review_id':review['id'],'policy_id':policy['id'],'policy':p,'observation_id':obs['id'],
                        'input_sha256':o['input_sha256'],'confirm_cutoff':o['cutoff'],'style':v['style'],'peak_r':o['peak_r'],'current_r':o['current_r'],
                        'remaining_at_suggestion':v['remaining'],'action':action,'quantity':quantity,'issues':issues}
            # Keep unresolved suggestions in the audit, but never offer confirmation on them.
            suggestion['issues']=self.suggestion_issues(v,{'id':'new-suggestion','data':suggestion})
            return self.event(c,lid,kind,suggestion)
        if kind=='fill':
            s=byid.get(d['suggestion_id'])
            if not s or s['kind']!='exit_suggestion':raise ValueError('出场建议不存在')
            issues=self.suggestion_issues(v,s)
            if issues:raise Conflict('建议不可确认：'+'；'.join(issues))
            number(d['price']);number(d['quantity'])
            if d['quantity']>v['remaining']:raise ValueError('实际成交数量超过本笔余量')
            variance=not math.isclose(d['quantity'],s['data']['quantity'],rel_tol=0,abs_tol=1e-9)
            if variance:
                if d.get('acknowledge_variance') is not True:raise ValueError('实际成交数量偏离建议，须显式确认偏差并说明')
                nonempty(d['variance_note'])
            if stamp(d['execution_time'])!=stamp(s['data']['confirm_cutoff']):raise ValueError('请追加成交时点对应观察，不能倒填未来确认')
            sign=1 if v['direction']=='long' else -1
            return self.event(c,lid,kind,{**d,**metadata,'suggested_quantity':s['data']['quantity'],'execution_variance':variance,'active_review_id':s['data']['review_id'],'exit_action':s['data']['action'],
                            'pnl_reference':sign*(d['price']-v['entry'])*d['quantity'],'pnl_units':'价差乘数量；未计合约乘数、费用、汇率，不是实际账户盈亏'})
        raise ValueError('主动拐点操作无效')
    def export(self):
        c=self.connect()
        try:
            c.execute('BEGIN');data={t:[dict(r) for r in c.execute('SELECT * FROM '+t)] for t in ('lots','events','commands')};c.commit()
            return {'format':'holding-research-v1','data':data,'sha256':hashlib.sha256(encode(data).encode()).hexdigest()}
        finally:c.close()
    def restore(self,snapshot):
        if snapshot.get('format')!='holding-research-v1' or hashlib.sha256(encode(snapshot['data']).encode()).hexdigest()!=snapshot['sha256']:raise ValueError('备份格式或校验值不符')
        c=self.connect()
        try:
            c.execute('BEGIN IMMEDIATE')
            if any(c.execute('SELECT 1 FROM '+t+' LIMIT 1').fetchone() for t in ('lots','events','commands')):raise Conflict('只可恢复到全新的研究库')
            columns={'lots':{'id','data'},'events':{'seq','id','lot_id','kind','data','created_at'},'commands':{'key','digest','response'}}
            if set(snapshot['data'])!=set(columns):raise ValueError('备份数据表异常')
            for t in ('lots','events','commands'):
                for row in snapshot['data'][t]:
                    if set(row)!=columns[t]:raise ValueError('备份列异常')
                    keys=list(row);c.execute('INSERT INTO '+t+'('+','.join(keys)+') VALUES('+','.join('?' for k in keys)+')',[row[k] for k in keys])
            for row in c.execute('SELECT id FROM lots'):
                v=self.view(c,row['id'])
                if v['remaining']<0:raise ValueError('备份数量异常')
            c.commit()
        except Exception:c.rollback();raise
        finally:c.close()
