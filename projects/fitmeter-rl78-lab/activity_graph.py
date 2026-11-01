"""Wii Fit U's interpretation of native Fit Meter activity records.

Step_v81.elf: SetupNewestBarGraph at 0238C3F4 loads the 30-entry
u32 tag/color table at 1004CCEC. SaveTag at 0233900C credits ascent
only for tags 14..19 with a nonnegative recorded height delta.
These categories describe the game's display, not measured physiology.
"""
from collections import Counter

TAG_COLOR_INDEX=(5,5,4,3,4,3,0,0,0,0,
                 5,5,4,3,1,1,1,1,1,1,
                 5,5,4,2,2,2,2,2,2,2)
GRAPH_CATEGORIES=('running','ascending','descending','walking','light_activity','resting')

def graph_category(tag):
    if not isinstance(tag,int) or not 0<=tag<len(TAG_COLOR_INDEX):return 'unavailable'
    return GRAPH_CATEGORIES[TAG_COLOR_INDEX[tag]]

def summarize_minutes(rows):
    """Minute-aligned, newest-first or chronological records, without guessing dates."""
    counts=Counter();up=down=credited=0;met_minutes=0.;complete=0
    for row in rows:
        tag=row.get('native_activity_tag');height=row.get('altitude_change_m');met=row.get('mets')
        counts[graph_category(tag)]+=1
        if isinstance(height,(int,float)):
            up+=max(0,height);down+=max(0,-height)
            if isinstance(tag,int) and 14<=tag<=19:credited+=max(0,height)
        if isinstance(met,(int,float)):met_minutes+=met;complete+=1
    return {'minute_samples':len(rows),'graph_category_minutes':dict(counts),
            'met_minutes':round(met_minutes,3),'met_samples':complete,
            'pressure_derived_rise_m':up,'pressure_derived_fall_m':down,
            'wii_u_qualified_ascent_m':credited,
            'absolute_altitude_available':False,
            'time_assignment':'relative samples; FD circular-buffer metadata is not a start timestamp'}
