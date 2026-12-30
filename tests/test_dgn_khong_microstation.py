"""Experimental pycadkit DGN backend + comparison script, with fake entities (no real library needed)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from ban_do.doc_dgn_cadkit import convert_entities  # noqa: E402
from so_dgn_khong_microstation import compare_raw  # noqa: E402


def _entity(layer, kind, props=None):
    return {'layer': layer, 'kind': kind, 'props': props or {}}


def test_cadkit_keeps_level_shape_and_text_origin():
    raw, skipped = convert_entities([
        _entity('10', {'type': 'polyline', 'closed': True, 'vertices': [
            {'position': {'x': 0, 'y': 0}, 'bulge': 0},
            {'position': {'x': 2, 'y': 0}, 'bulge': 0},
            {'position': {'x': 2, 'y': 1}, 'bulge': 0}]}),
        _entity('62', {'type': 'text', 'value': '12\n34', 'position': {'x': 9, 'y': 9}},
           {'dgn.origin': [1.5, 2.5, 0]}),
        _entity('62', {'type': 'unknown'}),
    ])
    assert raw['doan'] == [{'level': '10', 'kind': 'shape',
                            'pts': [(0.0, 0.0), (2.0, 0.0), (2.0, 1.0)]}]
    assert raw['texts'] == [{'level': '62', 'lines': ['12', '34'], 'x': 1.5, 'y': 2.5}]
    assert skipped == {'unknown': 1}


def test_cadkit_text_node_and_complex_shape():
    raw, skipped = convert_entities([
        _entity('62', {'type': 'group', 'group_kind': 'text_node',
                  'origin': {'x': 0, 'y': 0}, 'children': [
                      _entity('62', {'type': 'text', 'value': 'A',
                                'position': {'x': 5, 'y': 6}},
                         {'dgn.origin': [3, 4, 0]}),
                      _entity('62', {'type': 'text', 'value': 'B',
                                'position': {'x': 5, 'y': 5}}),
                  ]}),
        _entity('10', {'type': 'group', 'group_kind': 'complex_shape', 'children': [
            _entity('10', {'type': 'line', 'start': {'x': 0, 'y': 0},
                      'end': {'x': 1, 'y': 0}}),
            _entity('10', {'type': 'line', 'start': {'x': 1, 'y': 0},
                      'end': {'x': 1, 'y': 1}}),
        ]}),
    ])
    assert raw['texts'] == [{'level': '62', 'lines': ['A', 'B'], 'x': 3.0, 'y': 4.0}]
    assert raw['doan'][0]['kind'] == 'shape'
    assert raw['doan'][0]['pts'] == [(0.0, 0.0), (1.0, 0.0), (1.0, 0.0), (1.0, 1.0)]
    assert skipped == {}


def test_compare_raw_matches_and_reports_differences():
    raw = {'doan': [{'level': '10', 'kind': 'shape',
                     'pts': [(0, 0), (2, 0), (2, 1), (0, 1)]}],
           'texts': [{'level': '62', 'lines': ['1'], 'x': 1, 'y': 1}]}
    assert compare_raw(raw, raw)['khop']
    differing = {'doan': [], 'texts': [{'level': '62', 'lines': ['2'], 'x': 1, 'y': 1}]}
    result = compare_raw(raw, differing)
    assert not result['khop']
    assert (result['doan']['thieu'], result['texts']['thieu'], result['texts']['thua']) == (1, 1, 1)
    assert result['dien_tich_shape'] == {'chuan': 2.0, 'thu': 0, 'lech': 2.0}
