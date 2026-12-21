"""scripts/chuyen_cau_truc_du_lieu.py: chạy thử không đổi gì; thực hiện thì giữ input + JSON bản đồ, xóa dẫn xuất, tạo cau_hinh;
chạy lại không có gì; đích đã có dữ liệu thì dừng."""

import json
import sys

import pytest

import config
from conftest import load_script


def _old_tree(root):
    d = root / 'data'
    (d / 'input' / 'excel').mkdir(parents=True); (d / 'input' / 'excel' / 'a.xlsx').write_bytes(b'x')
    (d / 'input' / 'README.md').write_text('in', encoding='utf-8')
    (d / 'input' / 'ho_so_quet' / 'BO' / 'HS1').mkdir(parents=True); (d / 'input' / 'ho_so_quet' / 'BO' / 'HS1' / 'HS1-GT.pdf').write_bytes(b'p')
    (d / 'input' / 'ban_do').mkdir(); (d / 'input' / 'ban_do' / 'DC81.dgn').write_bytes(b'd')
    (d / 'processed' / 'ban_do' / 'raw').mkdir(parents=True)
    (d / 'processed' / 'ban_do' / '81.json').write_text('{}'); (d / 'processed' / 'ban_do' / 'raw' / '81.raw.json').write_text('{}')
    (d / 'processed' / 'extracted' / 'b1').mkdir(parents=True); (d / 'processed' / 'extracted' / 'b1' / 'x.pdf').write_bytes(b'0' * 1000)
    (d / 'processed' / 'extracted' / 'README.md').write_text('r')
    (d / 'processed' / 'theo_doi').mkdir(); (d / 'processed' / 'theo_doi' / 'THEO_DOI_GCN.xlsx').write_bytes(b't')
    (d / 'processed' / 'README.md').write_text('r')
    (d / 'output' / 'bao_cao' / 'b1').mkdir(parents=True); (d / 'output' / 'bao_cao' / 'b1' / 'bc.xlsx').write_bytes(b'b')
    (d / 'output' / 'README.md').write_text('r')
    (d / 'templates' / 'word').mkdir(parents=True); (d / 'templates' / 'word' / 'm.docx').write_bytes(b'm')
    (d / 'chuan').mkdir(); (d / 'chuan' / 'bo_chuan.json').write_text('{}')


def test_dry_run_and_execute(tmp_path):
    module = load_script('chuyen_cau_truc_du_lieu.py')
    _old_tree(tmp_path)
    paths = config.duong_dan(tmp_path, 'bac_ninh/viet_yen')
    jobs = module.plan(tmp_path, 'bac_ninh/viet_yen')
    kinds = {(kind, str(s.name) if s else str(d.name)) for kind, s, d, _, _ in jobs}
    assert ('move', 'excel') in kinds and ('move', 'ho_so_quet') in kinds and ('move', 'ban_do') in kinds
    assert ('move_file', '81.json') in kinds and ('delete', 'raw') in kinds and ('delete', 'extracted') in kinds and ('delete', 'theo_doi') in kinds
    assert ('delete', 'output') in kinds and ('create', 'cau_hinh.json') in kinds
    assert any('CỘT VÀNG' in note for kind, _, _, _, note in jobs if kind == 'delete')
    assert (tmp_path / 'data' / 'processed' / 'extracted' / 'b1' / 'x.pdf').exists()        # kế hoạch không đổi gì
    text = module.render_table(jobs, tmp_path)
    assert 'XÓA' in text and 'GIỮ' in text and 'Tổng xóa' in text

    module.execute(tmp_path, 'bac_ninh/viet_yen', jobs)
    assert (paths['INPUT_EXCEL'] / 'a.xlsx').read_bytes() == b'x' and (paths['INPUT_HO_SO'] / 'BO' / 'HS1' / 'HS1-GT.pdf').exists()
    assert config.bo_ban_do_mac_dinh('bac_ninh/viet_yen', root=tmp_path) == ('viet_yen', 'Việt Yên')   # bộ mặc định mang tên xã của địa bàn
    set_dirs = config.thu_muc_bo_ban_do('viet_yen', paths['INPUT_BAN_DO'], paths['BAN_DO_DIR'])
    assert (set_dirs['DGN'] / 'DC81.dgn').exists() and (set_dirs['JSON'] / '81.json').exists() and (paths['INPUT_DIR'] / 'README.md').exists()
    assert not (paths['BAN_DO_DIR'] / 'raw').exists() and not set_dirs['RAW'].exists()
    assert config.doc_bo_ban_do(paths['BAN_DO_DIR'])['chinh'] == 'viet_yen'                       # suy từ thư mục con có JSON
    for old in ('input', 'processed', 'output'):
        assert not (tmp_path / 'data' / old).exists(), old
    assert (tmp_path / 'data' / 'templates' / 'word' / 'm.docx').exists() and (tmp_path / 'data' / 'chuan' / 'bo_chuan.json').exists()
    assert json.loads(paths['CAU_HINH_FILE'].read_text(encoding='utf-8'))['dia_ban'] == 'bac_ninh/viet_yen'
    assert paths['DOT_DIR'].is_dir() and paths['HE_THONG_LOG_UI'].is_dir() and (paths['DIA_BAN_DIR'] / 'README.md').exists()
    assert config.liet_ke_dia_ban(tmp_path) == ['bac_ninh/viet_yen']
    assert module.plan(tmp_path, 'bac_ninh/viet_yen') == []                                    # lần hai: không có gì

    # đích đã có dữ liệu: không gộp
    (tmp_path / 'data' / 'input' / 'excel').mkdir(parents=True); (tmp_path / 'data' / 'input' / 'excel' / 'b.xlsx').write_bytes(b'y')
    with pytest.raises(SystemExit):
        module.plan(tmp_path, 'bac_ninh/viet_yen')
    assert (tmp_path / 'data' / 'input' / 'excel' / 'b.xlsx').exists()


