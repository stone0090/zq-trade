"""Independent manual plan ledger and LOCAL reminder sink; no orders or model calls."""
import base64,hashlib,json,math,sqlite3,uuid
from datetime import datetime,timezone,timedelta
from decimal import Decimal,ROUND_FLOOR
from pathlib import Path
from zoneinfo import ZoneInfo
from web.services.holding_research import Conflict,encode,stamp,number,nonempty

RULE='plan-research-v1'
ANCHOR_POLICY='preanchor-recorded-revision-v1'
def digest(x):return hashlib.sha256(encode(x).encode()).hexdigest()
def utcnow():return datetime.now(timezone.utc)
def seal_revision(d,origin):
    body={k:v for k,v in d.items() if k!='anchor_provenance'}
    return {**body,'anchor_provenance':{'policy_version':ANCHOR_POLICY,
            'payload_sha256':digest(body),'origin_input_sha256':origin.get('input_sha256')}}

def anchor_issues(revision,cond,quote_time,origin):
    body=revision['data'];proof=body.get('anchor_provenance') or {}
    issues=[]
    if (proof.get('policy_version')!=ANCHOR_POLICY or
        not proof.get('origin_input_sha256') or proof.get('origin_input_sha256')!=origin.get('input_sha256') or
        proof.get('payload_sha256')!=digest({k:v for k,v in body.items() if k!='anchor_provenance'})):
        issues.append('当前版本缺少有效的服务器冻结锚定哈希，需保存新版本')
    if stamp(revision['created_at'])>=stamp(quote_time):
        issues.append('服务器实际版本记录晚于或等于报价，事后回填不证明提前锚定')
    if stamp(cond['anchor_time'])>=stamp(quote_time):issues.append('提前锚定声明必须早于报价时点')
    return issues

def entry_issues(d,origin):
    issues=[];checks=d.get('checks',{})
    decision=origin['decision'];grades=decision.get('grades',{})
    if d.get('mode','standard')!='standard':issues.append('意图模式尚未核验，不能标入场准备完成')
    if not decision.get('alert',{}).get('eligible') or not origin.get('current_entry_eligible',True):issues.append('冻结/最新规则资格未通过，必要条件C/释放待审不能被计划绕过')
    if d['direction']!=origin.get('analysis_direction'):issues.append('计划方向与冻结分析方向不同或来源方向缺失，需对应方向证据')
    if any(grades.get(k)=='C' for k in ('dl_grade','pt_grade','lk_grade','ty_grade','dn_grade')):issues.append('必要条件含C')
    if checks.get('fundamental')!='approved':issues.append('基本面尚未人工确认')
    if checks.get('earnings')!='reviewed':issues.append('财报时间/未知风险尚未人工复核；2R政策未裁定')
    if checks.get('rule_evidence')!='approved':issues.append('最终结构与六维证据尚未人工复核')
    if not checks.get('note'):issues.append('基本面/财报/结构人工复核依据尚未填写')
    if d.get('unresolved_items'):issues.append('仍有影响入场的待证项')
    sizing=risk_reference(d)
    if not sizing.get('quantity'):
        issues.extend(sizing.get('issues') or ['预算/原止损/数量单位/乘数/币种汇率或成本输入不足'])
    if d.get('personal_window',{}).get('state')!='configured':issues.append('个人新开仓观察窗口未明确选择')
    if any(x.get('purpose')=='entry_check' and x.get('basis')=='preanchored_exception' for x in d.get('conditions',[])):
        issues.append('提前入场所需全部优秀条件及更强动能的冻结证据契约尚未核验；通用人工勾选不能代替')
    return issues

RISK_POLICY='plan-cost-inclusive-v1'

