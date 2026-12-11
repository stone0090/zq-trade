"""Strict per-line extraction bindings; no teacher or semantic self-certification."""


def binding_errors(bindings, segments, parent_lines, prefix):
    errors=[]
    if not isinstance(bindings,list):return [prefix+': binding list required']
    for i,b in enumerate(bindings):
        name=prefix+'['+str(i)+']'
        if not isinstance(b,dict):errors.append(name+': binding object required');continue
        line=b.get('source_line');quote=b.get('quote')
        if type(line) is not int or line not in segments or line not in parent_lines:
            errors.append(name+': source_line not in item and supplied ASR');continue
        if not isinstance(quote,str) or not quote or quote not in segments[line]['text']:
            errors.append(name+': quote not found on bound source_line')
    return errors


def review_contract_errors(proposal, supplied):
    errors=[];segments={s['source_line']:s for s in supplied['segments']}
    frames={f['frame_id'] for f in supplied['provided_frames']}
    if not isinstance(proposal,dict):return errors
    for group in ('valuable_views','gt_candidates'):
        items=proposal.get(group,[])
        for i,item in enumerate(items if isinstance(items,list) else []):
            if not isinstance(item,dict):continue
            prefix=group+'['+str(i)+']';refs=item.get('source_lines',[])
            refs=refs if isinstance(refs,list) else []
            item_frames=item.get('frame_ids',[]);item_frames=item_frames if isinstance(item_frames,list) else []
            bindings=item.get('quote_bindings')
            errors.extend(binding_errors(bindings,segments,refs,prefix+'.quote_bindings'))
            if isinstance(bindings,list) and item.get('exact_source_quotes')!=[b.get('quote') if isinstance(b,dict) else None for b in bindings]:
                errors.append(prefix+': exact_source_quotes must equal individually bound quotes; no cross-line concatenation')
            if group=='valuable_views' and item.get('evidence_kind')=='explicit_utterance' and not bindings:
                errors.append(prefix+': explicit utterance requires per-line quotes')
            if group=='gt_candidates' and item.get('utterance_role')!='actual_verdict':
                if item.get('possible_verdict')!='unknown' or item.get('verdict_status')!='not_a_verdict':
                    errors.append(prefix+': non-verdict must retain unknown/not_a_verdict; use action_state for attention or waiting')
            conditions=item.get('conditions',[])
            for n,c in enumerate(conditions if isinstance(conditions,list) else []):
                if not isinstance(c,dict):continue
                name=prefix+'.conditions['+str(n)+']';cb=c.get('quote_bindings');ids=c.get('frame_ids')
                errors.extend(binding_errors(cb,segments,refs,name+'.quote_bindings'))
                if not isinstance(ids,list) or any(type(f) is not int or f not in frames or f not in item_frames for f in ids):errors.append(name+': frame not supplied and cited by item')
                if c.get('state')!='unknown' and not(cb or ids):errors.append(name+': non-unknown phase needs source evidence')
                if c.get('state')=='unknown' and not(cb or ids) and not item.get('review_questions'):errors.append(name+': missing phase evidence needs a review question')
            action=item.get('execution_action')
            if isinstance(action,dict):
                errors.extend(binding_errors(action.get('quote_bindings'),segments,refs,prefix+'.execution_action.quote_bindings'))
                if not action.get('quote_bindings'):errors.append(prefix+': execution action requires attributed quotes')
            evidence=item.get('timeframe_evidence')
            if isinstance(evidence,dict):
                name=prefix+'.timeframe_evidence';bindings=evidence.get('quote_bindings');kind=evidence.get('quote_kind')
                errors.extend(binding_errors(bindings,segments,refs,name+'.quote_bindings'))
                source_lines=evidence.get('source_lines',[]);frame_ids=evidence.get('frame_ids',[])
                if not isinstance(source_lines,list) or any(x not in refs for x in source_lines):errors.append(name+': ASR sources must be cited by item')
                if not isinstance(frame_ids,list) or any(x not in item_frames for x in frame_ids):errors.append(name+': visual sources must be cited by item')
                source_lines=source_lines if isinstance(source_lines,list) else []
                frame_ids=frame_ids if isinstance(frame_ids,list) else []
                if kind=='asr_quote':
                    if not bindings or not isinstance(bindings,list) or not all(isinstance(b,dict) and b.get('source_line') in source_lines for b in bindings) or evidence.get('quote') not in [b.get('quote') for b in bindings if isinstance(b,dict)]:errors.append(name+': ASR period quote must have an individual line binding')
                elif kind=='visual_label' and (bindings or source_lines or not frame_ids):errors.append(name+': visual label must be separate from ASR quotes and have supplied frames')
    proposals=proposal.get('software_proposals',[]);views=proposal.get('valuable_views',[])
    for i,item in enumerate(proposals if isinstance(proposals,list) else []):
        if not isinstance(item,dict):continue
        refs=item.get('basis_view_indices');prefix='software_proposals['+str(i)+']'
        if not isinstance(refs,list) or not isinstance(views,list) or any(type(x) is not int or not 0<=x<len(views) for x in refs):errors.append(prefix+': knowledge view reference invalid')
        if item.get('teacher_confirmed') is not False or item.get('implementation_verified') is not False:errors.append(prefix+': proposal cannot certify teacher rule or implementation')
    return errors


