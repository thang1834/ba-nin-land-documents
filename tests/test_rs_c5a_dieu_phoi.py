"""Rà soát C5a — điều phối nhiều máy trên kho (chép từ test của hunter T3b, mốc 6e7ed15): --ghi-de xen vào máy --tham-gia đang ngủ
giữa hai vòng (T3-201, T3-201b), Kho nhớ ID thư mục sau khi máy khác dời cây (T3-202, T3-202b), dấu thua bị kho nhận sở hữu trước
khi bỏ vào thùng rác (T3-205); control tổng hợp làm nốt khi khóa hết hạn (test_t3_207_control). Drive giả + Sheets giả, không mạng.

Khác bản hunter (ghi trong docstring từng hàm): T3-201 chấp nhận máy A DỪNG với KhoLoi rõ ràng (docstring hunter đã cho phép 'hoặc A
dừng với lỗi rõ'); T3-202/T3-202b cho đồng hồ của Kho chạy quá hạn nhớ ID thư mục (kho.NHO_THU_MUC) trước lần đọc lại — kết nối sống
lâu (giao diện, trang Rà soát) đọc lại sau vài phút, không phải cùng một phần nghìn giây với lúc máy khác dời."""

import functools
import json
import sys
import time

import pytest

from conftest import ROOT
from kho import dieu_phoi, dinh_danh as dd, khoa, so_huu
from kho import kho as kho_mod
from kho.bang import BangRef
from kho.loi import KhoKhongCoQuyen, KhoLoi
from ocr import ingest, review
from test_dieu_phoi import DB, KHO, P, PH, _im, _tiep_nhan, b4, kg, ocr_gia  # noqa: F401 — fixture kg, b4 dùng lại

sys.path.insert(0, str(ROOT / 'ui'))
from core import ra_soat  # noqa: E402

LUC = '20261029_120000'


def qua_han_nho_thu_muc(monkeypatch):
    """Đồng hồ của Kho chạy quá hạn nhớ ID thư mục: kết nối sống lâu đọc lại sau vài phút."""
    monkeypatch.setattr(kho_mod, '_dong_ho', lambda: time.monotonic() + getattr(kho_mod, 'NHO_THU_MUC', 0) + 1, raising=False)


def _tiep_nhan_lai(kg, mas, noi_dung='v2'):
    """Máy C: Bước 4 --ghi-de trên kho (dieu_phoi.chuyen_ket_qua_cu) rồi tiếp nhận lại phiên với PDF MỚI
    → (Kho C, Bang C, thư mục _cu_ trên kho, [tên đã dời], BangRef bảng rà soát mới)."""
    k_c, b_c = kg.mo('MAY_C')
    cu_dir, da = dieu_phoi.chuyen_ket_qua_cu(k_c, PH, luc=LUC)
    entries = [ingest.ManifestEntry(ten_file=f'{ma}-GCN.pdf', duong_dan=f'{ma}/{ma}-GCN.pdf', ma_ho_so=ma, loai='GCN', trang_thai='ok',
                                    so_trang=1) for ma in mas]
    for ma in mas:
        k_c.ghi_bytes(f'{PH.goc}/ho_so/{ma}/{ma}-GCN.pdf', f'%PDF {noi_dung} {ma}'.encode())
    k_c.ghi_bytes(f'{PH.goc}/manifest.json', json.dumps({'dot': P, 'moi_truong': {'tesseract': ''},
                                                        'files': ingest.manifest_to_dicts(entries)}).encode())
    t = k_c.tao_sheet(f'{PH.goc}/ra_soat.xlsx')
    review.tao_ra_soat_sheets(b_c, t.id, [], [], {ma: (1, 0) for ma in mas})
    return k_c, b_c, cu_dir, da, BangRef(t.id, review.SHEET)


