"""Stock trade imports and manual evidence; declarations never certify a feed."""
import hashlib,json,uuid
from datetime import timedelta
from core.intent.profiles import import_stock_trades,stock_low_region,instant,digest
from web.services import intent_research as intent

ASPECTS=('source','coverage','units','timezone','granularity','sequence','adjustment','quality')
ASPECT_LABELS=dict(source='来源资格',coverage='范围与覆盖',units='价量单位',timezone='日期与时区',granularity='成交粒度',sequence='序列与缺口',adjustment='复权兼容')


def migrate(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS intent_trade_inputs (
      profile_event_id TEXT PRIMARY KEY REFERENCES intent_events(id), raw_csv BLOB NOT NULL,
      metadata_json TEXT NOT NULL, raw_sha256 TEXT NOT NULL, metadata_sha256 TEXT NOT NULL,
      created_at TEXT NOT NULL
    )''')


def append(conn,case,kind,data):
    eid=str(uuid.uuid4())
    data.update(input_sha256=case['input_sha256'])
    data['record_sha256']=digest(data)
    conn.execute('INSERT INTO intent_events(id,case_id,revision,kind,data_json,created_at) VALUES (?,?,?,?,?,?)',
        (eid,case['id'],case['revision']+1,kind,json.dumps(data,ensure_ascii=False),intent.now()))
    return eid


def raw_input(conn,p):
    row=conn.execute('SELECT * FROM intent_trade_inputs WHERE profile_event_id=?',(p['id'],)).fetchone()
    if row is None:intent.fail(409,'逐笔原始输入缺失')
    metadata=json.loads(row['metadata_json'])
    if hashlib.sha256(row['raw_csv']).hexdigest()!=row['raw_sha256'] or row['raw_sha256']!=p['profile']['manifest']['raw_sha256'] or digest(metadata)!=row['metadata_sha256'] or digest({'raw_sha256':row['raw_sha256'],'metadata':metadata})!=p['profile']['manifest']['input_sha256']:
        intent.fail(409,'逐笔原始输入或来源声明完整性失败')
    return row


def current_profile(case,pid):
    if not case['profiles'] or case['profiles'][-1]['id']!=pid:
        intent.fail(409,'分布版本已变化，请刷新后选择当前版本')
    p=case['profiles'][-1]
    if p['profile']['manifest']['data_kind']!='trade_price_volume':
        intent.fail(422,'此流程只审核规范逐笔价量，不能用估算或TPO替代')
    return p


def import_trades(conn,cid,req):
    import csv,io
    case=intent.bound(conn,cid,req)
    if case['market'] not in ('cn','hk','us'):intent.fail(422,'此导入用于股票市场')
    if not req.imported_by.strip():intent.fail(422,'导入者不能为空')
    bars=case['input']['dataset']['bars'];cutoff=intent.stamp(case['cutoff'],case['market'])
    if instant(req.range.end_exclusive)>cutoff or instant(req.range.cutoff)!=cutoff:
        intent.fail(422,'逐笔范围及截止必须受冻结标注截止约束')
    if instant(req.range.start)<intent.stamp(bars[0]['time'],case['market']):
        intent.fail(422,'逐笔固定范围早于冻结图表起点')
    raw=req.raw_csv.encode('utf-8')
    try:
        # Freeze only data available by the case cutoff, including unused rows.
        reader=csv.DictReader(io.StringIO(req.raw_csv.removeprefix('\ufeff')))
        if reader.fieldnames==['id','time','price','quantity']:
            for r in reader:
                if not isinstance(r.get('time'),str):raise ValueError('逐笔时间字段缺失')
                if instant(r['time'])>cutoff:raise ValueError('导入原始逐笔含冻结截止后的数据，不能纳入当前标注')
        result=import_stock_trades(raw,req.metadata,req.range,case['symbol'],case['market'])
    except ValueError as exc:intent.fail(422,str(exc))
    result['manifest']['provenance'].update(intent_input_sha256=case['input_sha256'],imported_by=req.imported_by,
        chart_adjustment=case['input']['dataset'].get('adjustment','unknown'),
        chart_compatibility='unverified_until_frozen_price_basis_and_source_qualification_confirmed')
    result.pop('profile_sha256',None);result['profile_sha256']=digest(result)
    eid=append(conn,case,'profile',dict(profile=result,note='股票逐笔声明输入；来源资格待独立核验'))
    metadata=req.metadata.model_dump()
    conn.execute('INSERT INTO intent_trade_inputs VALUES (?,?,?,?,?,?)',(eid,raw,json.dumps(metadata,ensure_ascii=False),hashlib.sha256(raw).hexdigest(),digest(metadata),intent.now()))
    return intent.view(conn,cid)


def evidence(conn,cid,req):
    case=intent.bound(conn,cid,req);p=current_profile(case,req.profile_id)
    if any(not getattr(req,k).strip() for k in ('content','reference','submitted_by')):intent.fail(422,'证据、引用和提交者不能为空白')
    append(conn,case,'profile_evidence',dict(profile_id=p['id'],profile_sha256=p['profile']['profile_sha256'],aspect=req.aspect,
        reference=req.reference,content=req.content,content_sha256=hashlib.sha256(req.content.encode()).hexdigest(),
        submitted_by=req.submitted_by,verification='submitted_unverified',note='证据声明保留，不能自行授予供应商资格'))
    return intent.view(conn,cid)


def anchors(conn,cid,req):
    case=intent.bound(conn,cid,req);p=current_profile(case,req.profile_id)
    if case['direction']!='long':intent.fail(422,'股票低位30%价格区域仅核读做多，不授予做空对称许可')
    b=case['input']['dataset']['bars']
    if not 0<=req.start_bar<=req.high_bar<=req.end_bar<len(b) or not req.start_bar<=req.low_bar<=req.end_bar:
        intent.fail(422,'价格锚点必须在所选冻结K线范围内')
    refs={e['id']:e for e in case['profile_state']['evidence']}
    if any(i not in refs or refs[i]['aspect']!='adjustment' for i in req.adjustment_evidence_refs):
        intent.fail(422,'复权证据必须属于当前分布的复权证据')
    if req.chart_adjustment in ('qfq','hfq'):
        intent.fail(422,'原始未复权价量不能直接与复权图比较；本版未实现已核验因子的转换')
    frozen_adjustment=case['input']['dataset'].get('adjustment','unknown')
    if frozen_adjustment!='unknown' and req.chart_adjustment!='unknown' and frozen_adjustment!=req.chart_adjustment:
        intent.fail(422,'所选价格基准与冻结图表复权口径不一致')
    if req.chart_adjustment=='unadjusted' and not req.adjustment_evidence_refs:
        intent.fail(422,'声明未复权需引用证据；仅声明不能改变冻结图表的未知口径')
    try:region=stock_low_region(str(b[req.high_bar]['High']),str(b[req.low_bar]['Low']),case['direction'])
    except ValueError as exc:intent.fail(422,str(exc))
    append(conn,case,'price_anchors',dict(profile_id=p['id'],profile_sha256=p['profile']['profile_sha256'],
        start_bar=req.start_bar,end_bar=req.end_bar,high_bar=req.high_bar,low_bar=req.low_bar,
        high_time=b[req.high_bar]['time'],low_time=b[req.low_bar]['time'],region=region,
        chart_adjustment_claim=req.chart_adjustment,frozen_chart_adjustment=frozen_adjustment,
        adjustment_evidence_refs=req.adjustment_evidence_refs,
        compatibility='pass' if frozen_adjustment==req.chart_adjustment=='unadjusted' else 'unknown',note=req.note))
    return intent.view(conn,cid)


def audit(conn,cid,req):
    case=intent.bound(conn,cid,req);p=current_profile(case,req.profile_id);s=case['profile_state']
    if not req.reviewer.strip():intent.fail(422,'审核者不能为空')
    if len({c.aspect for c in req.checks})!=len(req.checks):intent.fail(422,'审核维度重复')
    refs={e['id']:e for e in s['evidence']}
    for check in req.checks:
        if not check.reason.strip():intent.fail(422,'审核理由不能为空')
        if any(i not in refs or refs[i]['aspect']!=check.aspect for i in check.evidence_refs):intent.fail(422,'审核证据与当前分布或维度不一致')
        if check.state=='pass' and check.aspect=='adjustment' and (not s['anchors'] or s['anchors']['compatibility']!='pass'):
            intent.fail(422,'冻结图表复权口径尚未匹配，不能审核为兼容通过')
        if check.state=='pass' and check.aspect=='quality' and s['effective_source_qualification']!='pass':
            intent.fail(422,'供应商真实逐笔资格、覆盖和兼容性未核验；分布质量不能通过')
    append(conn,case,'profile_audit',dict(profile_id=p['id'],profile_sha256=p['profile']['profile_sha256'],
        reviewer=req.reviewer,checks=[x.model_dump() for x in req.checks],
        evidence_ids=[e['id'] for e in s['evidence']],anchor_id=s['anchors']['id'] if s['anchors'] else None,
        authority='manual_opinion_not_provider_certification',note='人工意见与有效来源资格分别保存'))
    return intent.view(conn,cid)


def state(conn,case,events):
    """No caller-declared authority path. Qualified suppliers require a future adapter."""
    profiles=[e for e in events if e['kind']=='profile'];p=profiles[-1] if profiles else None
    empty=dict(profile_id=None,evidence=[],anchors=None,audits=[],effective_audit=None,effective_source_qualification='unknown',
        quality_state='unknown',missing=['尚未导入规范逐笔'],integrity_issues=[])
    if not p or p['profile']['manifest']['data_kind']!='trade_price_volume':return empty
    pid=p['id'];evidence=[e for e in events if e['kind']=='profile_evidence' and e['profile_id']==pid]
    aa=[e for e in events if e['kind']=='price_anchors' and e['profile_id']==pid];a=aa[-1] if aa else None
    audits=[e for e in events if e['kind']=='profile_audit' and e['profile_id']==pid]
    effective=[r for r in audits if r['evidence_ids']==[e['id'] for e in evidence] and r['anchor_id']==(a['id'] if a else None)]
    latest=effective[-1] if effective else None
    checks={}
    # Accumulate partial reviews only for identical evidence/anchor basis.
    for r in effective:checks.update({c['aspect']:c for c in r['checks']})
    issues=[]
    try:raw_input(conn,p)
    except intent.HTTPException as exc:issues.append(exc.detail)
    for entry in events:
        if entry['kind'] in ('profile_evidence','price_anchors','profile_audit') or entry['kind']=='profile' and entry.get('record_sha256'):
            saved={k:v for k,v in entry.items() if k not in ('record_sha256','id','revision','recorded_at','kind')}
            if digest(saved)!=entry.get('record_sha256'):issues.append('分布证据或审核记录完整性失败')
    for e in evidence:
        if hashlib.sha256(e['content'].encode()).hexdigest()!=e['content_sha256']:issues.append('来源证据完整性失败')
    # We have no authenticated stock supplier adapter yet. Manual declarations,
    # documents and pass opinions cannot manufacture that qualification.
    failed=any(c['state']=='fail' for k,c in checks.items() if k!='quality')
    qualification='fail' if failed else 'unknown'
    missing=['供应商来源及成交粒度尚未由合格适配器独立核验']
    missing += [ASPECT_LABELS[k]+'证据或审核待补' for k in ASPECTS[:-1] if checks.get(k,{}).get('state')!='pass']
    if not a:missing.append('股票做多价格锚点待选')
    elif a['compatibility']!='pass':missing.append('冻结图表复权兼容性待核')
    quality=checks.get('quality',{}).get('state','unknown')
    if quality=='pass' and qualification!='pass':quality='unknown'
    return dict(profile_id=pid,evidence=evidence,anchors=a,audits=audits,effective_audit=latest,
        effective_checks=checks,effective_source_qualification=qualification,quality_state=quality,missing=missing,
        integrity_issues=issues,scope='人工意见不等于供应商认证；未生成交易资格')
