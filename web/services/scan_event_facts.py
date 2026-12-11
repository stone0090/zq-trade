"""Versioned, branch-independent OHLCV facts. No NLP, policy, inference or fetch.

Facts apply to the supplied sequence/selected level, not to an independently
verified teacher level. Event declarations and model narratives remain intact.
"""
import copy,math,statistics
from datetime import datetime
from zoneinfo import ZoneInfo
from web.services.intent_research import digest
from web.services.scan_joint_m35.geometry import BRANCH_EVENTS
VERSION='ohlcv-event-facts-m37-v1'

def numeric(value):return type(value) in (int,float) and math.isfinite(value)
def finite(value):return value if value is not None and math.isfinite(value) else None
def timestamp(value,timezone):
    if not isinstance(value,str):raise ValueError('missing_timestamp')
    result=datetime.fromisoformat(value)
    if result.tzinfo is None:
        if not timezone:raise ValueError('naive_time_without_declared_timezone')
        result=result.replace(tzinfo=ZoneInfo(timezone))
    return result

def diagnose(public,proposal,*,volume_window=20):
    if type(volume_window)!=int or volume_window<1:raise ValueError('volume_window must be positive integer')
    bars=public.get('bars') or [];timezone=public.get('timezone')
    try:local_zone=ZoneInfo(timezone) if timezone else None
    except (KeyError,TypeError,ValueError):local_zone=None
    cutoff_value=public.get('bar_cutoff') or public.get('decision_cutoff');evaluation_value=public.get('evaluation_cutoff')
    issues=[]
    def time_or_issue(value,name):
        if value is None:return None
        try:return timestamp(value,timezone)
        except (ValueError,TypeError,KeyError) as error:issues.append({'field':name,'issue':str(error)});return None
    cutoff=time_or_issue(cutoff_value,'bar_cutoff');evaluation=time_or_issue(evaluation_value,'evaluation_cutoff')
    positions={};metadata=[]
    for index,bar in enumerate(bars):
        ident=bar.get('bar_id') if isinstance(bar,dict) else None
        if isinstance(ident,str) and ident:positions.setdefault(ident,[]).append(index)
        row_issues=[];valid=isinstance(bar,dict)
        if not isinstance(ident,str) or not ident:row_issues.append('invalid_bar_id')
        if valid:
            prices=[bar.get(k) for k in ('open','high','low','close')];volume=bar.get('volume')
            valid=all(numeric(v) for v in prices) and numeric(volume) and volume>=0
            if valid:valid=bar['low']<=bar['open']<=bar['high'] and bar['low']<=bar['close']<=bar['high']
        if not valid:row_issues.append('invalid_numeric_OHLCV')
        t=time_or_issue(bar.get('source_time') if isinstance(bar,dict) else None,'bar:'+str(index))
        close=time_or_issue(bar.get('bar_close') if isinstance(bar,dict) else None,'bar_close:'+str(index)) if isinstance(bar,dict) and bar.get('bar_close') is not None else t
        after=None if cutoff is None or t is None or close is None else t>cutoff or close>cutoff
        after_eval=None if evaluation is None or t is None or close is None else t>evaluation or close>evaluation
        if index and t is not None and metadata[-1]['time'] is not None and t<=metadata[-1]['time']:row_issues.append('non_increasing_source_time')
        metadata.append({'numeric_valid':valid,'time':t,'close':close,'after_cutoff':after,'after_evaluation_cutoff':after_eval,'issues':row_issues})
    for ident,indices in positions.items():
        if len(indices)>1:issues.append({'bar_id':ident,'issue':'duplicate_bar_id','indices':indices})
    for i,meta in enumerate(metadata):
        for issue in meta['issues']:issues.append({'index':i,'issue':issue})
    candidates=proposal.get('candidates') if isinstance(proposal,dict) else None
    out={'version':VERSION,'source_input_sha256':public.get('source_input_sha256'),'image_sha256':public.get('image_sha256'),
         'raw_proposal_sha256':digest(proposal),'public_input_sha256':digest(public),
         'source_binding_matches':isinstance(proposal,dict) and all(isinstance(public.get(k),str) and len(public[k])==64 and proposal.get(k)==public[k] for k in ('source_input_sha256','image_sha256')),
         'bar_cutoff':cutoff_value,'evaluation_cutoff':evaluation_value,'bar_count':len(bars),'source_issues':issues,
         'volume_baseline':{'kind':'arithmetic_mean_of_previous_supplied_bars','window':volume_window,'authority':'descriptive engineering parameter, not teacher threshold'},
         'time_authority':'supplied bar timestamps/cutoffs only; not historical availability or exchange-calendar proof',
         'crossing_definition':'strict whole-band body crossing: open < lower and close > upper (or inverse); endpoint contact is touch, not strict crossing',
         'gap_definition':'next open minus prior supplied close; full range gap separately uses previous high/low; neither infers intrabar path',
         'selected_level_authority':'model selected level, not independently verified teacher level',
         'narrative_validation':'raw narrative preserved; no automatic NLP truth judgement',
         'semantic_decision':'UNKNOWN','quality_verified':False,'teacher_GT_credit':0,'notification_eligible':False,'model_calls':0,'candidates':[]}
    if not isinstance(candidates,list):out['source_issues'].append({'issue':'missing_candidates_list'});return out
    valid_volume_indices=[i for i,m in enumerate(metadata) if m['numeric_valid']]
    as_of_indices=[i for i in valid_volume_indices if metadata[i]['after_cutoff'] is False and metadata[i]['after_evaluation_cutoff'] is not True]
    max_volume=max((bars[i]['volume'] for i in valid_volume_indices),default=None)
    max_asof=max((bars[i]['volume'] for i in as_of_indices),default=None)
    def per_bar(index,level,direction):
        bar=bars[index];meta=metadata[index];lo,hi=level if level is not None else (None,None)
        prior=bars[index-1] if index and metadata[index-1]['numeric_valid'] else None
        pc=prior['close'] if prior is not None else None
        gap=finite(bar['open']-pc) if pc is not None else None
        before=list(range(max(0,index-volume_window),index));valid_before=all(metadata[i]['numeric_valid'] for i in before)
        try:mean=statistics.fmean(bars[i]['volume'] for i in before) if before and valid_before else None
        except OverflowError:mean=None
        ratio=bar['volume']/mean if mean is not None and mean>0 else None
        if ratio is not None and not math.isfinite(ratio):ratio=None
        contacts=None if level is None else bar['low']<=hi and bar['high']>=lo
        body_contacts=None if level is None else min(bar['open'],bar['close'])<=hi and max(bar['open'],bar['close'])>=lo
        up=None if level is None else bar['open']<lo and bar['close']>hi
        down=None if level is None else bar['open']>hi and bar['close']<lo
        margin=None if level is None or direction not in ('long','short') else bar['close']-hi if direction=='long' else lo-bar['close']
        prior_time=metadata[index-1]['time'] if index else None
        date_changed=None if meta['time'] is None or prior_time is None else (meta['time'].astimezone(local_zone).date()!=prior_time.astimezone(local_zone).date() if local_zone else meta['time'].date()!=prior_time.date())
        return {'bar_id':bar['bar_id'],'index':index,'ohlcv':{k:bar[k] for k in ('open','high','low','close','volume')},
                'source_time':bar.get('source_time'),'after_bar_cutoff':meta['after_cutoff'],'after_evaluation_cutoff':meta['after_evaluation_cutoff'],
                'previous_supplied_bar_id':prior.get('bar_id') if prior is not None and isinstance(prior.get('bar_id'),str) and len(positions.get(prior['bar_id'],[]))==1 else None,
                'previous_index':index-1 if index else None,'previous_bar_id_as_supplied':prior.get('bar_id') if prior is not None else None,
                'previous_bar_identity_valid':None if prior is None else isinstance(prior.get('bar_id'),str) and len(positions.get(prior['bar_id'],[]))==1,'previous_close':pc,
                'opening_gap_amount':gap,'opening_gap_percent':None if pc in (None,0) or gap is None else finite(100*(gap/abs(pc))),
                'full_candle_range_gap_up':None if prior is None else bar['low']>prior['high'],
                'full_candle_range_gap_down':None if prior is None else bar['high']<prior['low'],
                'opening_gap_exits_level_up':None if prior is None or level is None else pc<=hi and bar['open']>hi,
                'opening_gap_exits_level_down':None if prior is None or level is None else pc>=lo and bar['open']<lo,
                'previous_close_at_or_below_lower_and_open_above_upper':None if prior is None or level is None else pc<=lo and bar['open']>hi,
                'previous_close_at_or_above_upper_and_open_below_lower':None if prior is None or level is None else pc>=hi and bar['open']<lo,
                'candle_touches_level':contacts,'body_touches_level':body_contacts,'body_crosses_entire_level_up':up,'body_crosses_entire_level_down':down,
                'directional_body_crosses_entire_level':up if direction=='long' else down if direction=='short' else None,
                'close_directional_margin':finite(margin),
                'entire_candle_above_level':None if level is None else bar['low']>hi,'entire_candle_below_level':None if level is None else bar['high']<lo,
                'volume_prior_mean':mean,'volume_prior_count':len(before),'volume_ratio_to_prior_mean':ratio,
                'volume_ratio_unknown_reason':None if ratio is not None else 'no valid prior window, zero baseline, or nonfinite ratio',
                'max_volume_among_valid_supplied_bars':None if max_volume is None else bar['volume']==max_volume,
                'max_volume_among_valid_as_of_bars':None if max_asof is None else bar['volume']==max_asof,
                'source_elapsed_since_prior_seconds':None if not index or meta['time'] is None or metadata[index-1]['time'] is None else (meta['time']-metadata[index-1]['time']).total_seconds(),
                'source_local_date_changed':date_changed}
    for ci,candidate in enumerate(candidates):
        if not isinstance(candidate,dict):out['candidates'].append({'candidate_index':ci,'issues':['invalid_candidate_object'],'events':[]});continue
        raw_level=candidate.get('key_level');level=None;candidate_issues=[]
        if raw_level is not None:
            if isinstance(raw_level,list) and len(raw_level)==2 and all(numeric(x) for x in raw_level) and raw_level[0]<=raw_level[1]:level=raw_level
            else:candidate_issues.append('invalid_selected_key_level_not_repaired')
        if level is None:candidate_issues.append('selected_key_level_unknown')
        mode,branch,direction=(candidate.get(k) for k in ('mode','branch','direction'))
        scope_known=isinstance(mode,str) and isinstance(branch,str) and (mode,branch) in BRANCH_EVENTS
        allowed=set(BRANCH_EVENTS.get((mode,branch),()))|{'observation'} if scope_known else set()
        if mode=='standard':allowed|={'prior_release','adjustment'}
        row={'candidate_index':ci,'mode_as_proposed':mode,'direction_as_proposed':direction,'branch_as_proposed':branch,
             'branch_known':scope_known,'key_level_as_proposed':copy.deepcopy(raw_level),
             'model_narrative':candidate.get('visual_reason'),'unknowns_as_proposed':copy.deepcopy(candidate.get('unknowns')),
             'issues':candidate_issues,'semantic_decision':'UNKNOWN','events':[]}
        for ei,event in enumerate(candidate.get('events') or []):
            raw=copy.deepcopy(event);entry={'event_index':ei,'event_as_proposed':raw,'facts':None,'issues':[],
                                           'index_valid':None,'range_identity_valid':None,'as_of_usable':None,
                                           'role_in_original_protocol':'unspecified; not retrospectively assigned background/branch role'}
            row['events'].append(entry)
            if not isinstance(event,dict):entry['issues'].append('invalid_event_object');continue
            key='tests' if event.get('kind')=='test' else event.get('kind')
            entry['branch_accepts_kind']=key in allowed if row['branch_known'] else None
            if entry['branch_accepts_kind'] is False:entry['issues'].append('kind_not_in_selected_branch; facts_still_computed')
            a,b=event.get('start_bar_id'),event.get('end_bar_id')
            if a is None or b is None:entry.update(index_valid=None);entry['issues'].append('unknown_event_indices');continue
            if not isinstance(a,str) or not isinstance(b,str) or a not in positions or b not in positions:entry.update(index_valid=False);entry['issues'].append('unavailable_bar_id_not_clamped');continue
            if len(positions[a])!=1 or len(positions[b])!=1:entry.update(index_valid=False);entry['issues'].append('ambiguous_duplicate_bar_id');continue
            start,end=positions[a][0],positions[b][0]
            if start>end:entry.update(index_valid=False);entry['issues'].append('reversed_event_range_not_repaired');continue
            entry.update(index_valid=True,start_index=start,end_index=end)
            indices=list(range(start,end+1))
            if not all(metadata[i]['numeric_valid'] for i in indices):entry['issues'].append('invalid_OHLCV_in_event_range');continue
            bad_identity_indices=[i for i in indices if not isinstance(bars[i].get('bar_id'),str) or not bars[i].get('bar_id') or len(positions.get(bars[i]['bar_id'],[]))!=1]
            entry['range_identity_valid']=not bad_identity_indices
            if bad_identity_indices:
                entry.update(index_valid=False,invalid_identity_indices=bad_identity_indices,as_of_usable=False)
                entry['issues'].append('missing_invalid_or_duplicate_identity_inside_event_range; no skip or invented ID')
                continue
            numeric_rows=[per_bar(i,level,direction) for i in indices]
            valid_cutoff=entry['range_identity_valid'] and all(metadata[i]['after_cutoff'] is False and metadata[i]['after_evaluation_cutoff'] is not True and not metadata[i]['issues'] for i in indices)
            if cutoff is None or (evaluation_value is not None and evaluation is None) or any(metadata[i]['time'] is None or metadata[i]['close'] is None for i in indices):valid_cutoff=None
            entry['as_of_usable']=valid_cutoff
            if valid_cutoff is False:entry['issues'].append('range_not_usable_at_supplied_observation_cutoff')
            touches=None if level is None else any(x['candle_touches_level'] for x in numeric_rows)
            interval_max_volume=max(bars[i]['volume'] for i in indices)
            entry['facts']={'scope':'arithmetic on original supplied event range; never upgrades candidate/unknown/observed declarations',
                            'count':len(indices),'range_low':min(bars[i]['low'] for i in indices),'range_high':max(bars[i]['high'] for i in indices),
                            'interval_open':bars[start]['open'],'interval_close':bars[end]['close'],
                            'any_bar_touches_selected_level':touches,
                            'any_single_body_crosses_entire_level_up':None if level is None else any(x['body_crosses_entire_level_up'] for x in numeric_rows),
                            'any_single_body_crosses_entire_level_down':None if level is None else any(x['body_crosses_entire_level_down'] for x in numeric_rows),
                            'any_opening_gap_exits_level_up':None if level is None else any(x['opening_gap_exits_level_up'] is True for x in numeric_rows),
                            'any_opening_gap_exits_level_down':None if level is None else any(x['opening_gap_exits_level_down'] is True for x in numeric_rows),
                            'max_volume_bar_ids':[bars[i]['bar_id'] for i in indices if bars[i]['volume']==interval_max_volume],
                            'per_bar':numeric_rows}
        out['candidates'].append(row)
    return out