def _a_ngu_roi_c_ghi_de(kg, tmp_path):
    """Tình huống chung của T3-201: máy A --tham-gia (cho_xong) làm HS01; HS02 đang có máy B giữ khóa → A ngủ 30 s giữa hai vòng
    (không giữ khóa nào). Trong lúc A ngủ: máy B treo (khóa hết hạn), máy C chạy --ghi-de (chuyen_ket_qua_cu không thấy khóa _hs_
    nào → chấp nhận) rồi tiếp nhận lại phiên với PDF mới. A tỉnh và chạy tiếp. → (Kho A, Bang A, ref bảng cũ, kết quả của C,
    Counter của A hoặc KhoLoi A dừng)."""
    mas = ['HS01', 'HS02']
    k_a, b_a = _tiep_nhan(kg, mas)
    _, _, groups = dieu_phoi.doc_manifest(k_a, PH)
    ref_cu = dieu_phoi.bang_ra_soat(k_a, PH)
    k_b, _ = kg.mo('MAY_B')
    assert khoa.gianh_khoa(k_b, PH.khoa_hs('HS02'), cho=0) is not None          # máy B đang OCR HS02
    xen = {}

    def ngu(giay):                                                              # A ngủ giữa hai vòng nhận việc
        if xen:
            return
        xen['ngu'] = giay
        kg.mc.tien_gio(khoa.TTL + 1)                                            # B treo: khóa hồ sơ hết hạn
        xen['c'] = _tiep_nhan_lai(kg, mas)                                      # C: --ghi-de + tiếp nhận lại
    noi_lam = tmp_path / 'A'
    try:
        dem = dieu_phoi.vong_nhan_viec([(k_a, b_a)], PH, groups, ocr_gia(noi_lam), noi_lam, cho_xong=True, in_ra=_im, ngu=ngu)
    except KhoLoi as e:                                                         # A dừng với lỗi rõ thay vì ghi vào kết quả cũ
        dem = e
    assert xen['ngu'] == 30 and xen['c'][3]                 # tiền đề: A có ngủ; --ghi-de của C KHÔNG bị từ chối (không còn khóa _hs_)
    return k_a, b_a, ref_cu, xen['c'], dem


def test_t3_201_tham_gia_ngu_giua_hai_vong_khong_ghi_vao_ket_qua_cu_da_doi(kg, tmp_path):
    """T3-201. Máy --tham-gia ngủ giữa hai vòng (không giữ khóa) trong lúc máy khác --ghi-de rồi tiếp nhận lại phiên.
    ĐÚNG mong đợi: khi tỉnh, máy A không thêm dòng vào bảng rà soát CŨ (đã dời vào _cu_/, đổi tên '(cũ …)') và không ghi dấu / ảnh vào
    _cu_/ho_so/; kết quả HS02 (nếu làm) phải nằm ở ho_so/ và bảng rà soát MỚI của phiên — hoặc A dừng với lỗi rõ (KhoLoi nêu phiên
    vừa được tiếp nhận lại)."""
    k_a, b_a, ref_cu, (k_c, b_c, cu_dir, da, ref_moi), dem = _a_ngu_roi_c_ghi_de(kg, tmp_path)
    k_moi, _ = kg.mo('MAY_C')                                                   # kết nối mới, không nhớ gì: sự thật trên kho
    ids_cu = sorted(r['_id'] for r in review.doc_ra_soat_sheets(b_a, ref_cu))
    ids_moi = sorted(r['_id'] for r in review.doc_ra_soat_sheets(b_c, ref_moi))
    dau_cu = k_moi.thong_tin(f'{cu_dir}/ho_so/HS02/{dieu_phoi.DAU}')
    dau_moi = k_moi.thong_tin(PH.dau('HS02'))
    assert ids_cu == ['HS01#1', 'HS01#2'] and dau_cu is None, (
        f'máy A ghi vào kết quả CŨ đã dời: bảng cũ có {ids_cu}, dấu HS02 trong {cu_dir}/ho_so: {dau_cu is not None}; '
        f'bảng mới {ids_moi}, dấu HS02 của phiên mới: {dau_moi is not None}; A đếm {dem!r}')
    if isinstance(dem, KhoLoi):
        assert 'tiếp nhận lại' in str(dem), dem


