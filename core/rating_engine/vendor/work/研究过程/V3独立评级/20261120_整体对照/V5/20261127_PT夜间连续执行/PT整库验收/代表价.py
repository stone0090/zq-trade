"""Select a body-supported representative within the same completed PT tests."""
from statistics import median


def current_reactions(rows, center, half, scale, observe):
    result = observe(rows, (center-half,center+half), scale)
    return [x for x in result['standard'] if x['era']==result['final_era']]


def same_reactions(before, after):
    return len(before)==len(after) and all(
        set(a['contacts']).intersection(b['contacts']) for a,b in zip(before,after))


def choose(options, costs, incumbent, rows, half, scale, observe):
    center=options[incumbent]['center']
    previous=current_reactions(rows,center,half,scale,observe)
    if len(previous)<3:
        return incumbent,None
    bodies=[max(max(rows[i]['Open'],rows[i]['Close']) for i in event['contacts'])
            for event in previous]
    representative=median(bodies)
    choices=[incumbent]
    for k,option in enumerate(options):
        level=option['center']
        if k==incumbent or not center-half<=level<=center+half:
            continue
        if not same_reactions(previous,current_reactions(rows,level,half,scale,observe)):
            continue
        choices.append(k)
    selected=min(choices,key=lambda i:(abs(options[i]['center']-representative),costs[i]))
    return selected,dict(old_center=center,selected_center=options[selected]['center'],
                         representative=representative,completed_rounds=len(previous),
                         candidates_same_group=len(choices))
