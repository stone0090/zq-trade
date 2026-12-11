"""Validator only for the explicitly published M29 schema subset."""
import math
SUPPORTED={'$schema','title','type','const','enum','oneOf','anyOf','required','properties','additionalProperties','items','minItems','maxItems','minLength'}
def errors(value,schema,path='$'):
    if set(schema)-SUPPORTED:raise ValueError('unsupported schema keyword')
    result=[]
    for keyword in ('oneOf','anyOf'):
        if keyword in schema:
            n=sum(not errors(value,s,path) for s in schema[keyword])
            if (keyword=='oneOf' and n!=1) or (keyword=='anyOf' and n<1):return [path+':'+keyword]
    t=schema.get('type');types=t if isinstance(t,list) else [t] if t else []
    def istype(k):
        return {'null':lambda:value is None,'object':lambda:isinstance(value,dict),'array':lambda:isinstance(value,list),'string':lambda:isinstance(value,str),'number':lambda:isinstance(value,(int,float)) and not isinstance(value,bool) and abs(value)<=1e308 and math.isfinite(value)}[k]()
    if types and not any(istype(k) for k in types):return [path+':type']
    if 'const' in schema and value!=schema['const']:result.append(path+':const')
    if 'enum' in schema and value not in schema['enum']:result.append(path+':enum')
    if isinstance(value,str) and len(value)<schema.get('minLength',0):result.append(path+':minLength')
    if isinstance(value,dict):
        props=schema.get('properties',{});result += [path+'.'+k+':required' for k in schema.get('required',[]) if k not in value]
        if schema.get('additionalProperties') is False:result += [path+'.'+str(k)+':unexpected' for k in value if k not in props]
        for k,s in props.items():
            if k in value:result+=errors(value[k],s,path+'.'+k)
    if isinstance(value,list):
        if len(value)<schema.get('minItems',0) or len(value)>schema.get('maxItems',float('inf')):result.append(path+':length')
        if 'items' in schema:
            for i,v in enumerate(value):result+=errors(v,schema['items'],f'{path}[{i}]')
    return result