def test_t3_201b_tham_gia_tu_tong_hop_phien_moi_bang_ket_qua_cu(kg, b4, tmp_path):
    """T3-201b (hệ quả T3-201 + T3-202): sau vòng nhận việc, máy --tham-gia xong cuối tự tổng hợp (4_ocr_processor.nhan_viec_tren_kho)
    với cùng đối tượng Kho. ĐÚNG mong đợi: phiên vừa tiếp nhận lại chưa có hồ sơ nào OCR → tong_hop từ chối 'Còn 2/2 hồ sơ chưa OCR xong',
    không ghi tong_ket.json, không thêm dòng (kết quả OCR của phiên cũ) vào bảng rà soát mới."""
    k_a, b_a, ref_cu, (k_c, b_c, cu_dir, da, ref_moi), dem = _a_ngu_roi_c_ghi_de(kg, tmp_path)
    k_moi, _ = kg.mo('MAY_C')
    assert not dieu_phoi.cac_dau(k_moi, PH, dieu_phoi.doc_manifest(k_moi, PH)[2])   # tiền đề: phiên mới chưa có dấu nào
    try:
        kq = dieu_phoi.tong_hop(k_a, b_a, PH, functools.partial(b4.tong_ket, P), in_ra=_im)
    except KhoLoi as e:
        assert 'chưa OCR xong' in str(e)
        return
    tk = k_moi.thong_tin(f'{PH.goc}/tong_ket.json')
    ids_moi = sorted(r['_id'] for r in review.doc_ra_soat_sheets(b_c, ref_moi))
    pytest.fail(f'tong_hop không từ chối: xong={kq["xong"]}/{kq["ho_so"]}, thieu={kq["thieu"]}; tong_ket.json ghi vào phiên mới: '
                f'{tk is not None}; bảng rà soát MỚI nhận {ids_moi} (dòng OCR của phiên CŨ trong {cu_dir})')


def test_t3_202_kho_nho_id_thu_muc_sau_khi_may_khac_di_chuyen(kg, monkeypatch):
    """T3-202: Kho._thu_muc nhớ ID thư mục vô hạn (_quen chỉ chạy trong đối tượng tự dời). Máy C dời ho_so/ vào _cu_/ rồi tiếp nhận lại
    (file mới cùng đường dẫn); kết nối sống lâu của máy A đọc lại đường dẫn đó sau hạn nhớ ID thư mục.
    ĐÚNG mong đợi: thong_tin / doc_bytes / liet_ke trả file HIỆN TẠI trên kho (ID mới, nội dung mới), không phải file trong thư mục đã dời."""
    k_a, _ = _tiep_nhan(kg, ['HS01'])
    pdf = f'{PH.goc}/ho_so/HS01/HS01-GCN.pdf'
    assert [dd.ten(x.duong_dan) for x in k_a.liet_ke(f'{PH.goc}/ho_so/HS01')] == ['HS01-GCN.pdf']     # A đã liệt kê: nhớ ID thư mục
    k_c, _ = kg.mo('MAY_C')
    k_c.di_chuyen(f'{PH.goc}/ho_so', f'{PH.goc}/_cu_{LUC}/ho_so')
    moi = k_c.ghi_bytes(pdf, b'%PDF v2 HS01')
    qua_han_nho_thu_muc(monkeypatch)
    t = k_a.thong_tin(pdf)
    ds = [x.id for x in k_a.liet_ke(f'{PH.goc}/ho_so/HS01')]
    assert t is not None and t.id == moi.id and k_a.doc_bytes(pdf) == b'%PDF v2 HS01' and ds == [moi.id], (
        f'A trả về file cũ đã dời: id {t.id if t else None} (mới {moi.id}), nội dung {k_a.doc_bytes(pdf)!r}; '
        f'liet_ke(ho_so/HS01) của A: {ds}')


def test_t3_202_quen_thu_muc_bat_kiem_lai_ngay(kg):
    """T3-202 (lối gọi tường minh): Kho.quen_thu_muc(p) — bên gọi biết máy khác có thể vừa dời cây (giao diện bấm Làm mới, --tham-gia
    sau mỗi vòng, tổng hợp) — bắt kiểm lại ID thư mục đã nhớ dưới p ngay lần dùng sau, không chờ hết hạn nhớ."""
    k_a, _ = _tiep_nhan(kg, ['HS01'])
    pdf = f'{PH.goc}/ho_so/HS01/HS01-GCN.pdf'
    assert k_a.thong_tin(pdf) is not None
    k_c, _ = kg.mo('MAY_C')
    k_c.di_chuyen(f'{PH.goc}/ho_so', f'{PH.goc}/_cu_{LUC}/ho_so')
    moi = k_c.ghi_bytes(pdf, b'%PDF v2 HS01')
    k_a.quen_thu_muc(PH.goc)
    assert k_a.thong_tin(pdf).id == moi.id and k_a.doc_bytes(pdf) == b'%PDF v2 HS01'