def cost_issues(risk):
    """Manual sourced estimates, never implicit free execution or broker verification."""
    costs=risk.get('costs')
    if not isinstance(costs,dict) or costs.get('state')!='confirmed':
        return ['费用与滑点尚未显式核验；未知成本不能当作零成本']
    issues=[]
    if costs.get('scope')!='entry_and_stop_exit':issues.append('成本需覆盖入场及原始止损退出，不能仅填单边费用')
    if costs.get('currency')!=risk.get('budget_currency'):issues.append('固定及每单位费用必须明确换算为预算币种')
    try:nonempty(costs.get('source'))
    except ValueError:issues.append('费用与滑点需要具体来源')
    try:
        if stamp(costs.get('as_of'))>utcnow():raise ValueError()
    except (ValueError,TypeError):issues.append('费用依据需带时区的非未来时点')
    for key in ('fixed_amount','per_quantity_amount','slippage_price_distance'):
        value=costs.get(key)
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0:
            issues.append('成本金额及滑点必须显式填写有限非负数：'+key)
    return issues

def risk_reference(d):
    risk=d.get('risk',{});required=('entry','initial_stop','budget','quantity_step','multiplier')
    missing={'quantity':None,'policy_version':RISK_POLICY,'sizing_eligible':False,
             'actual_risk_qualified':False,'kind':'成本风险计划参考；不是实际持仓或成交许可'}
    try:
        if not isinstance(risk,dict):raise ValueError()
        for k in required:number(risk[k])
        if risk.get('price_currency') not in ('CNY','USD','HKD') or risk.get('budget_currency') not in ('CNY','USD','HKD'):raise ValueError()
        if risk.get('quantity_unit') not in ('shares','contracts'):raise ValueError()
        nonempty(risk['source']);entry=risk['entry'];stop=risk['initial_stop'];sign=1 if d['direction']=='long' else -1
        if sign*(entry-stop)<=0:raise ValueError()
        if risk['price_currency']==risk['budget_currency']:fx=1
        else:
            fx=number(risk['fx']);nonempty(risk['fx_source'])
            if stamp(risk['fx_time'])>utcnow():raise ValueError()
        issues=cost_issues(risk)
        if issues:return {**missing,'costs_status':'unknown_or_invalid','issues':issues,'state':'待复核：费用、滑点或成本来源不足'}
        costs=risk['costs'];dist=abs(Decimal(str(entry))-Decimal(str(stop)))
        multiplier=Decimal(str(risk['multiplier']));rate=Decimal(str(fx));step=Decimal(str(risk['quantity_step']));budget=Decimal(str(risk['budget']))
        fixed=Decimal(str(costs['fixed_amount']));per=Decimal(str(costs['per_quantity_amount']));slip=Decimal(str(costs['slippage_price_distance']))
        price_unit=dist*multiplier*rate;cost_unit=per+slip*multiplier*rate;unit=price_unit+cost_unit
        qty=((budget-fixed)/unit/step).to_integral_value(rounding=ROUND_FLOOR)*step
        if qty<=0:return {**missing,'costs_status':'manual_confirmed','issues':['计入成本后预算不足一个数量步长'],'state':'成本风险预算不足'}
        total=qty*unit+fixed
        values={'quantity':float(qty),'R0_price_distance':float(dist),'unit_risk_in_budget_currency':float(unit),
                'unit_price_risk_in_budget_currency':float(price_unit),'unit_cost_in_budget_currency':float(cost_unit),
                'estimated_price_risk_in_budget_currency':float(qty*price_unit),'estimated_costs_in_budget_currency':float(qty*cost_unit+fixed),
                'estimated_total_risk_in_budget_currency':float(total),'budget_remaining':float(budget-total)}
        if not all(math.isfinite(v) for v in values.values()):raise ValueError()
        return {**missing,**values,'sizing_eligible':True,'budget_currency':risk['budget_currency'],
                'quantity_unit':risk['quantity_unit'],'costs_status':'manual_confirmed','costs_source':costs['source'],
                'costs_as_of':costs['as_of'],'costs_scope':costs['scope'],'issues':[],
                'kind':'含人工核验费用/滑点估算的计划参考；不是实际持仓、实际账户风险或执行许可'}
    except (ValueError,KeyError,TypeError,OverflowError):
        return {**missing,'issues':['价位、止损、预算、数量单位、乘数或币种汇率来源不足'],
                'state':'待复核：价位、止损、预算、数量单位、乘数或汇率来源不足'}