def item_checks(proposal, errors):
    result={}
    if not isinstance(proposal,dict):return result
    for group in ('valuable_views','gt_candidates','software_proposals'):
        items=proposal.get(group,[]);result[group]=[]
        for i,item in enumerate(items if isinstance(items,list) else []):
            prefix=group+'['+str(i)+']'
            own=[e for e in errors if any(e.startswith(p+':') or e.startswith(p+'.') for p in (prefix,'output.'+prefix))]
            if not isinstance(item,dict) and not own:own=[prefix+': object required']
            result[group].append({'index':i,'engineering_check_pass':not own,'errors':own,'semantic_reviewed':False,'review_status':'pending'})
    return result


def _items(proposal, group):
    value=proposal.get(group,[]) if isinstance(proposal,dict) else []
    return value if isinstance(value,list) else []


def _bindings(item):
    """All attributed quotations, without treating nearby text as quoted support."""
    result=[]
    def add(value):
        if isinstance(value,list):result.extend(b for b in value if isinstance(b,dict))
    add(item.get('quote_bindings'));add(item.get('stage_quote_bindings'))
    context=item.get('reasoning_context')
    if isinstance(context,dict):add(context.get('background_quote_bindings'))
    for condition in _items(item,'conditions'):
        if isinstance(condition,dict):add(condition.get('quote_bindings'))
    for field in ('execution_action','timeframe_evidence'):
        if isinstance(item.get(field),dict):add(item[field].get('quote_bindings'))
    return result


def context_contract_errors(proposal, supplied):
    errors=[];segments={x['source_line']:x for x in supplied['segments']};order=list(segments)
    for group in ('valuable_views','gt_candidates'):
        for i,item in enumerate(_items(proposal,group)):
            if not isinstance(item,dict):continue
            name=f'{group}[{i}]';refs=item.get('source_lines');refs=refs if isinstance(refs,list) else []
            context=item.get('reasoning_context');span=[]
            if isinstance(context,dict):
                start=context.get('start_line');end=context.get('end_line')
                if type(start) is not int or type(end) is not int or start not in segments or end not in segments or order.index(start)>order.index(end):errors.append(name+'.reasoning_context: invalid supplied continuous span')
                else:span=order[order.index(start):order.index(end)+1]
                if any(x not in span for x in refs):errors.append(name+'.reasoning_context: cited source outside declared context span')
                errors.extend(binding_errors(context.get('background_quote_bindings'),segments,span,name+'.reasoning_context.background_quote_bindings'))
                if not context.get('background_quote_bindings'):errors.append(name+'.reasoning_context: example background requires attributed quotes')
            elif refs:errors.append(name+'.reasoning_context: ASR-backed claim requires continuous context')
            elif not item.get('review_questions'):errors.append(name+'.reasoning_context: absent ASR context requires review question')
            stage=item.get('stage_quote_bindings')
            errors.extend(binding_errors(stage,segments,refs,name+'.stage_quote_bindings'))
            if item.get('applicable_stage')!='unknown' and not stage:errors.append(name+'.applicable_stage: known stage requires quotes')
            if item.get('applicable_stage')=='unknown' and not item.get('review_questions'):errors.append(name+'.applicable_stage: unknown stage requires review question')
            if item.get('context_review_status')!='pending':errors.append(name+'.context_review_status: context cannot self-certify')
            for n,condition in enumerate(_items(item,'conditions')):
                if not isinstance(condition,dict):continue
                key=f'{name}.conditions[{n}]';quote=condition.get('original_modality_quote');bindings=condition.get('quote_bindings')
                texts=[b.get('quote') for b in bindings if isinstance(b,dict) and isinstance(b.get('quote'),str)] if isinstance(bindings,list) else []
                if condition.get('modality')!='unknown' and (not isinstance(quote,str) or not quote or not any(quote in text for text in texts)):errors.append(key+': original modality must bind its exact source wording')
                if condition.get('modality')=='unknown' and not item.get('review_questions'):errors.append(key+': unclear modality requires review question')
                if quote is not None and (not isinstance(quote,str) or not quote or not any(quote in text for text in texts)):errors.append(key+': modality quote not in condition bindings')
                if condition.get('state')=='unknown' and not item.get('unresolved_conditions'):errors.append(key+': unknown condition must remain in unresolved_conditions')
    views=_items(proposal,'valuable_views')
    for i,item in enumerate(_items(proposal,'software_proposals')):
        if not isinstance(item,dict):continue
        name=f'software_proposals[{i}]';refs=[]
        for index in item.get('basis_view_indices',[]) if isinstance(item.get('basis_view_indices'),list) else []:
            if type(index) is int and 0<=index<len(views) and isinstance(views[index],dict):
                value=views[index].get('source_lines',[])
                if isinstance(value,list):refs+=value
        errors.extend(binding_errors(item.get('source_quote_bindings'),segments,refs,name+'.source_quote_bindings'))
        if item.get('origin_kind')=='source_suggestion' and not item.get('source_quote_bindings'):errors.append(name+': source suggestion requires original quotes')
    return errors