def test_t3_202b_trang_ra_soat_kho_hien_anh_json_cu_sau_ghi_de(kg, tmp_path, monkeypatch):
    """T3-202b: ui/core/ra_soat.trang_kho dùng kết nối cache_resource 30 phút (một đối tượng Kho cho cả trang). Sau khi phiên bị
    --ghi-de + tiếp nhận lại (PDF mới, chưa OCR) và người rà soát quay lại hồ sơ (sau hạn nhớ ID thư mục), ĐÚNG mong đợi: hồ sơ mới
    chưa có ảnh trang / JSON → ([], None); không hiện ảnh và JSON của kết quả CŨ (trong _cu_/) cạnh dòng rà soát mới."""
    k_a, b_a = _tiep_nhan(kg, ['HS01'])
    _, _, groups = dieu_phoi.doc_manifest(k_a, PH)
    ref = dieu_phoi.bang_ra_soat(k_a, PH)
    assert dieu_phoi.lam_mot_ho_so(k_a, b_a, PH, ref, 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im) == 'xong'
    trang, jtep = ra_soat.trang_kho(k_a, DB, P, 'HS01', 'HS01-GCN.pdf', '')
    assert [x['label'] for x in trang] == ['GCN 1/1'] and jtep is not None       # trang Rà soát đã xem hồ sơ: nhớ ID thư mục
    _tiep_nhan_lai(kg, ['HS01'])
    qua_han_nho_thu_muc(monkeypatch)
    kq = ra_soat.trang_kho(k_a, DB, P, 'HS01', 'HS01-GCN.pdf', '')
    assert kq == ([], None), f'trang Rà soát hiện ảnh/JSON cũ: {[x["tep"].duong_dan for x in kq[0]]}, JSON {kq[1].duong_dan if kq[1] else None}'


def test_t3_205_dau_thua_bi_kho_nhan_so_huu_truoc_khi_bo_vao_thung_rac(kg, tmp_path):
    """T3-205: so_huu.de_nghi_cua_toi đề nghị chuyển MỌI file app tạo mà Gmail còn sở hữu — kể cả dấu _xong.json mà job khác cùng Gmail
    đang ghi. Dấu của A thua (B có dấu sớm hơn, chỉ mục chậm nên A không thấy lúc tạo); kho nhận sở hữu dấu đó trong lúc A chờ chỉ mục.
    ĐÚNG mong đợi: ghi_dau trả None ('thua'), không ném KhoKhongCoQuyen (vong_nhan_viec sẽ đếm hồ sơ này là 'loi', mã thoát 1)."""
    k_a, _ = _tiep_nhan(kg, ['HS01'])
    k_b, _ = kg.mo('MAY_B')
    assert k_a.thong_tin(PH.thu_muc('HS01')) is not None                        # A nhớ ID thư mục hồ sơ (như trong lam_mot_ho_so)
    kg.mc.tre_chi_muc = True                                                    # tìm kiếm Drive chậm: dấu vừa tạo chưa hiện
    k_b.ghi_bytes(PH.dau('HS01'), dieu_phoi._json({'ma_ho_so': 'HS01', 'may': 'MAY_B', 'hoan_tat': False}), neu_phien_ban='moi')
    xen = {}

    def hook(_giay):                                                            # A đang chờ chỉ mục sau khi tạo dấu của mình
        kg.mc.lap_chi_muc()
        k_a2, _ = kg.mo('MAY_A')                                                # job khác cùng Gmail của A vừa kết thúc (_ket_thuc)
        xen['de_nghi'] = so_huu.de_nghi_cua_toi(k_a2).xong
        xen['nhan'] = so_huu.nhan_so_huu(kg.mc.ket_noi(KHO), KHO).xong         # việc nền máy quản trị nhận sở hữu
    dau_a = {'ma_ho_so': 'HS01', 'may': 'MAY_A', 'hoan_tat': False}
    try:
        kq = dieu_phoi.ghi_dau(k_a, PH, 'HS01', dau_a, cho=1, ngu=hook)
    except KhoKhongCoQuyen as e:
        dau = [f for f in kg.mc.files.values() if f['name'] == dieu_phoi.DAU and not f['trashed']]
        pytest.fail(f'ghi_dau ném {type(e).__name__} thay vì trả None (thua): {e} — job khác đã đề nghị {len(xen["de_nghi"])} file, kho nhận '
                    f'{len(xen["nhan"])}; còn {len(dau)} dấu _xong.json sống trong ho_so/HS01 (chủ: {sorted(f["owner"] for f in dau)})')
    assert kq is None


