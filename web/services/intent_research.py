"""Append-only intent research. Reads discovery evidence; never writes GT or outbox."""
import hashlib,json,uuid,html,math
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from fastapi import HTTPException
from core.intent import policy
from web import config

REGISTRY = Path(__file__).resolve().parents[2]/'core/intent/source_registry.json'

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def now():return datetime.now(timezone.utc).isoformat()
def fail(code,message):raise HTTPException(code,message)
def stamp(value,market):
    try:
        t=datetime.fromisoformat(value.replace('Z','+00:00'))
        if not t.tzinfo:t=t.replace(tzinfo=ZoneInfo({'cn':'Asia/Shanghai','hk':'Asia/Hong_Kong','us':'America/New_York','fx':'UTC','crypto':'UTC'}[market]))
        return t.astimezone(timezone.utc)
    except (ValueError,KeyError,TypeError):fail(422,'截止或K线时间无法核验')

def migrate(conn):
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS intent_cases (
      id TEXT PRIMARY KEY, request_key TEXT NOT NULL UNIQUE, request_sha TEXT NOT NULL,
      origin_kind TEXT NOT NULL, origin_id TEXT NOT NULL, symbol TEXT NOT NULL, market TEXT NOT NULL,
      cutoff TEXT NOT NULL, config_json TEXT NOT NULL, input_json TEXT NOT NULL,
      input_sha256 TEXT NOT NULL, source_json TEXT NOT NULL, source_sha256 TEXT NOT NULL,
      chart_svg TEXT NOT NULL, chart_sha256 TEXT NOT NULL, original_png BLOB NOT NULL,
      original_png_sha256 TEXT NOT NULL, created_at TEXT NOT NULL, selected_png BLOB
    );
    CREATE TABLE IF NOT EXISTS intent_events (
      seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
      case_id TEXT NOT NULL REFERENCES intent_cases(id), revision INTEGER NOT NULL,
      kind TEXT NOT NULL, data_json TEXT NOT NULL, created_at TEXT NOT NULL,
      UNIQUE(case_id,revision)
    );
    CREATE TABLE IF NOT EXISTS intent_reviews (
      seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
      case_id TEXT NOT NULL REFERENCES intent_cases(id), revision INTEGER NOT NULL,
      event_revision INTEGER NOT NULL, data_json TEXT NOT NULL, created_at TEXT NOT NULL,
      UNIQUE(case_id,revision)
    );
    CREATE TABLE IF NOT EXISTS intent_results (
      seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE,
      case_id TEXT NOT NULL REFERENCES intent_cases(id), revision INTEGER NOT NULL,
      kind TEXT NOT NULL, data_json TEXT NOT NULL, created_at TEXT NOT NULL,
      UNIQUE(case_id,revision)
    );
    CREATE INDEX IF NOT EXISTS idx_intent_cutoff ON intent_cases(cutoff DESC);
    CREATE TABLE IF NOT EXISTS intent_profile_samples (
      id TEXT PRIMARY KEY, request_json TEXT NOT NULL, profile_json TEXT NOT NULL,
      raw_archive BLOB NOT NULL, checksum BLOB NOT NULL, receipt_json TEXT NOT NULL,
      created_at TEXT NOT NULL
    );
    ''')
    if 'selected_png' not in {r['name'] for r in conn.execute('PRAGMA table_info(intent_cases)')}:
        conn.execute('ALTER TABLE intent_cases ADD COLUMN selected_png BLOB')
    from web.services.stock_profiles import migrate as stock_profile_migrate
    stock_profile_migrate(conn)

def sources():
    r=json.loads(REGISTRY.read_text())
    for s in r['sources']:
        p=Path(s['path'])
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=s['sha256']:
            fail(409,'教学来源已有变化，需核读并更新来源版本')
    return r

def capture(conn,kind,rid):
    if kind=='opportunity':
        row=conn.execute('SELECT r.result_json,r.chart_path,r.stock_id FROM opportunities o JOIN scan_results r ON r.id=o.result_id WHERE o.id=?',(rid,)).fetchone()
        if not row:fail(404,'扫描发现来源不存在')
        result=json.loads(row['result_json']);card=result.get('score_card') or {};path=row['chart_path']
    else:
        row=conn.execute('SELECT * FROM stocks WHERE id=?',(rid,)).fetchone()
        if not row:fail(404,'品种/标注来源不存在')
        if (kind=='instrument')!=(row['end_date'] is None):fail(422,'来源类型与截止快照不一致')
        card=json.loads(row['score_card_json'] or '{}');path=row['chart_path']
    from web.services.release_reviews import frozen_source
    evidence=frozen_source(card)
    png=Path(path or '').resolve()
    if not png.is_relative_to(config.CHARTS_DIR.resolve()) or not png.is_file():fail(409,'分析图表不存在，请先完成分析')
    image=png.read_bytes()
    if not image.startswith(b'\x89PNG\r\n\x1a\n') or len(image)>10_000_000:fail(409,'来源图表格式或大小无效')
    return evidence,image

def chart(dataset):
    bars=dataset['bars'];n=len(bars);lo=min(b['Low'] for b in bars);hi=max(b['High'] for b in bars)
    span=max(hi-lo,1e-6);parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 420">', '<rect width="1100" height="420" fill="white"/>']
    y=lambda p:360-(p-lo)/span*310
    for b in bars:
        x=50+(b['id']+.5)*1000/n;c='#059669' if b['Close']>=b['Open'] else '#dc2626';w=min(12,700/n)
        parts.append(f'<line x1="{x:.3f}" x2="{x:.3f}" y1="{y(b["High"]):.3f}" y2="{y(b["Low"]):.3f}" stroke="{c}"/>')
        parts.append(f'<rect x="{x-w/2:.3f}" y="{min(y(b["Open"]),y(b["Close"])):.3f}" width="{w:.3f}" height="{max(abs(y(b["Open"])-y(b["Close"])),1):.3f}" fill="{c}"/>')
        if n<=45 or b['id']%max(n//15,1)==0:parts.append(f'<text x="{x:.3f}" y="385" font-size="10" text-anchor="middle">{b["id"]}</text>')
    for v in (lo,(hi+lo)/2,hi):parts.append(f'<text x="3" y="{y(v):.3f}" font-size="10">{v:.2f}</text>')
    parts.append(f'<text x="50" y="408" font-size="12">{html.escape(dataset["symbol"])} · {html.escape(dataset["period"])} · 截止 {html.escape(dataset["cutoff"])}</text></svg>')
    return ''.join(parts)

def render_png(dataset):
    """Plan compatibility PNG contains only selected bars, never original future pixels."""
    import io
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig=Figure(figsize=(11,4));FigureCanvasAgg(fig);ax=fig.subplots()
    for b in dataset['bars']:
        color='#059669' if b['Close']>=b['Open'] else '#dc2626'
        ax.vlines(b['id'],b['Low'],b['High'],colors=color)
        ax.vlines(b['id'],b['Open'],b['Close'],colors=color,linewidth=4)
    ax.set_title(dataset['symbol']+' | '+dataset['cutoff']);ax.set_xlabel('Frozen bar ID')
    buf=io.BytesIO();fig.savefig(buf,format='png');return buf.getvalue()

def create(conn,request):
    conn.execute('BEGIN IMMEDIATE')
    previous=conn.execute('SELECT id,request_sha FROM intent_cases WHERE request_key=?',(request.key,)).fetchone()
    if previous:
        if previous['request_sha']!=digest(request.model_dump()):fail(409,'幂等键已用于不同请求')
        return view(conn,previous['id'])
    evidence,image=capture(conn,request.origin_kind,request.origin_id)
    if evidence['sha256']!=request.expected_input_sha256:fail(409,'来源已变化，请刷新后冻结')
    dataset=json.loads(json.dumps(evidence['dataset']));market=dataset['market']
    limit=stamp(request.cutoff or dataset['cutoff'],market)
    if limit>datetime.now(timezone.utc):fail(422,'研究截止不能晚于实际记录时刻')
    original=dataset['bars'];prior=None;selected=[]
    for b in original:
        t=stamp(b['time'],market)
        if prior and t<=prior:fail(422,'来源K线时间顺序无效')
        prior=t
        prices=[b.get(k) for k in ('Open','High','Low','Close','Volume')]
        if any(not isinstance(x,(int,float)) or not math.isfinite(x) for x in prices):fail(422,'OHLCV需为有限数值')
        if b['Low']>min(b['Open'],b['Close']) or b['High']<max(b['Open'],b['Close']) or b['Low']>b['High'] or b['Volume']<0:fail(422,'OHLCV边界无效')
        if t<=limit:selected.append(b)
    if not selected:fail(422,'截止前没有K线')
    if limit>stamp(dataset['cutoff'],market):fail(422,'截止晚于来源可见数据')
    dataset['bars']=selected;dataset['cutoff']=selected[-1]['time']
    frozen={'dataset':dataset,'origin_input_sha256':evidence['sha256'],'selected_cutoff':limit.isoformat(),
            'bar_closed_status':'legacy_provider_timestamp_not_independently_verified',
            'profile_kind':'price_visual_only','teacher_gt':False}
    registry=sources();svg=chart(dataset);cid=str(uuid.uuid4())
    conn.execute('INSERT INTO intent_cases VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (cid,request.key,digest(request.model_dump()),request.origin_kind,request.origin_id,dataset['symbol'],market,limit.isoformat(),
         json.dumps(request.model_dump()|{'policy_version':policy.POLICY_VERSION},ensure_ascii=False),json.dumps(frozen,ensure_ascii=False),digest(frozen),
         json.dumps(registry,ensure_ascii=False),digest(registry),svg,hashlib.sha256(svg.encode()).hexdigest(),image,
         hashlib.sha256(image).hexdigest(),now(),render_png(dataset)))
    return view(conn,cid)

def get_case(conn,cid):
    r=conn.execute('SELECT * FROM intent_cases WHERE id=?',(cid,)).fetchone()
    if not r:fail(404,'意图标注不存在')
    return r

def view(conn,cid):
    r=get_case(conn,cid);case=json.loads(r['config_json']);case.update(id=cid,symbol=r['symbol'],market=r['market'],cutoff=r['cutoff'],created_at=r['created_at'],input_sha256=r['input_sha256'],source_sha256=r['source_sha256'],chart_sha256=r['chart_sha256'])
    input_data=json.loads(r['input_json']);registry=json.loads(r['source_json']);issues=[]
    if case.get('policy_version')!=policy.POLICY_VERSION:issues.append('策略版本已有变化，需新建版本重新审核')
    if digest(input_data)!=r['input_sha256'] or digest(registry)!=r['source_sha256'] or hashlib.sha256(r['chart_svg'].encode()).hexdigest()!=r['chart_sha256'] or hashlib.sha256(r['original_png']).hexdigest()!=r['original_png_sha256']:issues.append('冻结证据完整性校验失败')
    try:
        if digest(sources())!=r['source_sha256']:issues.append('来源版本已变化')
    except HTTPException:issues.append('教学来源已有变化')
    try:
        current,current_png=capture(conn,r['origin_kind'],r['origin_id'])
        if hashlib.sha256(current_png).hexdigest()!=r['original_png_sha256']:issues.append('来源图表已有变化，需重新冻结')
        if current['sha256']!=input_data['origin_input_sha256']:issues.append('来源输入已有变化，旧标注保留；请新建冻结版本')
    except HTTPException:issues.append('来源当前不可核验，旧证据保留')
    events=[json.loads(e['data_json'])|dict(id=e['id'],kind=e['kind'],revision=e['revision'],recorded_at=e['created_at']) for e in conn.execute('SELECT * FROM intent_events WHERE case_id=? ORDER BY seq',(cid,))]
    reviews=[json.loads(e['data_json'])|dict(id=e['id'],revision=e['revision'],event_revision=e['event_revision'],recorded_at=e['created_at']) for e in conn.execute('SELECT * FROM intent_reviews WHERE case_id=? ORDER BY seq',(cid,))]
    history=[dict(id=e['id'],revision=e['revision'],kind=e['kind'],data=json.loads(e['data_json']),recorded_at=e['created_at']) for e in conn.execute('SELECT * FROM intent_results WHERE case_id=? ORDER BY seq',(cid,))]
    case['revision']=max([0]+[e['revision'] for e in events+reviews+history]);case['event_revision']=max([0]+[e['revision'] for e in events])
    replaced={e['replaces_id'] for e in events if e.get('replaces_id')}
    # Location supports tests/entry checks without being a review criterion itself.
    chart_kinds=set().union(*policy.EVENT_KINDS.values())|{'location'}
    active=[e for e in events if e['id'] not in replaced and e['kind'] in chart_kinds]
    profiles=[e for e in events if e['kind']=='profile']
    for entry in profiles:
        p=entry.get('profile') or {};payload={k:v for k,v in p.items() if k!='profile_sha256'}
        if p.get('profile_sha256')!=digest(payload) or entry.get('input_sha256')!=case['input_sha256']:
            issues.append('分布版本完整性校验失败，旧审核失效')
    from web.services.stock_profiles import state as stock_profile_state
    profile_state=stock_profile_state(conn,case,events)
    issues.extend(profile_state['integrity_issues'])
    decision=policy.evaluate(case,active,reviews,issues)
    if 'profile_quality' in policy.required(case) and profile_state['effective_source_qualification']!='pass':
        decision['missing_evidence'].extend(profile_state['missing'])
        if profile_state['profile_id'] is None:
            decision['missing_evidence'].extend(['真实逐笔字段：trade_id、带时区time、price、quantity','供应商/交易所、成交粒度与原始归档SHA及覆盖范围','数量单位/币种、顺序去重与冻结图复权兼容证据'])
    review_revision=max([0]+[x['revision'] for x in reviews])
    for item in history:
        if item['kind']=='research_watch':
            proof=item['data']
            item['effective']=bool(decision['research_watch_eligible'] and proof.get('event_revision')==case['event_revision'] and proof.get('review_revision')==review_revision and proof.get('input_sha256')==case['input_sha256'] and proof.get('source_sha256')==case['source_sha256'])
            item['validity']='active' if item['effective'] else 'historical_invalid'
    case.update(input=input_data,sources=registry,events=active,event_history=events,profiles=profiles,profile_state=profile_state,
                profile_range_defaults={'start':stamp(input_data['dataset']['bars'][0]['time'],case['market']).isoformat(),'end_exclusive':case['cutoff']},
                reviews=reviews,history=history,decision=decision,
                required=[dict(id=n,label=policy.LABELS[n],source_rule=policy.rule_for(case,n),event_kinds=sorted(policy.EVENT_KINDS[n])) for n in policy.required(case)],
                chart_url=f'/api/research/intent/cases/{cid}/chart',original_chart_url=f'/api/research/intent/cases/{cid}/original-chart')
    return case

def bar_distribution(conn,cid,req):
    """Append changed distribution inputs to the event revision; keep old reviews."""
    from core.intent.profiles import ProfileRange,bar_profile
    from datetime import timedelta
    case=bound(conn,cid,req);data=json.loads(json.dumps(case['input']['dataset']));bars=data['bars']
    if req.end_bar>=len(bars):fail(422,'分布范围超出冻结截止')
    for b in bars:b['time']=stamp(b['time'],case['market']).isoformat()
    # Bar proxy selection is inclusive by ID. The +1 microsecond only includes
    # the end timestamp; it does not invent an interval or measured dwell time.
    end=stamp(bars[req.end_bar]['time'],case['market'])+timedelta(microseconds=1)
    cutoff=stamp(case['cutoff'],case['market'])+timedelta(microseconds=1)
    try:
        spec=ProfileRange(start=bars[req.start_bar]['time'],end_exclusive=end.isoformat(),cutoff=cutoff.isoformat(),bin_anchor=req.bin_anchor,bin_width=req.bin_width)
        result=bar_profile(data,spec,req.kind)
    except (ValueError,IndexError) as exc:
        from pydantic import ValidationError
        message=exc.errors()[0]['msg'].removeprefix('Value error, ') if isinstance(exc,ValidationError) else str(exc)
        fail(422,message)
    result['manifest']['provenance'].update(intent_input_sha256=case['input_sha256'],selected_start_bar=req.start_bar,selected_end_bar=req.end_bar,selection_semantics='inclusive_bar_timestamp_not_measured_time_interval')
    result.pop('profile_sha256',None);result['profile_sha256']=digest(result)
    event_data={'profile':result,'input_sha256':case['input_sha256'],'note':'分布输入版本追加；历史审核保留但不再适用'}
    conn.execute('INSERT INTO intent_events(id,case_id,revision,kind,data_json,created_at) VALUES (?,?,?,?,?,?)',
        (str(uuid.uuid4()),cid,case['revision']+1,'profile',json.dumps(event_data,ensure_ascii=False),now()))
    return view(conn,cid)

def public_profile_sample(conn,req):
    """Isolated actual single-venue measurement, never attach to stock cases."""
    import csv,io,zipfile
    from datetime import timedelta
    from core.intent.profiles import binance_daily_trades,trade_tpo,ProfileManifest
    root=config.PROFILE_SAMPLE_DIR
    if root is None:fail(409,'尚未配置本地公开逐笔归档审计目录')
    try:
        raw=(root/'venue_trades.response').read_bytes();checksum=(root/'venue_checksum.response').read_bytes()
        receipts=json.loads((root/'public-requests.json').read_text())
        receipt=next(r for r in receipts if r['name']=='venue_trades')
        checksum_receipt=next(r for r in receipts if r['name']=='venue_checksum')
        url='https://data.binance.vision/data/spot/daily/trades/BNBUSDT/BNBUSDT-trades-2024-01-01.zip'
        for data,proof,target in ((raw,receipt,url),(checksum,checksum_receipt,url+'.CHECKSUM')):
            if proof.get('status')!=200 or proof.get('url')!=target or proof.get('sha256')!=hashlib.sha256(data).hexdigest() or proof.get('bytes')!=len(data):
                raise ValueError('公开请求记录与本地归档不一致')
        result=binance_daily_trades(raw,checksum,'BNBUSDT','2024-01-01',req.range)
        if req.data_kind=='time_tpo':
            with zipfile.ZipFile(io.BytesIO(raw)) as z:csv_raw=z.read('BNBUSDT-trades-2024-01-01.csv')
            records=[dict(id=r[0],price=r[1],quantity=r[2],time=(datetime(1970,1,1,tzinfo=timezone.utc)+timedelta(milliseconds=int(r[4]))).isoformat()) for r in csv.reader(io.StringIO(csv_raw.decode()))]
            result=trade_tpo(records,ProfileManifest.model_validate(result['manifest']|{'data_kind':'time_tpo'}),req.period_seconds)
    except (ValueError,OSError,KeyError,StopIteration,zipfile.BadZipFile) as exc:fail(422,'公开样本无法核验：'+str(exc))
    result['manifest']['provenance'].update(local_request_receipt_sha256=digest(receipts),
        download_evidence='retained_local_https_request_receipt_and_provider_checksum',
        receipt_origin_independently_authenticated=False)
    result.pop('profile_sha256',None);result['profile_sha256']=digest(result)
    sid=str(uuid.uuid4());recorded=now()
    conn.execute('INSERT INTO intent_profile_samples VALUES (?,?,?,?,?,?,?)',(sid,json.dumps(req.model_dump()),json.dumps(result),raw,checksum,json.dumps(receipts),recorded))
    return {'id':sid,'created_at':recorded,'profile':result,'scope':'真实单场所加密资产测量；不代表三大股票市场、老师GT或交易资格'}

def get_public_profile_sample(conn,sid):
    row=conn.execute('SELECT * FROM intent_profile_samples WHERE id=?',(sid,)).fetchone()
    if not row:fail(404,'分布测量版本不存在')
    p=json.loads(row['profile_json']);payload={k:v for k,v in p.items() if k!='profile_sha256'}
    manifest=p['manifest'];provenance=manifest['provenance']
    if p.get('profile_sha256')!=digest(payload) or hashlib.sha256(row['raw_archive']).hexdigest()!=manifest['raw_sha256'] or hashlib.sha256(row['checksum']).hexdigest()!=provenance['checksum_sha256'] or digest(json.loads(row['receipt_json']))!=provenance['local_request_receipt_sha256']:
        fail(409,'归档或分布测量证据完整性校验失败')
    return {'id':row['id'],'profile':p,'created_at':row['created_at']}

def bound(conn,cid,req):
    conn.execute('BEGIN IMMEDIATE');case=view(conn,cid)
    if case['revision']!=req.expected_revision or case['input_sha256']!=req.input_sha256:fail(409,'输入或审核版本已变化，请刷新')
    if case['decision']['stale_issues']:fail(409,'；'.join(case['decision']['stale_issues']))
    return case

def event(conn,cid,req):
    case=bound(conn,cid,req);bars=case['input']['dataset']['bars']
    if req.end_bar>=len(bars):fail(422,'事件超出冻结截止')
    if req.replaces_id and req.replaces_id not in {e['id'] for e in case['events']}:fail(422,'被替换事件不存在或已失效')
    if req.kind in ('structure','location','concentration') and any(e['kind']==req.kind and e['id']!=req.replaces_id for e in case['events']):fail(422,'同一研究形态仅保留一个结构/价格区域；修订请选择替换事件')
    if req.kind in ('location','concentration') and req.price_low is None:fail(422,'关键区域需明确价格上下沿')
    eid=str(uuid.uuid4());data=req.model_dump(exclude={'expected_revision','input_sha256'});data['input_sha256']=case['input_sha256']
    conn.execute('INSERT INTO intent_events(id,case_id,revision,kind,data_json,created_at) VALUES (?,?,?,?,?,?)',(eid,cid,case['revision']+1,req.kind,json.dumps(data,ensure_ascii=False),now()))
    return view(conn,cid)

def review(conn,cid,req):
    case=bound(conn,cid,req);events={e['id']:e for e in case['events']};criteria=req.criteria
    if req.action=='withdraw':
        if not req.withdraw_reason.strip():fail(422,'撤回需填写理由')
        data={'reviewer':req.reviewer,'action':'withdraw','criteria':[{'criterion':n,'state':'unknown','event_refs':[],'reason':'人工撤回：'+req.withdraw_reason,'source_rule':policy.rule_for(case,n)} for n in policy.required(case)],'timing':{'state':'unknown','reason':'人工撤回时间审核'},'authority':'manual','input_sha256':case['input_sha256'],'source_sha256':case['source_sha256'],'policy_version':policy.POLICY_VERSION}
        conn.execute('INSERT INTO intent_reviews(id,case_id,revision,event_revision,data_json,created_at) VALUES (?,?,?,?,?,?)',(str(uuid.uuid4()),cid,case['revision']+1,case['event_revision'],json.dumps(data,ensure_ascii=False),now()))
        return view(conn,cid)
    if not criteria and req.timing is None:fail(422,'至少提交条件或时间审核')
    if req.timing:
        timing=req.timing
        if not timing.source.strip() or not timing.reason.strip():fail(422,'时间复核来源与理由不能为空')
        available=stamp(timing.evidence_available_at,case['market']);decision_at=stamp(timing.decision_at,case['market'])
        frozen_at=stamp(case['created_at'],case['market'])
        last_event=max([frozen_at]+[stamp(e['recorded_at'],case['market']) for e in case['events']])
        if decision_at<last_event:fail(422,'研究判断不能早于当前引用事件的实际记录时刻')
        if not stamp(case['cutoff'],case['market'])<=available<=decision_at<=datetime.now(timezone.utc):fail(422,'时间证据须满足截止≤证据可见≤判断≤实际记录时刻')
        # Freeze proves availability at the latest by capture, never original publication.
        if timing.state=='pass' and available<frozen_at:fail(422,'当前接口只能核验冻结后可见；不能人工倒填历史价格触发前证据')
    selected={}
    for saved in case['reviews']:
        if saved['event_revision']==case['event_revision']:
            selected.update({x['criterion']:x for x in saved['criteria']})
    selected.update({x.criterion:x.model_dump() for x in criteria})
    if len({c.criterion for c in criteria})!=len(criteria):fail(422,'审核条件重复')
    for c in criteria:
        if c.criterion not in policy.required(case) or c.source_rule!=policy.rule_for(case,c.criterion):fail(422,'条件或教学来源与分支不匹配')
        refs=[events.get(i) for i in c.event_refs]
        if any(e is None for e in refs):fail(422,'事件引用不属于当前冻结版本')
        if any(e['kind'] not in policy.EVENT_KINDS[c.criterion] for e in refs):fail(422,'引用事件类型与条件不匹配')
        if c.state!='pass':continue
        if not refs:fail(422,'批准必须引用当前事件证据')
        if c.criterion=='profile_quality' and (case['profile_state']['effective_source_qualification']!='pass' or case['profile_state']['quality_state']!='pass'):
            fail(422,'真实逐笔来源资格、复权兼容及分布质量审核未通过；不能用估算或来源声明代替')
        if c.criterion=='key_tests':validate_tests(case,refs)
        validate_order(case,c.criterion,refs,selected)
    # Recheck every selected passing criterion after a partial edit, including dependents.
    for item in selected.values():
        if item['state']=='pass':
            refs=[events[i] for i in item['event_refs']]
            validate_order(case,item['criterion'],refs,selected)
    data={'reviewer':req.reviewer,'action':'review','timing':req.timing.model_dump() if req.timing else None,'criteria':[c.model_dump() for c in criteria], 'authority':'manual','input_sha256':case['input_sha256'], 'source_sha256':case['source_sha256'],'policy_version':policy.POLICY_VERSION}
    conn.execute('INSERT INTO intent_reviews(id,case_id,revision,event_revision,data_json,created_at) VALUES (?,?,?,?,?,?)',
        (str(uuid.uuid4()),cid,case['revision']+1,case['event_revision'],json.dumps(data,ensure_ascii=False),now()))
    return view(conn,cid)

def pick(case,kind):
    return [e for e in case['events'] if e['kind']==kind]

def validate_tests(case,refs):
    tests=sorted(refs,key=lambda e:e['start_bar']);bars=case['input']['dataset']['bars'];locations=pick(case,'location')
    if len(tests)<3 or len({e['id'] for e in tests})<3 or not locations:fail(422,'至少三次独立测试并标记关键区域')
    loc=locations[-1];low,high=loc['price_low'],loc['price_high']
    for i,t in enumerate(tests):
        touched=any(b['Low']<=high and b['High']>=low for b in bars[t['start_bar']:t['end_bar']+1])
        if not touched or t['end_bar']==t['start_bar']:fail(422,'测试需包含接触及随后反应的独立区间')
        if i:
            prev=tests[i-1]
            gap=bars[prev['end_bar']+1:t['start_bar']]
            if t['start_bar']<=prev['end_bar'] or not any(b['Low']>high or b['High']<low for b in gap):fail(422,'连续接触不算独立测试；两次之间需离开关键区域')

def validate_order(case,criterion,refs,selected):
    """Validate the actual reviewed chain, never unselected candidate events."""
    if criterion not in ('consumption','key_tests') and len(refs)!=1:
        fail(422,'该条件请选择一个明确的主链事件')
    events={e['id']:e for e in case['events']}
    def before(predecessor,target,strict=False):
        review=selected.get(predecessor)
        if not review or review['state']!='pass' or len(review['event_refs'])!=1:
            fail(422,'先审核主链前驱条件：'+policy.LABELS[predecessor])
        event=events.get(review['event_refs'][0])
        if not event or not (event['end_bar']<target['start_bar'] if strict else event['end_bar']<=target['start_bar']):
            fail(422,'已审核事件时序不成立：'+predecessor+' → '+criterion)
    for target in refs:
        if criterion in ('noticeable_run','limited_run'):before('prior_breakout',target)
        if criterion=='return':before('noticeable_run',target,True)
        if criterion=='reaction':before('return',target)
        if criterion=='lean':before('limited_run',target)
        if criterion=='ty' and case['entry_form']=='poc_lean':before('lean',target)
        if criterion=='ty' and case['entry_form']=='retest_ty':before('return',target)
        if criterion in ('startup','prior_breakout'):
            if criterion=='startup':before('ty',target,True)
            locations=pick(case,'location') if case['location_branch']=='key_level' else pick(case,'concentration')
            if not locations:fail(422,'启动缺少价格区域')
            loc=locations[-1];bar=case['input']['dataset']['bars'][target['end_bar']]
            if (case['direction']=='long' and bar['Close']<=loc['price_high']) or (case['direction']=='short' and bar['Close']>=loc['price_low']):fail(422,'启动收价尚未越过目标区域')
        if criterion in ('return','lean'):
            locations=pick(case,'location') if case['location_branch']=='key_level' else pick(case,'concentration')
            if not locations:fail(422,'回到或贴合区域前需明确价格区域')
            loc=locations[-1];bars=case['input']['dataset']['bars'][target['start_bar']:target['end_bar']+1]
            if not any(b['Low']<=loc['price_high'] and b['High']>=loc['price_low'] for b in bars):fail(422,'事件区间尚未触及所标价格区域')
        if criterion in ('ty','startup','reaction','lean','prior_breakout'):
            struct=selected.get('structure')
            if not struct or struct['state']!='pass' or len(struct['event_refs'])!=1:fail(422,'需要审核同一形态的独立结构')
            start=events[struct['event_refs'][0]]['start_bar']
            if target['start_bar']<start:fail(422,'入场链早于被交易的独立结构')

def evaluate(conn,cid,req):
    case=bound(conn,cid,req);d=case['decision']
    if req.save_watch and not d['research_watch_eligible']:fail(422,'只有当前识别通过可保存研究关注')
    data={'decision':d,'input_sha256':case['input_sha256'],'source_sha256':case['source_sha256'],'event_revision':case['event_revision'],'review_revision':max([0]+[r['revision'] for r in case['reviews']]),'chart_sha256':case['chart_sha256']}
    conn.execute('INSERT INTO intent_results(id,case_id,revision,kind,data_json,created_at) VALUES (?,?,?,?,?,?)',
        (str(uuid.uuid4()),cid,case['revision']+1,'research_watch' if req.save_watch else 'evaluation',json.dumps(data,ensure_ascii=False),now()))
    return view(conn,cid)

def proposal(conn,cid,req):
    case=bound(conn,cid,req)
    conn.execute('INSERT INTO intent_results(id,case_id,revision,kind,data_json,created_at) VALUES (?,?,?,?,?,?)',
        (str(uuid.uuid4()),cid,case['revision']+1,'model_proposal',json.dumps({'model':req.model,'observations':req.observations,'authority':'model_proposal','input_sha256':case['input_sha256']},ensure_ascii=False),now()))
    return view(conn,cid)
