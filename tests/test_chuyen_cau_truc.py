"""scripts/chuyen_cau_truc_du_lieu.py: chạy thử không đổi gì; thực hiện thì giữ input + JSON bản đồ, xóa dẫn xuất, tạo cau_hinh;
chạy lại không có gì; đích đã có dữ liệu thì dừng."""

import json

import pytest

import config
from conftest import load_script


def _cay_cu(root):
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


def test_chuyen_cau_truc_thu_va_thuc_hien(tmp_path):
    mv = load_script('chuyen_cau_truc_du_lieu.py')
    _cay_cu(tmp_path)
    dd = config.duong_dan(tmp_path, 'bac_ninh/viet_yen')
    viec = mv.ke_hoach(tmp_path, 'bac_ninh/viet_yen')
    loai = {(l, str(s.name) if s else str(d.name)) for l, s, d, _, _ in viec}
    assert ('chuyen', 'excel') in loai and ('chuyen', 'ho_so_quet') in loai and ('chuyen', 'ban_do') in loai
    assert ('chuyen_file', '81.json') in loai and ('xoa', 'raw') in loai and ('xoa', 'extracted') in loai and ('xoa', 'theo_doi') in loai
    assert ('xoa', 'output') in loai and ('tao', 'cau_hinh.json') in loai
    assert any('CỘT VÀNG' in g for l, _, _, _, g in viec if l == 'xoa')
    assert (tmp_path / 'data' / 'processed' / 'extracted' / 'b1' / 'x.pdf').exists()        # kế hoạch không đổi gì
    text = mv.bang(viec, tmp_path)
    assert 'XÓA' in text and 'GIỮ' in text and 'Tổng xóa' in text

    mv.thuc_hien(tmp_path, 'bac_ninh/viet_yen', viec)
    assert (dd['INPUT_EXCEL'] / 'a.xlsx').read_bytes() == b'x' and (dd['INPUT_HO_SO'] / 'BO' / 'HS1' / 'HS1-GT.pdf').exists()
    assert config.bo_ban_do_mac_dinh('bac_ninh/viet_yen', root=tmp_path) == ('viet_yen', 'Việt Yên')   # bộ mặc định mang tên xã của địa bàn
    tm = config.thu_muc_bo_ban_do('viet_yen', dd['INPUT_BAN_DO'], dd['BAN_DO_DIR'])
    assert (tm['DGN'] / 'DC81.dgn').exists() and (tm['JSON'] / '81.json').exists() and (dd['INPUT_DIR'] / 'README.md').exists()
    assert not (dd['BAN_DO_DIR'] / 'raw').exists() and not tm['RAW'].exists()
    assert config.doc_bo_ban_do(dd['BAN_DO_DIR'])['chinh'] == 'viet_yen'                       # suy từ thư mục con có JSON
    for cu in ('input', 'processed', 'output'):
        assert not (tmp_path / 'data' / cu).exists(), cu
    assert (tmp_path / 'data' / 'templates' / 'word' / 'm.docx').exists() and (tmp_path / 'data' / 'chuan' / 'bo_chuan.json').exists()
    assert json.loads(dd['CAU_HINH_FILE'].read_text(encoding='utf-8'))['dia_ban'] == 'bac_ninh/viet_yen'
    assert dd['DOT_DIR'].is_dir() and dd['HE_THONG_LOG_UI'].is_dir() and (dd['DIA_BAN_DIR'] / 'README.md').exists()
    assert config.liet_ke_dia_ban(tmp_path) == ['bac_ninh/viet_yen']
    assert mv.ke_hoach(tmp_path, 'bac_ninh/viet_yen') == []                                    # lần hai: không có gì

    # đích đã có dữ liệu: không gộp
    (tmp_path / 'data' / 'input' / 'excel').mkdir(parents=True); (tmp_path / 'data' / 'input' / 'excel' / 'b.xlsx').write_bytes(b'y')
    with pytest.raises(SystemExit):
        mv.ke_hoach(tmp_path, 'bac_ninh/viet_yen')
    assert (tmp_path / 'data' / 'input' / 'excel' / 'b.xlsx').exists()


def test_chuyen_bo_ban_do_phang(tmp_path):
    """Bố cục phẳng (dgn, json, raw, pid ở gốc) → bộ mặc định; ghi bo_ban_do.json; lần hai không có gì; file dùng chung giữ nguyên."""
    mv = load_script('chuyen_cau_truc_du_lieu.py')
    dd = config.duong_dan(tmp_path, 't/p')
    dd['INPUT_BAN_DO'].mkdir(parents=True); (dd['INPUT_BAN_DO'] / 'DC81.dgn').write_bytes(b'd')
    (dd['BAN_DO_DIR'] / 'raw').mkdir(parents=True); (dd['BAN_DO_DIR'] / '81.json').write_text('{}'); (dd['BAN_DO_DIR'] / 'raw' / '81.raw.json').write_text('{}')
    (dd['BAN_DO_DIR'] / 'microstation.pid').write_text('1'); (dd['BAN_DO_DIR'] / 'CAP_NHAT_THUA.xlsx').write_bytes(b'x')
    ph = mv.bo_ban_do_phang(dd)
    assert [p.name for p in ph['dgn']] == ['DC81.dgn'] and [p.name for p in ph['json']] == ['81.json'] and ph['raw'] and ph['pid']
    assert mv.chuyen_bo_ban_do_phang(dd, ten_bo='Xã P') == (1, 1)           # mã bộ mặc định = thư mục xã của địa bàn (t/p → p)
    tm = config.thu_muc_bo_ban_do('p', dd['INPUT_BAN_DO'], dd['BAN_DO_DIR'])
    assert (tm['DGN'] / 'DC81.dgn').exists() and (tm['JSON'] / '81.json').exists() and (tm['RAW'] / '81.raw.json').exists()
    assert (tm['JSON'] / 'microstation.pid').exists() and (dd['BAN_DO_DIR'] / 'CAP_NHAT_THUA.xlsx').exists()
    cfg = config.doc_bo_ban_do(dd['BAN_DO_DIR'])
    assert cfg['chinh'] == 'p' and cfg['bo']['p']['ten'] == 'Xã P'
    assert mv.bo_ban_do_phang(dd) is None and mv.chuyen_bo_ban_do_phang(dd) == (0, 0)
    # bộ chính: file đã ghi thì giữ; không có file → bộ đầu tiên (thư mục có tờ, theo tên) — không mã nào được ưu tiên (13/11/2026)
    tm2 = config.thu_muc_bo_ban_do('sau_quy_hoach', dd['INPUT_BAN_DO'], dd['BAN_DO_DIR'])
    tm2['JSON'].mkdir(parents=True); (tm2['JSON'] / '81.json').write_text('{}')
    cfg = config.doc_bo_ban_do(dd['BAN_DO_DIR'])
    assert cfg['chinh'] == 'p' and set(cfg['bo']) == {'p', 'sau_quy_hoach'}   # file đã ghi chinh → giữ
    (dd['BAN_DO_DIR'] / config.BAN_DO_BO_FILE).unlink()
    cfg = config.doc_bo_ban_do(dd['BAN_DO_DIR'])
    assert cfg['chinh'] == 'p' and cfg['bo']['sau_quy_hoach']['ten'] == 'sau_quy_hoach'       # tên hiển thị = tên thư mục
