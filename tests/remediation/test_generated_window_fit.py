"""QA17 B. A 1.5m window cannot fit beside the 1.2m entrance on a 4m wall."""
from acs_residential_generation import _fit_generated_windows


def test_window_fit():
    win = dict(edge='E', width=1.5, offset=4.5, id='w_majlis')
    door = dict(edge='E', width=1.2, offset=2)
    room = dict(name='المجلس', rect=[8.4,4.6,6,4], walls='full', role='majlis', doors=[door], windows=[win])
    model = dict(levels=[dict(template='ground', index=0)], floors={'ground':dict(rooms=[room])})
    assert not _fit_generated_windows(model, None, 'نافذة المجلس على الجهة الشرقية')
    assert win['offset'] == 4.5
    assert _fit_generated_windows(model, None, '')
    assert win['edge'] in ('N','S') and win['offset'] == 3 and win['width'] == 1.5
    assert door == dict(edge='E', width=1.2, offset=2)
    assert len(model['meta']['assumptions']) == 1
    assert not _fit_generated_windows(model, None, '')
    win.update(width=8, offset=15)
    assert not _fit_generated_windows(model, None, '')
    assert win['offset'] == 15


if __name__ == '__main__':
    test_window_fit()


def test_private_connection():
    from acs_residential_generation import _reach_doors
    from acs_residential_access import SINGLE_DWELLING
    def door(edge):
        return dict(edge=edge, offset=1, width=0.9, height=2.1, material='wood')
    inlet=dict(id='entry', role='entrance', unit_id='one', rect=[0,0,2,3], doors=[door('N'),door('E')])
    hall=dict(id='hall',role='corridor',unit_id='one',rect=[2,0,2,3],doors=[door('W')])
    bed=dict(id='bed',role='bedroom',unit_id='one',rect=[4,0,4,3],doors=[])
    model=dict(levels=[dict(template='g',index=0)],floors={'g':dict(rooms=[inlet,hall,bed])})
    for role in ['bathroom','majlis','bedroom','kitchen']:
        hall['role']=role
        assert not _reach_doors(model,None,SINGLE_DWELLING)
    hall['role']='corridor'
    hall['name']='ممر الضيوف'
    assert not _reach_doors(model,None,SINGLE_DWELLING)
    hall['name']='ممر العائلة'
    assert _reach_doors(model,None,SINGLE_DWELLING)
    assert bed['doors'][0]['edge']=='W' and hall['doors'][-1]['edge']=='E'
    assert not _reach_doors(model,None,SINGLE_DWELLING)


if __name__ == '__main__':
    test_private_connection()