def test_move_flat_map_layout(tmp_path):
    """Bố cục phẳng (dgn, json, raw, pid ở gốc) → bộ mặc định; ghi bo_ban_do.json; lần hai không có gì; file dùng chung giữ nguyên."""
    module = load_script('chuyen_cau_truc_du_lieu.py')
    paths = config.duong_dan(tmp_path, 't/p')
    paths['INPUT_BAN_DO'].mkdir(parents=True); (paths['INPUT_BAN_DO'] / 'DC81.dgn').write_bytes(b'd')
    (paths['BAN_DO_DIR'] / 'raw').mkdir(parents=True); (paths['BAN_DO_DIR'] / '81.json').write_text('{}'); (paths['BAN_DO_DIR'] / 'raw' / '81.raw.json').write_text('{}')
    (paths['BAN_DO_DIR'] / 'microstation.pid').write_text('1'); (paths['BAN_DO_DIR'] / 'CAP_NHAT_THUA.xlsx').write_bytes(b'x')
    flat = module.flat_map_layout(paths)
    assert [p.name for p in flat['dgn']] == ['DC81.dgn'] and [p.name for p in flat['json']] == ['81.json'] and flat['raw'] and flat['pid']
    assert module.move_flat_map_layout(paths, set_name='Xã P') == (1, 1)           # mã bộ mặc định = thư mục xã của địa bàn (t/p → p)
    set_dirs = config.thu_muc_bo_ban_do('p', paths['INPUT_BAN_DO'], paths['BAN_DO_DIR'])
    assert (set_dirs['DGN'] / 'DC81.dgn').exists() and (set_dirs['JSON'] / '81.json').exists() and (set_dirs['RAW'] / '81.raw.json').exists()
    assert (set_dirs['JSON'] / 'microstation.pid').exists() and (paths['BAN_DO_DIR'] / 'CAP_NHAT_THUA.xlsx').exists()
    cfg = config.doc_bo_ban_do(paths['BAN_DO_DIR'])
    assert cfg['chinh'] == 'p' and cfg['bo']['p']['ten'] == 'Xã P'
    assert module.flat_map_layout(paths) is None and module.move_flat_map_layout(paths) == (0, 0)
    # bộ chính: file đã ghi thì giữ; không có file → bộ đầu tiên (thư mục có tờ, theo tên) — không mã nào được ưu tiên (13/11/2026)
    set2_dirs = config.thu_muc_bo_ban_do('sau_quy_hoach', paths['INPUT_BAN_DO'], paths['BAN_DO_DIR'])
    set2_dirs['JSON'].mkdir(parents=True); (set2_dirs['JSON'] / '81.json').write_text('{}')
    cfg = config.doc_bo_ban_do(paths['BAN_DO_DIR'])
    assert cfg['chinh'] == 'p' and set(cfg['bo']) == {'p', 'sau_quy_hoach'}   # file đã ghi chinh → giữ
    (paths['BAN_DO_DIR'] / config.BAN_DO_BO_FILE).unlink()
    cfg = config.doc_bo_ban_do(paths['BAN_DO_DIR'])
    assert cfg['chinh'] == 'p' and cfg['bo']['sau_quy_hoach']['ten'] == 'sau_quy_hoach'       # tên hiển thị = tên thư mục


def test_main_summary_counts_deleted_jobs(tmp_path, monkeypatch, capsys):
    """Dòng tổng kết sau --xac-nhan đếm đúng mục xóa (loại việc 'delete' sau đợt 18 #1045, không phải 'xoa' cũ)."""
    module = load_script('chuyen_cau_truc_du_lieu.py')
    _old_tree(tmp_path)
    jobs = module.plan(tmp_path, 'bac_ninh/viet_yen')
    kept = sum(1 for kind, *_ in jobs if kind.startswith('move'))
    deleted = sum(1 for kind, *_ in jobs if kind == 'delete')
    assert deleted > 0
    monkeypatch.setattr(sys, 'argv', ['chuyen_cau_truc_du_lieu.py', '--dia-ban', 'bac_ninh/viet_yen',
                                      '--root', str(tmp_path), '--xac-nhan'])
    module.main()
    out = capsys.readouterr().out
    assert f'✅ Xong: {kept} mục giữ, {deleted} mục xóa.' in out