def context_review_report(proposal, supplied):
    """Read-only full ASR windows. Gaps are structural prompts, never semantic verdicts."""
    segments=supplied.get('segments',[]);segments=segments if isinstance(segments,list) else []
    by_line={x['source_line']:x for x in segments if isinstance(x,dict) and type(x.get('source_line')) is int};order=list(by_line);items=[]
    for group in ('valuable_views','gt_candidates'):
        for i,item in enumerate(_items(proposal,group)):
            if not isinstance(item,dict):continue
            context=item.get('reasoning_context');context=context if isinstance(context,dict) else {}
            refs=item.get('source_lines',[]);refs=[x for x in refs if type(x) is int and x in by_line] if isinstance(refs,list) else []
            start=context.get('start_line');end=context.get('end_line');origin='declared'
            valid=type(start) is int and type(end) is int and start in by_line and end in by_line and order.index(start)<=order.index(end)
            if not valid:
                origin='inferred_from_legacy_citations_only'
                positions=[order.index(x) for x in refs]
                start=order[min(positions)] if positions else None;end=order[max(positions)] if positions else None
            span=order[order.index(start):order.index(end)+1] if start is not None and end is not None else []
            quoted={b['source_line'] for b in _bindings(item) if type(b.get('source_line')) is int and b['source_line'] in by_line and isinstance(b.get('quote'),str) and b['quote'] and b['quote'] in by_line[b['source_line']]['text']}
            gaps=[line for line in span if line not in quoted]
            items.append({'group':group,'index':i,'claim':item.get('claim') or item.get('teacher_reason_candidate'),'role':item.get('utterance_role'),'verdict':item.get('possible_verdict'),'action_state':item.get('action_state'),'applicable_stage':item.get('applicable_stage','unknown'),'example_background':context.get('example_background'),'conditions':_items(item,'conditions'),'unresolved_conditions':_items(item,'unresolved_conditions'),'span_origin':origin,'start_line':start,'end_line':end,'unquoted_source_lines':gaps,'source_segments':[{**by_line[line],'quoted':line in quoted} for line in span],'review_status':'pending','accepted_as_complete_rule':False,'review_prompt':'未引用行可能包含条件、转折、建议或背景，也可能是无关语句；请逐行复核。跨度外仍可能有背景或约束，不能据无缺口认定完整。'})
    return {'schema':'video-context-human-review-v1','items':items,'available_source_segments':list(by_line.values()),'software_proposals':_items(proposal,'software_proposals'),'semantic_reviewed':False,'audio_reviewed':False,'teacher_verified':False,'accepted_as_complete_rule':False,'qualified_GT_count':0,'scope':'Structural quotation gaps and full ASR windows only; no automatic condition recognition or omission certification.'}
