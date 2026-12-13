"""Review an A assigned outside the calibrated contour-template directions."""


def nominate(previous, native_trace, calibrated_sides):
    grades = previous['grades']
    if (grades['dl']!='S' or grades['lk']!='A' or previous['direction'] in calibrated_sides
            or not native_trace or native_trace['sha']!=previous['entry_sha']):
        return None
    pick = native_trace['picks'][-1]
    if pick['chosen']!='A' or native_trace['arms']['both']=='A':
        return None
    if pick['raw']=='B' or native_trace['arms']['shape']=='B':
        return 'B'
    return None