class Store:
    def __init__(self,path,origin_lookup=None,lot_lookup=None):self.path=Path(path);self.origin_lookup=origin_lookup;self.lot_lookup=lot_lookup
    def connect(self):
        self.path.parent.mkdir(parents=True,exist_ok=True);c=sqlite3.connect(self.path,timeout=10);c.row_factory=sqlite3.Row
        c.executescript('''PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS plans(id TEXT PRIMARY KEY,data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sources(id TEXT PRIMARY KEY,data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE NOT NULL,plan_id TEXT NOT NULL REFERENCES plans(id),kind TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS commands(key TEXT PRIMARY KEY,digest TEXT NOT NULL,response TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS outbox(id TEXT PRIMARY KEY,plan_id TEXT NOT NULL REFERENCES plans(id),revision_id TEXT NOT NULL,state TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,next_attempt TEXT NOT NULL,last_error TEXT,data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS sink(id TEXT PRIMARY KEY,data TEXT NOT NULL);
        ''')
        for table in ('plans','sources','events','sink'):
            for op in ('UPDATE','DELETE'):c.execute(f"CREATE TRIGGER IF NOT EXISTS immutable_{table}_{op.lower()} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable research data'); END")
        return c
    def event(self,c,pid,kind,d):
        eid=str(uuid.uuid4());c.execute('INSERT INTO events(id,plan_id,kind,data,created_at) VALUES(?,?,?,?,?)',(eid,pid,kind,encode(d),utcnow().isoformat()));return eid
    def source(self,c,origin):
        sid=digest(origin);c.execute('INSERT OR IGNORE INTO sources VALUES(?,?)',(sid,encode(origin)));return sid
    def view(self,c,pid):
        row=c.execute('SELECT data FROM plans WHERE id=?',(pid,)).fetchone()
        if not row:raise KeyError('计划不存在')
        base=json.loads(row[0]);events=[{**dict(r),'data':json.loads(r['data'])} for r in c.execute('SELECT * FROM events WHERE plan_id=? ORDER BY seq',(pid,))]
        rev=next(e for e in reversed(events) if e['kind']=='revision');states=[e for e in events if e['kind']=='state' and e['data']['revision_id']==rev['id']]
        state=states[-1]['data']['state'] if states else 'draft'
        review=next((e for e in reversed(events) if e['kind']=='review' and e['data']['revision_id']==rev['id']),None)
        qual=review['data']['qualification'] if review else 'pending';origin=json.loads(c.execute('SELECT data FROM sources WHERE id=?',(rev['data']['source_id'],)).fetchone()[0])
        deliveries=[{**dict(r),'data':json.loads(r['data'])} for r in c.execute('SELECT * FROM outbox WHERE plan_id=?',(pid,))]
        current_issues=entry_issues(rev['data'],origin)
        if qual=='entry_ready' and (not review or review['data'].get('risk_policy_version')!=RISK_POLICY):
            current_issues.append('旧入场审核未按当前成本风险政策核验，需重新人工复核')
        for item in deliveries:
            reads=[e for e in events if e['kind']=='read' and e['data']['delivery_id']==item['id']]
            item['review_state']=reads[-1]['data']['state'] if reads else 'new'
        return {'id':pid,**base,'revision':rev,'revision_number':sum(e['kind']=='revision' for e in events),'version':events[-1]['seq'],'state':state,'qualification':qual,'review':review,'origin':origin,
                'risk_reference':risk_reference(rev['data']),'entry_issues':current_issues,'events':events,'deliveries':deliveries,
                'entry_ready_effective':qual=='entry_ready' and bool(review) and review['data'].get('risk_policy_version')==RISK_POLICY and not current_issues,
                'holding_label':'人工研究填报头寸，未连接真实账户' if rev['data'].get('lot') else None}
    def get(self,pid=None):
        c=self.connect()
        try:return self.view(c,pid) if pid else [self.view(c,r[0]) for r in c.execute("SELECT id FROM plans ORDER BY json_extract(data, '$.created_at') DESC, id")]
        finally:c.close()
    def cancel_outbox(self,c,pid):c.execute("UPDATE outbox SET state='cancelled',last_error='计划版本暂停、撤回或关闭' WHERE plan_id=? AND state IN ('pending','failed','blocked')",(pid,))
    def validate_draft(self,d,origin):
        nonempty(d['intent']);nonempty(d['reviewer']);nonempty(d['source'])
        if len(d['intent'])>4000:raise ValueError('关注意图过长')
        for price in d.get('marked_price_levels',[]):number(price)
        if d['direction'] not in ('long','short') or d['style'] not in ('trend','swing5') or d.get('mode','standard') not in ('standard','intent','unknown'):raise ValueError('方向、风格、模式无效')
        window=d.get('personal_window',{'state':'unspecified'})
        if window['state'] not in ('unspecified','configured'):raise ValueError('个人窗口状态无效')
        if window['state']=='configured':
            ZoneInfo(window['timezone'])
            for k in ('start','end'):datetime.strptime(window[k],'%H:%M')
            if window['start']==window['end']:raise ValueError('窗口起止相同，需明确范围')
        conditions=d.get('conditions',[])
        if not isinstance(conditions,list) or len(conditions)>10:raise ValueError('最多10条条件')
        if len({x['id'] for x in conditions})!=len(conditions):raise ValueError('条件编号重复')
        for cond in conditions:
            nonempty(cond['id']);nonempty(cond['note'])
            if cond['purpose'] not in ('watch','entry_check','holding_1R'):raise ValueError('条件用途无效')
            if cond['basis'] not in ('closed_bar','preanchored_exception'):raise ValueError('执行口径无效')
            if cond['rearm']!='once_per_version':raise ValueError('研究阶段仅支持显式每版本一次，不自动重置')
            if cond['clock'] not in ('live','historical_replay'):raise ValueError('研究时钟无效')
            if cond['relation'] not in ('gte','lte','gt','lt'):raise ValueError('价位关系无效')
            number(cond['level']);start=stamp(cond['valid_from']);end=stamp(cond['valid_until'])
            if start>=end:raise ValueError('条件有效期顺序错误')
            if cond['period'] not in ('1h','15m'):raise ValueError('周期需显式选择1h或15m')
            if cond['basis']=='preanchored_exception':nonempty(cond.get('anchor_source'));stamp(cond.get('anchor_time'))
            if cond['purpose']=='holding_1R' and not d.get('lot'):raise ValueError('1R提醒须先关联人工研究头寸')
        if d.get('lot'):
            lot=d['lot']
            if lot['symbol']!=origin['symbol'] or lot['market']!=origin['market'] or lot['direction']!=d['direction']:raise ValueError('关联头寸品种/市场/方向不一致')
        return d
    def command(self,key,kind,d,origin=None,lot=None,quote_evidence=None):
        nonempty(key);h=digest([kind,d]);c=self.connect()
        try:
            c.execute('BEGIN IMMEDIATE');old=c.execute('SELECT * FROM commands WHERE key=?',(key,)).fetchone()
            if old:
                if old['digest']!=h:raise Conflict('幂等键已经用于不同内容')
                return json.loads(old['response'])
            if kind=='create':
                if not origin:raise ValueError('创建计划需要可验证冻结来源')
                pid=str(uuid.uuid4());c.execute('INSERT INTO plans VALUES(?,?)',(pid,encode({'symbol':origin['symbol'],'market':origin['market'],'created_at':utcnow().isoformat(),'label':'独立研究计划；原音未核；无券商执行'})))
                revision={**d,**({'mode':origin['strategy_mode'],'direction':origin['analysis_direction']} if origin.get('kind')=='intent' or origin.get('analysis_identity_bound') else {}),'source_id':self.source(c,origin),'lot':lot,'rule_version':RULE,'teacher_audio_verified':False}
                self.validate_draft(revision,origin);revision=seal_revision(revision,origin)
                eid=self.event(c,pid,'revision',revision);result={'plan_id':pid,'event_id':eid}
            else:
                pid=d['plan_id'];v=self.view(c,pid)
                if isinstance(d.get('expected_version'),bool) or not isinstance(d.get('expected_version'),int) or d.get('expected_version')!=v['version']:raise Conflict('计划已更新，请刷新后重试')
                if v['state']=='closed' and kind!='read':raise ValueError('已关闭计划为终态，仅允许查看或更新提醒阅读记录')
                rev=v['revision'];rid=rev['id'];body=rev['data']
                if kind=='revision':
                    if v['state']=='closed':raise ValueError('已关闭计划不能编辑；请另建新计划')
                    origin=origin or v['origin']
                    if origin['symbol']!=v['symbol'] or origin['market']!=v['market']:raise ValueError('新来源品种不一致')
                    revised={**d,**({'mode':origin['strategy_mode'],'direction':origin['analysis_direction']} if origin.get('kind')=='intent' or origin.get('analysis_identity_bound') else {}),'source_id':self.source(c,origin),'lot':lot if 'lot_id' in d else body.get('lot'),'rule_version':RULE,'teacher_audio_verified':False}
                    self.validate_draft(revised,origin);revised=seal_revision(revised,origin)
                    self.event(c,pid,'state',{'revision_id':rid,'state':'paused','reason':'保存新版本暂停旧活动条件'});self.cancel_outbox(c,pid)
                    result={'event_id':self.event(c,pid,kind,revised)}
                elif kind=='review':
                    for k in ('reviewer','source','note'):nonempty(d[k])
                    qualification=d['qualification']
                    if qualification not in ('watch_only','entry_ready','pending','rejected'):raise ValueError('资格无效')
                    # A new review validates current inputs, not the obsolete review it replaces.
                    review_issues=entry_issues(body,v['origin'])
                    if qualification=='entry_ready' and review_issues:raise ValueError('入场准备仍有缺项：'+'；'.join(review_issues))
                    self.cancel_outbox(c,pid)
                    self.event(c,pid,'state',{'revision_id':rid,'state':'needs_review' if qualification in ('pending','rejected') else 'draft','reason':'新人工复核暂停旧活动条件'})
                    result={'event_id':self.event(c,pid,kind,{**d,'revision_id':rid,'teacher_audio_verified':False,'risk_policy_version':RISK_POLICY,'risk_reference_at_review':risk_reference(body)})}
                elif kind=='state':
                    for k in ('reviewer','source','note'):nonempty(d[k])
                    target=d['state']
                    if v['state']=='closed':raise ValueError('关闭为终态，历史只读')
                    if target not in ('watching','needs_review','closed'):raise ValueError('状态无效')
                    if target=='watching':
                        if v['qualification'] not in ('watch_only','entry_ready'):raise ValueError('需有效人工复核后开启关注')
                        if not body.get('conditions'):raise ValueError('需明确条件和有效期')
                        if any(x['purpose']=='entry_check' for x in body['conditions']) and not v['entry_ready_effective']:raise ValueError('入场检查提醒需当前完整入场及成本资格；提前关注请选择watch')
                    if target=='closed' and d.get('reason') not in ('cancelled','expired','replaced','completed'):raise ValueError('关闭原因无效')
                    self.cancel_outbox(c,pid);result={'event_id':self.event(c,pid,kind,{**d,'revision_id':rid})}
                elif kind=='quote':
                    number(d['price']);stamp(d['time']);nonempty(d['source'])
                    if stamp(d['time'])>utcnow():raise ValueError('报价不可在未来')
                    if d['status'] not in ('verified','stale','unknown') or not isinstance(d['bar_closed'],bool):raise ValueError('报价核验/收线标志无效')
                    if d['period'] not in ('1h','15m'):raise ValueError('报价周期无效')
                    result={'event_id':self.event(c,pid,kind,{**d,'revision_id':rid,'research_manual_quote':quote_evidence is None,'feed_evidence':quote_evidence})}
                elif kind in ('read','retry_delivery'):
                    item=c.execute('SELECT * FROM outbox WHERE id=? AND plan_id=?',(d['delivery_id'],pid)).fetchone()
                    if not item:raise ValueError('提醒不存在')
                    nonempty(d['note'])
                    if kind=='read':
                        if d['state'] not in ('new','viewed','ignored'):raise ValueError('提醒阅读状态无效')
                    else:
                        if item['state']!='failed' or v['state']!='watching' or item['revision_id']!=rid:raise ValueError('只有当前有效计划的失败投递可重试')
                        c.execute("UPDATE outbox SET state='pending',next_attempt=? WHERE id=?",(utcnow().isoformat(),item['id']))
                    result={'event_id':self.event(c,pid,kind,d)}
                else:raise ValueError('操作无效')
            c.execute('INSERT INTO commands VALUES(?,?,?)',(key,h,encode(result)));c.commit();return result
        except Exception:c.rollback();raise
        finally:c.close()
    def evaluate(self,c,v,now):
        if v['state']!='watching':return
        rid=v['revision']['id'];d=v['revision']['data'];q=next((e for e in reversed(v['events']) if e['kind']=='quote' and e['data']['revision_id']==rid),None)
        if not q:return
        qd=q['data'];source=v['origin'];source_issue=None
        conditions=d.get('conditions',[])
        if conditions and all(stamp(x['valid_until'])<(stamp(qd['time']) if x['clock']=='historical_replay' else now) for x in conditions):
            self.event(c,v['id'],'state',{'revision_id':rid,'state':'closed','reason':'expired','note':'所有条件有效期已结束；未触发持仓动作'})
            self.cancel_outbox(c,v['id']);return
        if self.origin_lookup:
            try:
                current=self.origin_lookup(source['kind'],source['source_record_id'])
                if current['symbol']!=source['symbol'] or current['market']!=source['market']:source_issue='来源品种/市场已变更，需重新冻结复核'
                elif current['input_sha256']!=source['input_sha256'] or current.get('current_input_sha256')!=source.get('current_input_sha256'):source_issue='来源分析已更新，请刷新来源并复核新版本'
                elif current.get('instrument_disabled'):source_issue='品种已暂停或归档，停止新的关注提醒'
                elif v['qualification']=='entry_ready' and not current.get('current_entry_eligible',current['decision']['alert']['eligible']):source_issue='最新入场资格不通过，等待重审'
            except (ValueError,KeyError):source_issue='当前来源不可核验，保留冻结证据并待复核'
        for cond in d.get('conditions',[]):
            issues=[];clock=stamp(qd['time']) if cond['clock']=='historical_replay' else now
            if source_issue:issues.append(source_issue)
            if cond['purpose']=='entry_check':
                if not v['entry_ready_effective']:issues.append('当前入场准备资格无效，需重新人工复核')
                issues.extend(entry_issues(d,source))
            if stamp(qd['time'])<stamp(source['data_cutoff']):issues.append('报价早于冻结发现证据，不能使用未来分析触发提醒')
            if qd['status']!='verified':issues.append('报价时效/来源未核验')
            if qd['period']!=cond['period']:issues.append('报价周期与计划不一致')
            if not stamp(cond['valid_from'])<=clock<=stamp(cond['valid_until']):issues.append('条件不在有效期内')
            if cond['basis']=='closed_bar' and not qd['bar_closed']:issues.append('基础执行需收线，未收线不触发')
            if cond['basis']=='preanchored_exception':
                issues.extend(anchor_issues(v['revision'],cond,qd['time'],source))
                if cond['purpose']=='entry_check':issues.extend(entry_issues(d,source))
            from web.services.market_clock import validate_data_time,market_open
            try:
                if not market_open(v['market'],clock):raise ValueError('市场休市，保留计划不生成价格动作提醒')
                validate_data_time(v['market'],qd['time'],clock)
            except (ValueError,KeyError) as e:issues.append(str(e))
            window=d.get('personal_window',{});level=cond['level'];relation=cond['relation'];lot_snapshot=None
            if cond['purpose']!='holding_1R' and window.get('state')=='configured':
                t=clock.astimezone(ZoneInfo(window['timezone'])).strftime('%H:%M');start=window['start'];end=window['end']
                inside=start<=t<end if start<end else t>=start or t<end
                if not inside:issues.append('个人新开仓/关注窗口外，保留已有持仓保护')
            if cond['purpose']=='holding_1R':
                frozen=d['lot']
                try:
                    current=self.lot_lookup(frozen['id']) if self.lot_lookup else None
                    if not current:raise ValueError('人工研究头寸当前不可核验')
                    if any(current[k]!=frozen[k] for k in ('symbol','market','entry','initial_stop','R0','direction','currency')):raise ValueError('头寸原始依据已不匹配')
                    if current['remaining']<=0:raise ValueError('头寸没有剩余数量')
                    if frozen.get('breakeven_policy')!='user_1R':raise ValueError('该笔未预选1R平保机制')
                    sign=1 if frozen['direction']=='long' else -1;level=frozen['entry']+sign*frozen['R0'];relation='gte' if sign==1 else 'lte'
                    lot_snapshot={k:current[k] for k in ('id','version','entry','initial_stop','R0','remaining','protection','breakeven_policy')}
                except (ValueError,KeyError) as e:issues.append(str(e))
            met={'gte':qd['price']>=level,'lte':qd['price']<=level,'gt':qd['price']>level,'lt':qd['price']<level}[relation]
            evaluation={'revision_id':rid,'condition_id':cond['id'],'quote_id':q['id'],'clock':clock.isoformat(),'clock_mode':cond['clock'],'met':met,'issues':issues,'level':level,'lot':lot_snapshot,
                        'anchor_recorded_at':v['revision']['created_at'] if cond['basis']=='preanchored_exception' else None,
                        'anchor_provenance':d.get('anchor_provenance') if cond['basis']=='preanchored_exception' else None}
            previous=next((e for e in reversed(v['events']) if e['kind']=='evaluation' and e['data']['revision_id']==rid and e['data']['condition_id']==cond['id']),None)
            comparable={k:evaluation[k] for k in ('quote_id','met','issues','level','lot')}
            if not previous or any(previous['data'].get(k)!=val for k,val in comparable.items()):self.event(c,v['id'],'evaluation',evaluation)
            if issues or not met:continue
            oid=digest([v['id'],rid,cond['id']]);alert={'event_id':oid,'plan_id':v['id'],'symbol':v['symbol'],'revision_id':rid,'condition':cond,'price':qd['price'],'quote_time':qd['time'],'quote_source':qd['source'],'origin_input_sha256':source['input_sha256'],'origin_cutoff':source['data_cutoff'],'frozen_source_id':d['source_id'],'intent':d['intent'],'qualification':v['qualification'],'entry_ready_effective':v['entry_ready_effective'],'risk_policy_version':RISK_POLICY,'lot':lot_snapshot,'effective_level':level,'teacher_audio_verified':False,'research_only':True,'external_order_sent':False,'actual_protection_changed':False,'clock_mode':cond['clock'],'message':'1R研究预警：请人工复核平保；保护尚未改变' if cond['purpose']=='holding_1R' else '研究关注条件触发；不是成交或开仓指令'}
            c.execute("INSERT OR IGNORE INTO outbox(id,plan_id,revision_id,state,next_attempt,data) VALUES(?,?,?,'pending',?,?)",(oid,v['id'],rid,now.isoformat(),encode(alert)))
    def tick(self,fail_sink=False):
        c=self.connect();now=utcnow();sent=0
        try:
            c.execute('BEGIN IMMEDIATE')
            for r in c.execute('SELECT id FROM plans').fetchall():self.evaluate(c,self.view(c,r[0]),now)
            for r in c.execute("SELECT * FROM outbox WHERE state IN ('pending','failed','blocked') AND next_attempt<=?",(now.isoformat(),)).fetchall():
                v=self.view(c,r['plan_id'])
                if v['state']!='watching' or v['revision']['id']!=r['revision_id']:
                    c.execute("UPDATE outbox SET state='cancelled',last_error='计划已暂停或被替换' WHERE id=?",(r['id'],));continue
                # Pending delivery must still pass current quote/source/holding checks.
                latest=next((e for e in reversed(v['events']) if e['kind']=='evaluation' and e['data']['revision_id']==r['revision_id'] and e['data']['condition_id']==json.loads(r['data'])['condition']['id']),None)
                if not latest or latest['data']['issues'] or not latest['data']['met']:
                    c.execute("UPDATE outbox SET state='blocked',last_error='最新条件暂未满足或报价未核验，等待恢复' WHERE id=?",(r['id'],));continue
                attempts=r['attempts']+1
                if fail_sink:
                    c.execute("UPDATE outbox SET state='failed',attempts=?,last_error='本地sink故障注入',next_attempt=? WHERE id=?",(attempts,now.isoformat(),r['id']))
                else:
                    c.execute('INSERT OR IGNORE INTO sink VALUES(?,?)',(r['id'],r['data']));c.execute("UPDATE outbox SET state='sent_sink',attempts=?,last_error=NULL WHERE id=?",(attempts,r['id']));sent+=1
                self.event(c,r['plan_id'],'delivery',{'outbox_id':r['id'],'state':'failed' if fail_sink else 'sent_sink','attempt':attempts,'external_delivery':False})
            c.commit();return {'sent_to_local_sink':sent,'at':now.isoformat()}
        except Exception:c.rollback();raise
        finally:c.close()
    def export(self):
        c=self.connect()
        try:
            c.execute('BEGIN');data={t:[dict(r) for r in c.execute('SELECT * FROM '+t+' ORDER BY '+('seq' if t=='events' else ('key' if t=='commands' else 'id')))] for t in ('plans','sources','events','commands','outbox','sink')};c.commit();return {'format':RULE,'data':data,'sha256':digest(data)}
        finally:c.close()
    def restore(self,snapshot):
        if snapshot.get('format')!=RULE or digest(snapshot['data'])!=snapshot.get('sha256'):raise ValueError('备份格式/校验失败')
        c=self.connect()
        try:
            c.execute('BEGIN IMMEDIATE');tables=('plans','sources','events','commands','outbox','sink')
            if set(snapshot['data'])!=set(tables):raise ValueError('备份表异常')
            if any(c.execute('SELECT 1 FROM '+t+' LIMIT 1').fetchone() for t in tables):raise Conflict('只能恢复到全新空研究库')
            for t in tables:
                columns={r[1] for r in c.execute('PRAGMA table_info('+t+')')}
                for row in snapshot['data'][t]:
                    if set(row)!=columns:raise ValueError('备份列异常')
                    keys=list(row);c.execute('INSERT INTO '+t+'('+','.join(keys)+') VALUES('+','.join('?' for _ in keys)+')',[row[k] for k in keys])
            for r in c.execute('SELECT id FROM plans').fetchall():self.view(c,r[0])
            c.commit()
        except Exception:c.rollback();raise
        finally:c.close()
