"""Explicit current timing for dispatch fixtures; not real market/teacher data."""


def current_entry_card():
    return {'total_klines':101,
            'ty_result':{'passed':True,'pending':False,'squeeze_start_idx':96,
                         'squeeze_end_idx':99,'squeeze_length':4},
            'dn_result':{'pending':False,'direction':'bullish',
                         'trigger_idx':100,'merged_count':1}}
