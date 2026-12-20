"""Backend DGN thử nghiệm pycadkit + script đối chiếu, bằng entity giả (không cần thư viện thật)."""

import sys
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC / 'scripts'))
from ban_do.doc_dgn_cadkit import chuyen_entities  # noqa: E402
from so_dgn_khong_microstation import so_raw  # noqa: E402


def _e(layer, kind, props=None):
    return {'layer': layer, 'kind': kind, 'props': props or {}}


def test_cadkit_giu_level_shape_va_goc_text():
    raw, bo = chuyen_entities([
        _e('10', {'type': 'polyline', 'closed': True, 'vertices': [
            {'position': {'x': 0, 'y': 0}, 'bulge': 0},
            {'position': {'x': 2, 'y': 0}, 'bulge': 0},
            {'position': {'x': 2, 'y': 1}, 'bulge': 0}]}),
        _e('62', {'type': 'text', 'value': '12\n34', 'position': {'x': 9, 'y': 9}},
           {'dgn.origin': [1.5, 2.5, 0]}),
        _e('62', {'type': 'unknown'}),
    ])
    assert raw['doan'] == [{'level': '10', 'kind': 'shape',
                            'pts': [(0.0, 0.0), (2.0, 0.0), (2.0, 1.0)]}]
    assert raw['texts'] == [{'level': '62', 'lines': ['12', '34'], 'x': 1.5, 'y': 2.5}]
    assert bo == {'unknown': 1}


def test_cadkit_text_node_va_complex_shape():
    raw, bo = chuyen_entities([
        _e('62', {'type': 'group', 'group_kind': 'text_node',
                  'origin': {'x': 0, 'y': 0}, 'children': [
                      _e('62', {'type': 'text', 'value': 'A',
                                'position': {'x': 5, 'y': 6}},
                         {'dgn.origin': [3, 4, 0]}),
                      _e('62', {'type': 'text', 'value': 'B',
                                'position': {'x': 5, 'y': 5}}),
                  ]}),
        _e('10', {'type': 'group', 'group_kind': 'complex_shape', 'children': [
            _e('10', {'type': 'line', 'start': {'x': 0, 'y': 0},
                      'end': {'x': 1, 'y': 0}}),
            _e('10', {'type': 'line', 'start': {'x': 1, 'y': 0},
                      'end': {'x': 1, 'y': 1}}),
        ]}),
    ])
    assert raw['texts'] == [{'level': '62', 'lines': ['A', 'B'], 'x': 3.0, 'y': 4.0}]
    assert raw['doan'][0]['kind'] == 'shape'
    assert raw['doan'][0]['pts'] == [(0.0, 0.0), (1.0, 0.0), (1.0, 0.0), (1.0, 1.0)]
    assert bo == {}


def test_so_raw_khop_va_bao_lech():
    raw = {'doan': [{'level': '10', 'kind': 'shape',
                     'pts': [(0, 0), (2, 0), (2, 1), (0, 1)]}],
           'texts': [{'level': '62', 'lines': ['1'], 'x': 1, 'y': 1}]}
    assert so_raw(raw, raw)['khop']
    lech = {'doan': [], 'texts': [{'level': '62', 'lines': ['2'], 'x': 1, 'y': 1}]}
    kq = so_raw(raw, lech)
    assert not kq['khop']
    assert (kq['doan']['thieu'], kq['texts']['thieu'], kq['texts']['thua']) == (1, 1, 1)
    assert kq['dien_tich_shape'] == {'chuan': 2.0, 'thu': 0, 'lech': 2.0}
