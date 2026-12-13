"""Read the cold-verified 185/188 and 48/55 research candidate."""
from 收盘换层门禁 import HERE, LOCK, PUBLIC, current as previous, metrics, read, replay, seal


def accepted(role):
    assert read(LOCK)==seal()
    rows,old=previous(role)
    trial=read(HERE/(role+'-收盘换层验收.json'))
    cold={r['id']:r['out'] for r in read(HERE/'收盘换层正式行情冷算.json')}
    for case,match in trial['actual'].items():
        assert all(cold[case]['output'][k]==match['output'][k] for k in PUBLIC)
    output=old|{k:v['output'] for k,v in trial['actual'].items()}
    score=trial['score']['all']
    assert not score['losses'] and metrics(rows,output)[0]==score['after']
    assert score['after']['whole']>=score['before']['whole']
    assert score['after']['opportunity_hit']>=score['before']['opportunity_hit']
    return rows,output


if __name__=='__main__':
    for group in ('development','validation'):
        data,output=accepted(group)
        score=metrics(data,output)[0]
        print(group,score['dl_hit'],score['dl_n'],score['whole'],score['flat'],score['opportunity_hit'])
