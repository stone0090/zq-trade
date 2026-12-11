"""Lossless evidence-reference expansion for presentation, never raw JSON repair."""
import copy


def expand_compact(raw):
    result=copy.deepcopy(raw);errors=[];pool={};seen=set()
    if not isinstance(raw,dict):return raw,['output: compact object required']
    entries=raw.get('evidence',[])
    for i,e in enumerate(entries if isinstance(entries,list) else []):
        if not isinstance(e,dict):continue
        key=e.get('id');pair=(e.get('source_line'),e.get('quote'))
        if not isinstance(key,str) or not key:errors.append(f'output.evidence[{i}]: id required');continue
        if key in pool:errors.append(f'output.evidence[{i}]: duplicate evidence id');continue
        if type(pair[0]) is not int or not isinstance(pair[1],str):errors.append(f'output.evidence[{i}]: invalid source quotation');continue
        if pair in seen:errors.append(f'output.evidence[{i}]: duplicate source quote; reuse its evidence id')
        seen.add(pair);pool[key]={'source_line':pair[0],'quote':pair[1]}
    def resolve(refs,path):
        if not isinstance(refs,list):errors.append(path+': evidence ref list required');return []
        values=[]
        for ident in refs:
            if not isinstance(ident,str) or ident not in pool:errors.append(path+': unresolved evidence ref');continue
            values.append(copy.deepcopy(pool[ident]))
        return values
    def convert(node,path):
        if isinstance(node,dict):
            for a,b in [('evidence_refs','quote_bindings'),('background_evidence_refs','background_quote_bindings'),('stage_evidence_refs','stage_quote_bindings'),('source_evidence_refs','source_quote_bindings')]:
                if a in node:node[b]=resolve(node.pop(a),path+'.'+a)
            if 'modality_evidence_ref' in node:
                ident=node.pop('modality_evidence_ref')
                if ident is None:node['original_modality_quote']=None
                elif not isinstance(ident,str) or ident not in pool:errors.append(path+': unresolved modality evidence ref');node['original_modality_quote']=None
                else:node['original_modality_quote']=pool[ident]['quote']
            for k,v in list(node.items()):convert(v,path+'.'+k)
        elif isinstance(node,list):
            for i,v in enumerate(node):convert(v,path+f'[{i}]')
    for group in ('valuable_views','gt_candidates','software_proposals'):
        items=result.get(group,[])
        for i,item in enumerate(items if isinstance(items,list) else []):
            if not isinstance(item,dict):continue
            convert(item,group+f'[{i}]')
            if group!='software_proposals':
                lines=[]
                def gather(v):
                    if isinstance(v,dict):
                        if type(v.get('source_line')) is int:lines.append(v['source_line'])
                        for child in v.values():gather(child)
                    elif isinstance(v,list):
                        for child in v:gather(child)
                gather(item);item['source_lines']=sorted(set(lines));item['exact_source_quotes']=[b['quote'] for b in item.get('quote_bindings',[])]
    result.pop('evidence',None)
    return result,errors