def test_t3_207_control_tong_hop_cho_khoa_song_roi_lam_not_khi_het_han(kg, b4, tmp_path, monkeypatch):
    """Control (T3-201, T3-205): dấu chưa hoan_tat của máy A (treo sau khi ghi dấu) + khóa hồ sơ còn sống → tong_hop chờ từng lượt; khóa
    hết hạn → làm nốt: dời file từ _tam vào ho_so/, thêm đúng số dòng, đánh dấu hoan_tat — không trộn, không mất."""
    k, b = _tiep_nhan(kg, ['HS01'])
    _, _, groups = dieu_phoi.doc_manifest(k, PH)
    ref = dieu_phoi.bang_ra_soat(k, PH)
    goc = dieu_phoi._dat_ket_qua

    def treo(*_a, **_kw):
        raise RuntimeError('máy treo')
    monkeypatch.setattr(dieu_phoi, '_dat_ket_qua', treo)                        # A treo sau khi ghi dấu, trước khi dời file
    with pytest.raises(RuntimeError):
        dieu_phoi.lam_mot_ho_so(k, b, PH, ref, 'HS01', groups['HS01'], ocr_gia(tmp_path / 'A'), tmp_path / 'A', in_ra=_im)
    monkeypatch.setattr(dieu_phoi, '_dat_ket_qua', goc)
    assert not json.loads(k.doc_bytes(PH.dau('HS01')))['hoan_tat'] and len(k.liet_ke(f'{PH.goc}/_tam')) == 1
    k_b, b_b = kg.mo('MAY_B')
    assert khoa.gianh_khoa(k_b, PH.khoa_hs('HS01'), cho=0) is not None          # khóa hồ sơ còn sống (máy đang hoàn tất / treo giữ khóa)
    ngu = []

    def het_han(giay):
        ngu.append(giay)
        if len(ngu) == 2:
            kg.mc.tien_gio(khoa.TTL + 1)                                        # không ai gia hạn: khóa hết hạn
    kq = dieu_phoi.tong_hop(k_b, b_b, PH, functools.partial(b4.tong_ket, P), in_ra=_im, so_lan_cho=6, ngu=het_han)
    assert ngu == [dieu_phoi.NGHI_HOAN_TAT] * 2                                 # chờ đúng tới khi khóa hết hạn, không chờ hết 6 lượt
    assert kq['xong'] == 1 and not kq['thieu'] and kq['dong_them'] == 2 and not kq['mo_coi'] and not kq['trung_id']
    d = json.loads(k.doc_bytes(PH.dau('HS01')))
    assert d['hoan_tat'] and d['hoan_tat_may'] == 'MAY_B' and d['may'] == 'MAY_A'
    assert {dd.ten(x.duong_dan) for x in k.liet_ke(PH.thu_muc('HS01'))} >= {'HS01.json', 'HS01-GCN_p1.png', dieu_phoi.TK}
    assert sorted(r['_id'] for r in review.doc_ra_soat_sheets(b, ref)) == ['HS01#1', 'HS01#2']
    assert json.loads(k.doc_bytes(f'{PH.goc}/tong_ket.json'))['nhieu_may'] == {'theo_may': {'MAY_A': 1}, 'thieu': []}
