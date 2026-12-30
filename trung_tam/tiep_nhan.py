"""Tiếp nhận hồ sơ quét trên máy chủ trung tâm (GĐ6) — thay vùng chờ tiep_nhan/<ngày>/ của máy chủ tiếp nhận 8510 (scripts/may_chu/).
Điện thoại Bá Nin Quét và app ở bất cứ đâu gửi hồ sơ GCN / GT vào đây, không cần máy quản trị bật.

Một bộ quy tắc với máy chủ 8510 (không viết lại): chuẩn hóa ảnh + lời nhắc chất lượng (may_chu/anh.py: normalize_image, score_image), mã dùng
được làm thư mục (ocr/ingest.code_from_folder), phần còn thiếu theo số trang (may_chu/kho_tam.thieu), kiểm lô ba mức (may_chu/batch_check.py),
ghép PDF lúc chuyển (ocr/ingest.merge_pdf), khóa so mã (config.dossier_code_key). JSON một hồ sơ (`ra_ho_so`) cùng tên trường với
`GET /api/ho-so/{id}` của 8510 (`id`, `thon`, `ma`, `can_kiem`, `trang_thai`, `ten_trang_thai`, `rev`, `open_again`, `thieu`, `trang`…) để
hàng gửi của Bá Nin Quét (BaNinSync) dùng nguyên được — `rev` là `phien_ban` của bản ghi.

Trạng thái: dang_chup → (Hoàn tất) cho_chuyen → (Chuyển) da_chuyen | trung | loi_chuyen; hủy được khi chưa chuyển. Sửa mã / đổi thôn đưa
hồ sơ trung / lỗi chuyển về cho_chuyen. Bỏ bước Hoàn tất (20/11/2026, người dùng: "chụp xong kiểm tra không vấn đề là xong rồi"): hồ sơ
đang chụp cũng được kiểm lô và chuyển như hồ sơ chờ chuyển, trừ hồ sơ vừa nhận trang trong YEN_GIAY (dang_nhan — điện thoại có thể còn
gửi tiếp); điện thoại gửi / xóa trang hồ sơ đã chuyển thì tự Thu hồi (OCR lại ở lần Chuyển sau). Lệnh Hoàn tất giữ cho app cũ. Chuyển = ghép "<Mã> - GCN.pdf", "<Mã> - GT.pdf" vào kho tệp rồi xếp một việc OCR mỗi thôn cho máy
thợ (GĐ5) — máy thợ tải hai PDF về dau_vao/ho_so_quet/<thôn>/<Mã>/ và chạy Bước 4 như hồ sơ quét thường."""

import hashlib
import io
import json
import logging
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import cap_dia_ban, dong_bo, khoa_chung, lich_su, nhat_ky, viec
from trung_tam import mo_hinh as M
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DA_CO, DU_LIEU_SAI, KHONG_CO, KHONG_DU_QUYEN, LoiApi

GOC_DU_AN = Path(__file__).resolve().parent.parent
GIO_VN = timezone(timedelta(hours=7))            # ngày nhận / giờ hiện trên trang theo giờ Việt Nam, không theo múi giờ máy chủ
DOI_TUONG = 'tn_ho_so'
LOAI_VIEC_OCR = 'ocr'                            # việc OCR cho máy thợ (GĐ5) — tham_so: nguon, loai_ho_so, thon, ho_so [{id, ma, tep}];
                                                 # khoa_trung 'ocr:<mã phiên>' (khoa_ocr)
LOAI_VIEC_BIA = 'doc_bia'                        # đọc mã từ bìa — máy làm việc của máy chủ (hen_doc_bia / lam_doc_bia); tham_so: ho_so_id
LOAI_VIEC_GT = 'do_gt'                           # dò thẻ trang GT (viec.nen_qua_hang — hen_gt / lam_do_gt); tham_so: ho_so_id, trang_id
LOAI_VIEC_XOA_ANH = 'xoa_anh'                    # xóa tệp ảnh đã dọn khỏi đĩa (viec.nen_qua_hang — hen_xoa_anh / lam_xoa_anh); tham_so: sha256
TEN_TRANG_THAI = {'dang_chup': 'Đang chụp', 'cho_chuyen': 'Chờ chuyển', 'trung': 'Trùng mã', 'loi_chuyen': 'Lỗi chuyển',
                  'da_chuyen': 'Đã chuyển', 'huy': 'Đã hủy'}
CHO = ('cho_chuyen', 'trung', 'loi_chuyen')      # đã Hoàn tất, chưa chuyển
XONG = ('da_chuyen', 'huy')
YEN_GIAY = 120                                   # hồ sơ đang chụp không nhận trang mới chừng này giây: coi như chụp xong, chuyển được
THU_MUC_LAM_RO = '.lam_ro_gt'                    # bản làm rõ trang GT trong kho tệp (_duong_lam_ro) — tên chấm: kho_drive.tep_tren_dia bỏ qua
LECH_THE = 0.08                                  # ảnh (đã nắn) lệch tỉ lệ thẻ 85,6 : 54 dưới 8 %: là tấm thẻ đã cắt (_la_the)
LECH_THE_GOC = 0.25                              # trang GT có góc, ảnh nắn lệch tỉ lệ thẻ dưới 25 %: thẻ bị kéo giãn — đưa về tỉ lệ thẻ (_the_bgr)


def loi():
    """→ (config, ingest, anh, kho_tam, batch_check) của scripts/ — mã dùng chung với máy chủ tiếp nhận 8510."""
    duong = str(GOC_DU_AN / 'scripts')
    if duong not in sys.path:
        sys.path.insert(0, duong)
    import config
    from may_chu import anh, kho_tam, kiem_lo
    from ocr import ingest
    return config, ingest, anh, kho_tam, kiem_lo


def mod(ten):
    """Một mô-đun may_chu/<ten> của scripts/ (nan, code_suggestion, tripod…) — nạp sys.path qua loi()."""
    import importlib
    loi()
    return importlib.import_module(f'may_chu.{ten}')


def anh_rust():
    """scripts/anh_rust.py: BANIN_ANH_RUST chọn bản Python / Rust cho dò góc, nắn, chiều thẻ, làm rõ thẻ (tắt: gọi thẳng bản Python)."""
    loi()
    import anh_rust as m
    return m


def hom_nay():
    return datetime.now(GIO_VN).date()


def _gio(luc):
    return luc.astimezone(GIO_VN).strftime('%H:%M') if luc else ''


# ------------------------------------------------------------------------------------------------------------ đọc / JSON
def ra_trang(t):
    """goc: góc nắn theo ảnh gốc (như lưu); goc_hien: cùng góc theo ảnh đang hiện (đã xoay) — khung Chỉnh 4 góc vẽ lại để chỉnh tiếp."""
    goc_hien = mod('nan').change_frame(t.goc, t.xoay, draw_root=False) if t.goc else None
    return {'id': t.id, 'loai': t.loai, 'stt': t.stt, 'rong': t.rong, 'cao': t.cao, 'xoay': t.xoay, 'goc': t.goc, 'goc_hien': goc_hien,
            'canh_bao': list(t.canh_bao or [])}


def dict_kiem(h, trang):
    """Hồ sơ ở dạng ho_so.json mà may_chu/batch_check.py + kho_tam.thieu đọc."""
    return {'id': h.id, 'ma': h.ma or '', 'trang_thai': h.trang_thai, 'can_kiem': h.can_kiem, 'ly_do_kiem': h.ly_do_kiem,
            'thon': h.thon, 'tao_luc': h.tao_luc.astimezone(GIO_VN).isoformat() if h.tao_luc else '', 'chuyen': h.chuyen or {},
            'trang': [{'loai': t.loai, 'stt': t.stt, 'canh_bao': list(t.canh_bao or [])} for t in trang]}


def thay_duoc(ai, h, nguoi=None):
    """Người dùng thấy / sửa được hồ sơ này không (sau kiem_quyen của địa bàn). 24/11/2026 (người dùng: "Cùng địa bàn xem và sửa hồ sơ
    của nhau ở tiếp nhận và nhập đơn, không xoá"): mọi người có quyền ở địa bàn thấy / sửa mọi hồ sơ của địa bàn (trước đó chỉ hồ sơ
    CHÍNH MÌNH gửi — 19/11/2026); `nguoi` (id) lọc hồ sơ của một người. Hủy / Thu hồi / Dọn ảnh vẫn chỉ người gửi + quản trị viên
    (xoa_duoc). Phiên điện thoại ghép bằng mã (ai.chi_dien_thoai, BM-5 — 28/11/2026): chỉ hồ sơ của chính mình hoặc hồ sơ hôm nay (đủ cho
    Chụp bổ sung, Dùng GT của hồ sơ khác — cùng ngày) — điện thoại bị lấy mất không tải được ảnh GCN / GT của cả địa bàn mọi ngày."""
    if getattr(ai, 'chi_dien_thoai', False) and h.nguoi_dung_id != ai.nguoi.id and h.ngay != hom_nay():
        return False
    return nguoi is None or h.nguoi_dung_id == nguoi


def loc_nguoi(cau, ai, nguoi=None):
    """thay_duoc dưới dạng điều kiện của câu truy vấn TnHoSo (cột Theo ngày, Tìm theo mã)."""
    return cau.where(M.TnHoSo.nguoi_dung_id == nguoi) if nguoi is not None else cau


def xoa_duoc(ai, h):
    """Hủy / Thu hồi / Dọn ảnh hồ sơ này được không: chỉ người gửi (nguoi_dung_id) và quản trị viên (24/11/2026 — người cùng địa bàn
    sửa được hồ sơ của nhau nhưng không xóa)."""
    return ai.la_admin or h.nguoi_dung_id == ai.nguoi.id


def kiem_xoa(ai, h, viec):
    """xoa_duoc, không thì 403 khong_du_quyen."""
    if not xoa_duoc(ai, h):
        raise LoiApi(403, KHONG_DU_QUYEN, f'Chỉ người gửi hồ sơ này hoặc quản trị viên mới {viec} được.')


def ra_ho_so(h, trang, ai=None, kiem=None):
    """JSON một hồ sơ — cùng trường với GET /api/ho-so/{id} của 8510, thêm phần trang Tiếp nhận cần."""
    _, _, _, KT, KL = loi()
    so = {l: sum(1 for t in trang if t.loai == l) for l in M.LOAI_TRANG}
    kq = {'id': h.id, 'dia_ban_id': h.dia_ban_id, 'ngay': h.ngay.isoformat(), 'thon': h.thon, 'ma': h.ma, 'ma_goi_y': h.ma_goi_y,
          'ma_ung_vien': list(h.ma_ung_vien or []), 'bia_rev': h.bia_rev,
          'can_kiem': h.can_kiem, 'ly_do_kiem': h.ly_do_kiem, 'ma_nguon': h.ma_nguon, 'trang_thai': h.trang_thai,
          'ten_trang_thai': TEN_TRANG_THAI.get(h.trang_thai, h.trang_thai), 'rev': h.phien_ban, 'phien_ban': h.phien_ban,
          'mo_lai': h.open_again, 'thieu': KT.thieu(dict_kiem(h, trang)), 'so_trang': so, 'gt_chep_tu': h.gt_chep_tu,
          'trang': [ra_trang(t) for t in trang], 'thiet_bi': {'ten': h.ten_thiet_bi}, 'gio': _gio(h.tao_luc),
          'tao_luc': h.tao_luc.isoformat() if h.tao_luc else None, 'chuyen': h.chuyen}
    if ai is not None:
        kq['cua_toi'] = h.nguoi_dung_id == ai.nguoi.id
        kq['xoa_duoc'] = xoa_duoc(ai, h)               # nút Hủy / Thu hồi của trang Tiếp nhận (24/11/2026)
    if kiem is not None:
        kq['kiem'] = [{'muc': m, 'cau': c} for m, c in kiem]
        kq['muc'] = KL.muc(kiem)
    return kq


def cac_trang(phien, ho_so_ids):
    """{id hồ sơ: [trang theo loại GCN trước, stt]}"""
    out = {i: [] for i in ho_so_ids}
    if not ho_so_ids:
        return out
    for t in phien.execute(select(M.TnTrang).where(M.TnTrang.ho_so_id.in_(list(ho_so_ids)))
                           .order_by(M.TnTrang.ho_so_id, M.TnTrang.loai, M.TnTrang.stt)).scalars():
        out[t.ho_so_id].append(t)          # 'GCN' < 'GT' theo chữ: GCN trước
    return out


def doc(phien, id_, khoa=False):
    cau = select(M.TnHoSo).where(M.TnHoSo.id == id_)
    # khoa: populate_existing để đối tượng đã nạp ở lần doc() trước (kiểm quyền) được làm mới theo hàng vừa khóa —
    # không thì kiem_rev so với phien_ban cũ trong identity map, hai người cùng rev đều qua (Kiểm #709; bản Rust trả 409 đúng).
    h = phien.execute(cau.with_for_update() if khoa else cau,
                      execution_options={'populate_existing': True} if khoa else {}).scalar()
    if h is None:
        raise LoiApi(404, KHONG_CO, 'Không có hồ sơ tiếp nhận này (có thể đã bị xóa).')
    return h


def dang_nhan(h, trang, bay_gio=None):
    """Hồ sơ đang chụp vừa nhận trang (hoặc vừa tạo, chưa có trang) trong YEN_GIAY — điện thoại có thể còn gửi tiếp, chưa chuyển."""
    if h.trang_thai != 'dang_chup':
        return False
    moc = max([t.tao_luc for t in trang if t.tao_luc] + ([h.tao_luc] if h.tao_luc else []), default=None)
    return moc is not None and (bay_gio or datetime.now(timezone.utc)) - moc < timedelta(seconds=YEN_GIAY)


def chua_chuyen(h):
    """Hồ sơ kiểm lô / chuyển được: đã Hoàn tất chưa chuyển, hoặc đang chụp (bỏ bước Hoàn tất 20/11/2026)."""
    return h.trang_thai == 'dang_chup' or h.trang_thai in CHO


def kiem_ngay(cac, trang_cua):
    """{id: [(mức, câu)]} của batch_check cho các hồ sơ của MỘT ngày (hồ sơ chưa chuyển). Hồ sơ đang chụp kiểm như đã Hoàn tất (chưa có mã
    thì cần kiểm, như complete)."""
    _, _, _, _, KL = loi()
    ds = []
    for h in cac:
        d = dict_kiem(h, trang_cua[h.id])
        if h.trang_thai == 'dang_chup':
            d['trang_thai'], d['can_kiem'] = 'cho_chuyen', h.can_kiem or not h.ma
        ds.append(d)
    return KL.batch_check(ds)


def ho_so_ngay(phien, dia_ban_id, ngay):
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == dia_ban_id, M.TnHoSo.ngay == ngay)
                        .order_by(M.TnHoSo.id)).scalars().all()
    return cac, cac_trang(phien, [h.id for h in cac])


THU_TU_DS = {'loi': 0, 'kiem': 1, 'canh_bao': 2, '': 3}
THU_TU_TT = {'cho_chuyen': 0, 'trung': 0, 'loi_chuyen': 0, 'dang_chup': 1, 'da_chuyen': 2, 'huy': 3}


def sap_xep(ds):
    """Thứ tự cột hồ sơ như tiep_nhan.ho_so_ngay: cần kiểm / lỗi trước, rồi chờ chuyển, đang chụp, đã chuyển, hủy; cùng nhóm thì mới trước."""
    return sorted(ds, key=lambda x: (THU_TU_TT.get(x['trang_thai'], 9), THU_TU_DS.get(x.get('muc', ''), 3), -x['id']))


# ------------------------------------------------------------------------------------------------------------ ghi
def _sua(h):
    h.phien_ban, h.sua_luc = h.phien_ban + 1, func.now()


def kiem_rev(h, rev, ra_json):
    if rev is not None and rev != h.phien_ban:
        raise LoiApi(409, 'du_lieu_doi', 'Hồ sơ vừa được sửa ở nơi khác — đã tải bản mới, làm lại thao tác.', hien_tai=ra_json(h))


def phat(phien, loai, h):
    dong_bo.phat(phien, loai, DOI_TUONG, h.id, h.dia_ban_id,
                 {'ngay': h.ngay.isoformat(), 'trang_thai': h.trang_thai, 'phien_ban': h.phien_ban})


def cau_thon_la(phien, dia_ban_id, thon):
    """'Thôn "X" không có trong danh sách thôn của địa bàn.' — phường: TDP (cap_dia_ban, 28/11/2026)."""
    cfg, cap = cap_dia_ban._config(), cap_dia_ban.cap_xa_id(phien, dia_ban_id)
    return f'{cfg.first_village_owner(cap)} "{thon}" không có trong danh sách {cfg.village_owner(cap)} của địa bàn.'


def tao(phien, ai, dia_ban_id, thon):
    co = phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == dia_ban_id, M.Thon.ten == thon)).scalar()
    if co is None:
        raise LoiApi(422, DU_LIEU_SAI, cau_thon_la(phien, dia_ban_id, thon), truong='thon')
    h = M.TnHoSo(dia_ban_id=dia_ban_id, ngay=hom_nay(), thon=thon, nguoi_dung_id=ai.nguoi.id, thiet_bi_id=ai.thiet_bi.id,
                 ten_thiet_bi=ai.thiet_bi.ten)
    phien.add(h)
    phien.flush()
    phien.refresh(h)
    nhat_ky.ghi(phien, ai, 'them', DOI_TUONG, h.id, sau={'thon': thon}, dia_ban_id=dia_ban_id)
    phat(phien, 'them', h)
    return h


def khoa_tep(phien, sha256):
    """Khóa giao dịch theo nội dung một tệp kho (pg_advisory_xact_lock, số khoa_chung.so('tep', sha256) — tính được bằng ngôn ngữ khác):
    bên GHI ảnh (nhan_trang) lấy trước khi ghi tệp lên đĩa và giữ tới khi dòng `tep` commit; bên XÓA ảnh đã dọn (xoa_tep_neu_bo) lấy
    trước khi xét dòng `tep` và giữ tới khi xóa xong tệp. Hai bên loại trừ nhau: ảnh cùng nội dung gửi lại đúng lúc dọn không bị xóa mất.
    Phạm vi: chỉ đường gửi ảnh Tiếp nhận (nhan_trang) giữ khóa. Đường khác thêm dòng `tep` (đơn mở / ký chờ, chữ ký đơn, nhập đơn, nhập
    tệp, hồ sơ quét, tệp địa bàn, báo cáo ngày — Python lẫn Rust) không giữ: tệp bị xóa ở đây là ảnh trang đã mã hóa lại (normalize_image),
    trùng từng byte với tệp đường khác gần như không xảy ra."""
    phien.execute(text('SELECT pg_advisory_xact_lock(:k)'), {'k': khoa_chung.so('tep', sha256)})


def tep_id(phien, sha256, co):
    """id dòng `tep` của nội dung này (thêm nếu chưa có; hai yêu cầu cùng lúc không trùng)."""
    phien.execute(pg_insert(M.Tep).values(sha256=sha256, co=co).on_conflict_do_nothing(index_elements=['sha256']))
    return phien.execute(select(M.Tep.id).where(M.Tep.sha256 == sha256)).scalar_one()


def _danh_so(phien, ho_so_id, loai):
    """stt 1..n liên tục cho trang của một loại (sau xóa / thay) — chỉ ghi trang đổi số, lần lượt (như UPDATE … WHERE t.stt <> x.so
    của cửa Rust)."""
    for i, t in enumerate(phien.execute(select(M.TnTrang).where(M.TnTrang.ho_so_id == ho_so_id, M.TnTrang.loai == loai)
                                        .order_by(M.TnTrang.stt, M.TnTrang.id)).scalars().all(), 1):
        if t.stt != i:
            t.stt = i
            phien.flush()
    phien.flush()


def _mo_cho_dien_thoai(phien, ai, h):
    """Điện thoại thêm / bớt trang (bỏ bước Hoàn tất 20/11/2026): hồ sơ chưa chuyển nào cũng nhận và về Đang chụp (chờ YEN_GIAY rồi
    mới chuyển); hồ sơ đã chuyển thì tự Thu hồi trước — OCR lại ở lần Chuyển sau (thôn đang chạy OCR / ảnh đã dọn → 409 của revoke);
    đã hủy → 409."""
    if h.trang_thai == 'huy':
        raise LoiApi(409, 'khong_dang_chup', 'Hồ sơ đã hủy — chụp hồ sơ mới.')
    if h.trang_thai == 'da_chuyen':
        thu_hoi(phien, ai, h, tu_dong=True)
    if h.trang_thai != 'dang_chup':
        h.trang_thai = 'dang_chup'


def _bia(phien, ho_so_id):
    """Trang GCN 1 (bìa — máy chủ đọc mã từ trang này) | None."""
    return phien.execute(select(M.TnTrang).where(M.TnTrang.ho_so_id == ho_so_id, M.TnTrang.loai == 'GCN')
                         .order_by(M.TnTrang.stt, M.TnTrang.id).limit(1)).scalar()


def _hinh_bia(phien, ho_so_id):
    t = _bia(phien, ho_so_id)
    return None if t is None else (t.id, t.tep_id, t.goc)


def _sau_doi_bia(phien, h, truoc):
    """Gọi sau một thay đổi trang: bìa đổi hình (trang khác, ảnh khác, góc nắn khác) → bia_rev + 1 (kết quả đọc bìa cũ đang chạy bị bỏ);
    mã đang là mã máy chủ đọc thì cần kiểm lại, lý do 'bia_doi' (như KhoTam._update_cover của 8510). → True khi đổi."""
    phien.flush()
    if _hinh_bia(phien, h.id) == truoc:
        return False
    h.bia_rev = (h.bia_rev or 0) + 1
    if h.ma_nguon == 'rapidocr':
        h.can_kiem, h.ly_do_kiem = True, 'bia_doi'
    return True


def can_doc_bia(phien, h):
    """Nên cho máy chủ đọc mã từ bìa: có bìa, hồ sơ chưa chuyển, mã chưa do người / điện thoại đặt."""
    return h.trang_thai in ('dang_chup', 'cho_chuyen') and h.ma_nguon not in ('dien_thoai', 'tay') and _bia(phien, h.id) is not None


def _phai_sua_duoc(h, viec='sửa trang'):
    """Đang chụp hoặc đã Hoàn tất mà chưa chuyển (trang Tiếp nhận sửa được) — như KhoTam._editable_record của 8510."""
    if h.trang_thai in XONG:
        raise LoiApi(409, 'khong_sua_duoc', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không {viec} được'
                                            + (' (Thu hồi trước).' if h.trang_thai == 'da_chuyen' else '.'))


def nhan_trang(phien, kho, ai, h, loai, du_lieu, op=None, thay=None, may_tinh=False):
    """Một trang ảnh điện thoại gửi → (TnTrang, đã có từ trước, bìa đổi). `op` gửi lại → trả trang lần trước, không thêm (trang đó đã
    bị xóa / hoàn tác thì trả bản dựng lại từ tn_lich_su — tiep_nhan_hoan_tac.trang_da_bo); `thay` = id
    trang cũ (chụp lại): trang mới vào đúng chỗ trang cũ nếu cùng loại. may_tinh=True (trang Tiếp nhận thay / thêm trang bằng file từ
    máy tính): nhận cả hồ sơ đã Hoàn tất chưa chuyển. Trang GT mới: tuyến gọi xếp xu_ly_gt_nen (BackgroundTasks) — trang trả về chưa
    có góc / độ xoay tự dò."""
    _, _, anh, _, _ = loi()
    if op:
        cu = phien.execute(select(M.TnTrang).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.op == op)).scalar()
        if cu is not None:
            return cu, True, False
        from trung_tam import tiep_nhan_hoan_tac
        bo = tiep_nhan_hoan_tac.trang_da_bo(phien, h.id, op)
        if bo is not None:                   # trang này đã nhận rồi bị xóa / hoàn tác: gửi lại cùng op (mất phản hồi) không thêm lại
            return bo, True, False
    if may_tinh:
        _phai_sua_duoc(h, 'thêm / thay trang')
    else:
        _mo_cho_dien_thoai(phien, ai, h)
    bia_truoc = _hinh_bia(phien, h.id)
    try:
        jpeg, rong, cao = anh.normalize_image(du_lieu)
    except (anh.InvalidImage, anh.ImageTooLarge, anh.BrokenImage) as e:
        raise LoiApi(422, 'anh_sai', str(e), truong='anh') from None
    canh_bao = anh.score_image(jpeg, loai, rong, cao)
    goc = _goc_tu_do(jpeg, loai) if loai == 'GCN' else None      # GT: dò thẻ / làm rõ / xoay chạy nền sau khi trả lời (xu_ly_gt_nen)
    sha = hashlib.sha256(jpeg).hexdigest()
    khoa_tep(phien, sha)                               # giữ tới commit: việc xóa ảnh đã dọn cùng nội dung chờ (xoa_tep_neu_bo)
    kho.nhan(sha, [jpeg])
    tid = tep_id(phien, sha, len(jpeg))
    cu = phien.get(M.TnTrang, thay) if thay else None
    if cu is not None and cu.ho_so_id != h.id:
        cu = None
    if cu is not None and cu.loai == loai:
        stt = cu.stt
    else:
        stt = (phien.execute(select(func.max(M.TnTrang.stt)).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.loai == loai)).scalar() or 0) + 1
    if cu is not None:
        loai_cu = cu.loai
        phien.delete(cu)
        phien.flush()
        if loai_cu != loai:
            _danh_so(phien, h.id, loai_cu)
    t = M.TnTrang(ho_so_id=h.id, loai=loai, stt=stt, tep_id=tid, rong=rong, cao=cao, canh_bao=canh_bao, op=op or None, goc=goc)
    phien.add(t)
    phien.flush()
    phien.refresh(t)
    doi_bia = _sau_doi_bia(phien, h, bia_truoc)
    _sua(h)
    nhat_ky.ghi(phien, ai, 'them_trang', DOI_TUONG, h.id, sau={'trang': t.id, 'loai': loai, 'stt': stt, 'thay': thay,
                                                               **({'may_tinh': True} if may_tinh else {}),
                                                               **({'goc_tu_do': goc} if goc else {})}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)
    return t, False, doi_bia


def _goc_tu_do(jpeg, loai):
    """Góc tờ giấy (GCN) / tấm thẻ (GT) máy chủ tự dò trên ảnh vừa nhận (may_chu/paper_cut.goc_tu_do, 19/11/2026) — ghi vào tn_trang.goc
    như người kiểm bấm Chỉnh 4 góc: ảnh gốc giữ nguyên, trang hiện / ghép PDF đã nắn, "Lấy lại ảnh gốc" bỏ. Ảnh điện thoại đã cắt sẵn,
    không chắc, thiếu OpenCV hay lỗi bất ngờ → None (giữ toàn ảnh; lỗi chỉ ghi nhật ký máy chủ, không làm hỏng việc nhận trang)."""
    try:
        return anh_rust().detect_corners(jpeg, loai, mod('cat_giay').goc_tu_do)
    except Exception as e:
        print(f'[tiếp nhận] không tự dò được góc trang: {e!r}', file=sys.stderr)
        return None


def xoa_trang(phien, ai, h, trang_id):
    t = phien.get(M.TnTrang, trang_id)
    if t is None or t.ho_so_id != h.id:
        raise LoiApi(404, KHONG_CO, 'Trang này không còn trong hồ sơ.')
    if h.trang_thai == 'da_chuyen':                  # điện thoại xóa trang hồ sơ máy chủ đã tự chuyển: thu hồi, OCR lại sau
        _mo_cho_dien_thoai(phien, ai, h)
    if h.trang_thai in XONG:
        raise LoiApi(409, 'khong_dang_chup', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không xóa trang được.')
    if h.trang_thai != 'dang_chup' and t.loai == 'GCN':
        con = phien.execute(select(func.count()).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.loai == 'GCN')).scalar_one()
        if con <= 1:
            raise LoiApi(422, 'can_gcn', 'Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN.')
    truoc = {'trang': t.id, 'loai': t.loai, 'stt': t.stt}
    bia_truoc = _hinh_bia(phien, h.id)
    phien.delete(t)
    phien.flush()
    _danh_so(phien, h.id, truoc['loai'])
    doi_bia = _sau_doi_bia(phien, h, bia_truoc)
    _sua(h)
    nhat_ky.ghi(phien, ai, 'xoa_trang', DOI_TUONG, h.id, truoc=truoc, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)
    return doi_bia


def xoay_trang(phien, ai, h, trang_id, do):
    t = phien.get(M.TnTrang, trang_id)
    if t is None or t.ho_so_id != h.id:
        raise LoiApi(404, KHONG_CO, 'Trang này không còn trong hồ sơ.')
    if h.trang_thai in XONG:
        raise LoiApi(409, 'khong_dang_chup', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không xoay trang được.')
    truoc = t.xoay
    t.xoay = (t.xoay + do) % 360
    _sua(h)
    nhat_ky.ghi(phien, ai, 'xoay_trang', DOI_TUONG, h.id, truoc={'trang': t.id, 'xoay': truoc}, sau={'trang': t.id, 'xoay': t.xoay},
                dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


VIEC_TRANG = ('doi_loai', 'len', 'xuong')


def _trang_cua(phien, h, trang_id):
    t = phien.get(M.TnTrang, trang_id)
    if t is None or t.ho_so_id != h.id:
        raise LoiApi(404, KHONG_CO, 'Trang này không còn trong hồ sơ — tải lại.')
    return t


def _xep_lai(phien, h, moi):
    """moi: {id trang: (loại, stt)} cho MỌI trang → ghi, giữ stt liên tục; hồ sơ đã Hoàn tất phải còn trang GCN (như KhoTam._require_certificate_page)."""
    if h.trang_thai in CHO and not any(l == 'GCN' for l, _ in moi.values()):
        raise LoiApi(422, 'can_gcn', 'Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN.')
    # một bước, chỉ trang đổi, lần lượt theo thứ tự cac_trang — như xep_lai của cửa Rust (UPDATE … WHERE loai <> $2 OR stt <> $3): không
    # có ràng buộc duy nhất trên (loại, stt) nên không cần bước stt âm tạm; trigger tn_lich_su_ghi (Hoàn tác, 29/11/2026) ghi đúng một
    # dòng cho mỗi trang đổi, cùng thứ tự với bản Rust (test_cua_rust_tiep_nhan so từng dòng)
    for t in cac_trang(phien, [h.id])[h.id]:
        loai, stt = moi[t.id]
        if (t.loai, t.stt) != (loai, stt):
            t.loai, t.stt = loai, stt
            phien.flush()


def sua_trang(phien, ai, h, trang_id, viec):
    """Trang Tiếp nhận sửa một trang của hồ sơ chưa chuyển (như KhoTam.edit_page của 8510): doi_loai (GCN ↔ GT, vào cuối loại kia),
    len / xuong (đổi chỗ với trang liền trước / sau cùng loại). Xoay là tuyến /xoay. → True khi bìa đổi."""
    _phai_sua_duoc(h)
    t = _trang_cua(phien, h, trang_id)
    tat_ca = cac_trang(phien, [h.id])[h.id]
    moi = {x.id: (x.loai, x.stt) for x in tat_ca}
    cung = [x for x in tat_ca if x.loai == t.loai]
    if viec == 'doi_loai':
        khac = 'GT' if t.loai == 'GCN' else 'GCN'
        for i, x in enumerate(x for x in cung if x.id != t.id):
            moi[x.id] = (t.loai, i + 1)
        moi[t.id] = (khac, 1 + sum(1 for x in tat_ca if x.loai == khac))
    else:
        i = [x.id for x in cung].index(t.id)
        j = i - 1 if viec == 'len' else i + 1
        if not 0 <= j < len(cung):
            raise LoiApi(409, 'het_cho', 'Trang này đã ở ' + ('đầu' if viec == 'len' else 'cuối') + f' nhóm {t.loai}.')
        moi[t.id], moi[cung[j].id] = (t.loai, cung[j].stt), (t.loai, t.stt)
    bia_truoc = _hinh_bia(phien, h.id)
    _xep_lai(phien, h, moi)
    doi_bia = _sau_doi_bia(phien, h, bia_truoc)
    _sua(h)
    nhat_ky.ghi(phien, ai, 'sua_trang', DOI_TUONG, h.id, sau={'viec': viec, 'trang': trang_id}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)
    return doi_bia


def doi_nhom(phien, ai, h):
    """Đổi chỗ cả nhóm: mọi trang GCN thành GT và ngược lại, giữ thứ tự (người chụp chụp GT vào mục GCN và ngược lại)."""
    _phai_sua_duoc(h)
    tat_ca = cac_trang(phien, [h.id])[h.id]
    if not tat_ca:
        raise LoiApi(409, 'chua_co_trang', 'Hồ sơ chưa có trang nào.')
    bia_truoc = _hinh_bia(phien, h.id)
    _xep_lai(phien, h, {t.id: ('GT' if t.loai == 'GCN' else 'GCN', t.stt) for t in tat_ca})
    doi_bia = _sau_doi_bia(phien, h, bia_truoc)
    _sua(h)
    nhat_ky.ghi(phien, ai, 'doi_nhom', DOI_TUONG, h.id, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)
    return doi_bia


def nan_trang(phien, ai, h, trang_id, goc):
    """Chỉnh 4 góc (như KhoTam.straighten_page của 8510): goc [[x, y] × 4] 0–1 trên ẢNH ĐANG HIỆN (đã xoay) → đổi về khung ảnh gốc
    (nan.change_frame) rồi ghi tn_trang.goc; ảnh gốc giữ nguyên, nắn lúc xem và lúc ghép PDF. goc None = Lấy lại ảnh gốc. Tứ giác sai →
    422 truong 'goc'. → True khi bìa đổi."""
    nan = mod('nan')
    _phai_sua_duoc(h)
    t = _trang_cua(phien, h, trang_id)
    if goc is not None:
        try:
            goc = nan.check_root(nan.change_frame(nan.check_root(goc), t.xoay, draw_root=True))
        except ValueError as e:
            raise LoiApi(422, DU_LIEU_SAI, str(e), truong='goc') from None
    bia_truoc = _hinh_bia(phien, h.id)
    truoc = t.goc
    t.goc = goc
    doi_bia = _sau_doi_bia(phien, h, bia_truoc)
    _sua(h)
    nhat_ky.ghi(phien, ai, 'nan_trang', DOI_TUONG, h.id, truoc={'trang': t.id, 'goc': truoc}, sau={'trang': t.id, 'goc': goc},
                dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)
    return doi_bia


def dat_ma(phien, ai, h, ma, boi):
    """boi: 'dien_thoai' (seri điện thoại đọc / người gõ trên điện thoại) | 'tay' (người kiểm trên trang Tiếp nhận)."""
    config, ingest, _, KT, _ = loi()
    sach = ingest.code_from_folder(ma or '')
    if not sach:
        raise LoiApi(422, DU_LIEU_SAI, KT.ERROR_CODE, truong='ma')
    if h.trang_thai in XONG:
        raise LoiApi(409, 'da_chuyen', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không đổi mã ở đây được.')
    truoc = {'ma': h.ma, 'trang_thai': h.trang_thai}
    h.ma, h.khoa_ma, h.ma_nguon, h.can_kiem, h.ly_do_kiem = sach, config.dossier_code_key(sach), boi, False, ''
    if h.trang_thai in ('trung', 'loi_chuyen'):
        h.trang_thai = 'cho_chuyen'
    _sua(h)
    nhat_ky.ghi(phien, ai, 'sua_ma', DOI_TUONG, h.id, truoc=truoc, sau={'ma': sach, 'trang_thai': h.trang_thai}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def doi_thon(phien, ai, h, thon):
    if phien.execute(select(M.Thon.id).where(M.Thon.dia_ban_id == h.dia_ban_id, M.Thon.ten == thon)).scalar() is None:
        raise LoiApi(422, DU_LIEU_SAI, cau_thon_la(phien, h.dia_ban_id, thon), truong='thon')
    if h.trang_thai in XONG:
        raise LoiApi(409, 'da_chuyen', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không đổi '
                     f'{cap_dia_ban._config().village_owner(cap_dia_ban.cap_xa_id(phien, h.dia_ban_id))} ở đây được.')
    truoc = h.thon
    h.thon = thon
    if h.trang_thai in ('trung', 'loi_chuyen'):
        h.trang_thai = 'cho_chuyen'
    _sua(h)
    nhat_ky.ghi(phien, ai, 'doi_thon', DOI_TUONG, h.id, truoc={'thon': truoc}, sau={'thon': thon}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def hoan_tat(phien, ai, h):
    """Lệnh của app cũ (bỏ bước Hoàn tất 20/11/2026 — không bắt buộc nữa)."""
    if h.trang_thai in CHO or h.trang_thai == 'da_chuyen':
        return                                   # gửi lại lệnh Hoàn tất / máy chủ đã tự chuyển: không đổi gì
    if h.trang_thai == 'huy':
        raise LoiApi(409, 'khong_dang_chup', 'Hồ sơ đã hủy.')
    if not phien.execute(select(func.count()).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.loai == 'GCN')).scalar_one():
        raise LoiApi(422, 'can_gcn', 'Chưa có trang GCN — chụp bìa GCN trước khi Hoàn tất.')
    h.trang_thai, h.hoan_tat_luc, h.open_again = 'cho_chuyen', func.now(), False
    if not h.ma:
        h.can_kiem = True
    _sua(h)
    nhat_ky.ghi(phien, ai, 'hoan_tat', DOI_TUONG, h.id, sau={'ma': h.ma}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def mo_lai(phien, ai, h):
    if h.trang_thai in XONG:
        raise LoiApi(409, 'da_chuyen', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không mở lại được.')
    truoc = h.trang_thai
    h.trang_thai, h.open_again = 'dang_chup', True
    _sua(h)
    nhat_ky.ghi(phien, ai, 'mo_lai', DOI_TUONG, h.id, truoc={'trang_thai': truoc}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def huy(phien, ai, h):
    kiem_xoa(ai, h, 'hủy')
    if h.trang_thai == 'huy':
        return
    if h.trang_thai == 'da_chuyen':
        raise LoiApi(409, 'da_chuyen', 'Hồ sơ đã chuyển vào OCR — không hủy được.')
    truoc = h.trang_thai
    h.trang_thai = 'huy'
    _sua(h)
    nhat_ky.ghi(phien, ai, 'huy', DOI_TUONG, h.id, truoc={'trang_thai': truoc}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def ra_khac(h, trang, ai):
    """Một hồ sơ cho điện thoại chọn (Dùng GT của hồ sơ khác, Chụp bổ sung) — trường như /nguon-gt, /bo-sung của 8510; `cua_toi` theo
    THIẾT BỊ như 8510 (điện thoại hiện "máy này"), không theo tài khoản."""
    kq = ra_ho_so(h, trang)
    return {'id': h.id, 'ma': h.ma, 'thon': h.thon, 'tao_luc': kq['tao_luc'], 'so_gt': kq['so_trang']['GT'], 'so_trang': kq['so_trang'],
            'thiet_bi': h.ten_thiet_bi, 'cua_toi': h.thiet_bi_id == ai.thiet_bi.id, 'thieu': kq['thieu'], 'trang_thai': h.trang_thai,
            'gio': kq['gio']}


def nguon_gt(phien, ai, h):
    """Hồ sơ lấy được GT cho h (như KhoTam.source_gt của 8510): cùng địa bàn, cùng ngày, chưa hủy, có trang GT, không phải chính nó —
    của mọi điện thoại, mới nhất trước."""
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == h.dia_ban_id, M.TnHoSo.ngay == h.ngay, M.TnHoSo.id != h.id,
                                               M.TnHoSo.trang_thai != 'huy').order_by(M.TnHoSo.tao_luc.desc(), M.TnHoSo.id.desc())).scalars().all()
    cac = [x for x in cac if thay_duoc(ai, x)]
    trang_cua = cac_trang(phien, [x.id for x in cac])
    return [ra_khac(x, trang_cua[x.id], ai) for x in cac if any(t.loai == 'GT' for t in trang_cua[x.id])]


def chep_gt(phien, ai, h, nguon_id):
    """Dùng GT của hồ sơ khác (một chủ nhiều GCN cùng một CCCD — như KhoTam.copy_gt của 8510): mọi trang GT của nguồn thành trang GT
    của h, cùng tệp trong kho (kho tệp theo sha256 nên không chép byte), giữ thứ tự, độ xoay, lời nhắc; ghi gt_chep_tu. Gửi lại với cùng
    nguồn (mất mạng) → không chép lần hai. Từ chối khi h không đang chụp / đã có GT, nguồn là chính nó / khác ngày / khác địa bàn / đã
    hủy / không có GT."""
    co_gt = phien.execute(select(func.count()).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.loai == 'GT')).scalar_one()
    if co_gt and h.gt_chep_tu == nguon_id:
        return
    _mo_cho_dien_thoai(phien, ai, h)
    if co_gt:
        raise LoiApi(409, 'da_co_gt', 'Hồ sơ này đã có trang GT — xóa các trang GT đang có trước nếu muốn dùng GT của hồ sơ khác.')
    if nguon_id == h.id:
        raise LoiApi(409, 'nguon_sai', 'Chọn một hồ sơ khác để lấy GT.')
    nguon = phien.get(M.TnHoSo, nguon_id)
    if nguon is None or nguon.dia_ban_id != h.dia_ban_id or not thay_duoc(ai, nguon):
        raise LoiApi(409, 'nguon_sai', 'Chỉ dùng được GT của hồ sơ cùng địa bàn.')
    if nguon.ngay != h.ngay:
        raise LoiApi(409, 'nguon_sai', 'Chỉ dùng được GT của hồ sơ chụp cùng ngày.')
    if nguon.trang_thai == 'huy':
        raise LoiApi(409, 'nguon_sai', 'Hồ sơ lấy GT đã bị hủy — chọn hồ sơ khác.')
    cac = [t for t in cac_trang(phien, [nguon_id])[nguon_id] if t.loai == 'GT']
    if not cac:
        raise LoiApi(409, 'nguon_sai', 'Hồ sơ được chọn chưa có trang GT — chọn hồ sơ khác.')
    for i, t in enumerate(cac, 1):
        phien.add(M.TnTrang(ho_so_id=h.id, loai='GT', stt=i, tep_id=t.tep_id, rong=t.rong, cao=t.cao, xoay=t.xoay,
                            canh_bao=list(t.canh_bao or [])))
    phien.flush()                                     # trang trước, gt_chep_tu sau — cùng thứ tự với cửa Rust (dòng tn_lich_su)
    h.gt_chep_tu = nguon_id
    phien.flush()
    _sua(h)
    nhat_ky.ghi(phien, ai, 'chep_gt', DOI_TUONG, h.id, sau={'nguon': nguon_id, 'so_trang': len(cac)}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def bo_sung(phien, ai, dia_ban_id):
    """Hồ sơ hôm nay chưa chuyển (đang chụp — bỏ bước Hoàn tất 20/11/2026 — / chờ chuyển / trùng mã / lỗi chuyển) của MỌI điện thoại —
    để chụp bổ sung không cần ai ở máy tính bấm Mở lại (như /api/ho-so/bo-sung của 8510): hồ sơ còn thiếu trước, rồi mới nhất trước."""
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == dia_ban_id, M.TnHoSo.ngay == hom_nay(),
                                               M.TnHoSo.trang_thai.in_(('dang_chup', *CHO))).order_by(M.TnHoSo.tao_luc.desc(), M.TnHoSo.id.desc())).scalars().all()
    cac = [x for x in cac if thay_duoc(ai, x)]
    trang_cua = cac_trang(phien, [x.id for x in cac])
    ds = [ra_khac(x, trang_cua[x.id], ai) for x in cac]
    return sorted(ds, key=lambda x: not x['thieu'])


# ------------------------------------------------------------------------------------------------------------ ảnh
def _la_the(rong, cao):
    """Cỡ ảnh ra tỉ lệ tấm thẻ 85,6 : 54 (ngang hay dọc, lệch dưới LECH_THE)."""
    return bool(rong and cao) and abs(max(rong, cao) / min(rong, cao) / (85.6 / 54) - 1) < LECH_THE


def _duong_lam_ro(kho, sha, goc):
    """Bản làm rõ của ảnh `sha` nắn theo `goc` (chưa xoay) — mỗi bộ góc một tệp, đổi góc là tệp khác."""
    k = hashlib.sha256(json.dumps(goc).encode()).hexdigest()[:12] if goc else 'nguyen'
    return kho.goc / THU_MUC_LAM_RO / sha[:2] / f'{sha}_{k}.jpg'


def _the_bgr(du_lieu, goc):
    """Ảnh trang (nắn theo goc nếu có) → mảng BGR khi ra tỉ lệ tấm thẻ, không thì None. Có góc (khung là tấm thẻ) mà ảnh nắn lệch tỉ lệ
    thẻ dưới LECH_THE_GOC (21/11/2026: PDF CamScanner kéo giãn thẻ cho vừa trang — paper_cut._card_kin_frame) thì co về đúng tỉ lệ thẻ,
    giữ cạnh dài, để xét chiều (cccd.rotate_card) và làm rõ như thẻ chụp."""
    import numpy as np
    from PIL import Image
    im = Image.open(io.BytesIO(du_lieu)).convert('RGB')
    if goc:
        im = anh_rust().flatten_page(im, goc, mod('nan').nan)
        w, h = im.size
        if not _la_the(w, h) and abs(max(w, h) / min(w, h) / (85.6 / 54) - 1) < LECH_THE_GOC:
            im = im.resize((w, round(w * 54 / 85.6)) if w >= h else (round(h * 54 / 85.6), h), Image.LANCZOS)
    return np.ascontiguousarray(np.asarray(im)[:, :, ::-1]) if _la_the(*im.size) else None


def _ghi_lam_ro(kho, sha, goc, bgr):
    """Làm rõ tấm thẻ như CCCD của đơn (cccd.clarify_card) → ghi vào _duong_lam_ro (tên tạm rồi đổi tên) → bytes JPEG."""
    import cv2
    ok, buf = cv2.imencode('.jpg', anh_rust().enhance_card(bgr, mod('cccd').clarify_card), [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        return None
    dich = _duong_lam_ro(kho, sha, goc)
    dich.parent.mkdir(parents=True, exist_ok=True)
    fd, tam = tempfile.mkstemp(dir=dich.parent, suffix='.tam')
    with os.fdopen(fd, 'wb') as f:
        f.write(buf.tobytes())
    os.replace(tam, dich)
    return buf.tobytes()


def _nhan_gt(kho, sha, jpeg, goc):
    """Trang GT vừa nhận (19/11/2026 — xử lý như CCCD của đơn): ảnh (đã nắn theo góc tự dò) ra hình tấm thẻ → làm rõ sẵn vào
    _duong_lam_ro (xem / ghép PDF không phải chờ ~0,5 giây mỗi trang) và trả số độ xoay đúng chiều (cccd.rotate_card: thẻ dọc quay ngang,
    lộn ngược theo MRZ / mã QR) cho tn_trang.xoay. Không ra thẻ / thiếu OpenCV / lỗi → 0, ảnh giữ như cũ."""
    try:
        bgr = _the_bgr(jpeg, goc)
        if bgr is None:
            return 0
        _ghi_lam_ro(kho, sha, goc, bgr)
        return anh_rust().orient_card(bgr, mod('cccd').rotate_card)
    except Exception as e:
        print(f'[tiếp nhận] không xử lý được trang GT: {e!r}', file=sys.stderr)
        return 0


def xu_ly_gt_nen(nha_may, kho, ho_so_id, trang_id):
    """Trang GT vừa nhận, chạy SAU khi tuyến đã trả lời (BackgroundTasks, phiên CSDL riêng — như doc_bia_nen): tự dò tấm thẻ trên ảnh
    chụp nguyên khung (_goc_tu_do → cccd.find_card, 1–5 giây trên máy chủ ARM), làm rõ sẵn + số độ xoay đúng chiều (_nhan_gt), rồi ghi
    góc / xoay vào trang và báo các trang đang mở. 20/11/2026: chạy ngay trong tuyến thì điện thoại chờ 3–7 giây mỗi trang GT gửi từ
    trình duyệt iPhone (ảnh nguyên khung). Trang đã bị xóa / thay / chỉnh góc hay xoay trong lúc dò, hay hồ sơ đã chuyển → bỏ kết quả."""
    with nha_may() as phien:
        t = phien.get(M.TnTrang, trang_id)
        if t is None or t.loai != 'GT' or t.goc is not None or t.xoay:
            return
        tid, sha = t.tep_id, phien.get(M.Tep, t.tep_id).sha256
    try:
        jpeg = kho.mo(sha).read_bytes()
    except (KhongCoTep, OSError):
        return
    goc = _goc_tu_do(jpeg, 'GT')
    xoay = _nhan_gt(kho, sha, jpeg, goc)
    if not goc and not xoay:                           # ảnh đã cắt sẵn đúng chiều / không ra thẻ: bản làm rõ (nếu có) đã ghi, CSDL không đổi
        return
    with nha_may() as phien, phien.begin():
        lich_su.dat(phien, nguon='tu_dong')
        h = phien.execute(select(M.TnHoSo).where(M.TnHoSo.id == ho_so_id).with_for_update()).scalar()
        t = phien.get(M.TnTrang, trang_id)
        if h is None or h.trang_thai in XONG or t is None or t.ho_so_id != h.id or t.tep_id != tid or t.goc is not None or t.xoay:
            return
        t.goc, t.xoay = goc, xoay
        _sua(h)
        nhat_ky.ghi(phien, None, 'tu_do_gt', DOI_TUONG, h.id, sau={'trang': t.id, **({'goc_tu_do': goc} if goc else {}),
                                                                  **({'xoay_tu_do': xoay} if xoay else {})}, dia_ban_id=h.dia_ban_id)
        phat(phien, 'sua', h)


# ------------------------------------------------------------------------------------------------------------ chạy song song trên máy thợ
# GĐ B của *Đẩy xử lý ảnh / PDF / OCR sang máy thợ* (docs/ke-hoach-rust.md GĐ5, 01/12/2026): trước khi chuyển hẳn do_gt / doc_bia sang
# máy thợ, chạy SONG SONG một tuần — máy làm việc của máy chủ vẫn làm và ghi như cũ, máy thợ (`banin-tho --loai image_page`) làm cùng ảnh
# bằng Rust và chỉ ghi kết quả vào việc của nó (tuyến chỉ-Rust POST /tho/viec/{id}/anh-so), không đổi hồ sơ; so hai bên bằng
# `python -m trung_tam.anh_so` (góc lệch ≤ 0,5 % cạnh, mã bìa trùng). Bật: TRUNG_TAM_ANH_SO = các mục cách nhau dấu phẩy — `gt` (dò thẻ
# trang GT; cần cả TRUNG_TAM_NEN_HANG_VIEC=1 để có việc do_gt), `bia` (đọc mã bìa — máy thợ đọc bằng RapidOCR Rust với onnxruntime +
# mô hình của gói Python đang cài trên máy đó; chỉ đặt khi máy thợ có, không thì mỗi lần đổi bìa một việc so lỗi), `1` =
# MUC_SO_MAC_DINH, `nhan` (so nhãn mờ / tối trên máy chủ, không cần máy thợ — so_nhan_nen) — và ít nhất một máy thợ chạy với --loai image_page: không thì việc so nằm chờ, kiem-tra báo sau 4 giờ. Việc so đã
# xong dọn bằng `python -m trung_tam.anh_so --don NGAY`.
LOAI_VIEC_ANH = 'anh_trang'
BIEN_ANH_SO = 'TRUNG_TAM_ANH_SO'


MUC_SO_MAC_DINH = ('gt',)                # `1` bật các mục này — bìa chỉ khi đặt tên (máy thợ chưa đọc được bìa thì việc so bìa lỗi)


def anh_so_bat(muc):
    """Mục `muc` ('gt' | 'bia' | 'nhan') có bật chạy song song không (TRUNG_TAM_ANH_SO: `1` = MUC_SO_MAC_DINH, hay danh sách mục). Đọc lúc gọi."""
    bat = {x.strip() for x in os.environ.get(BIEN_ANH_SO, '').split(',')}
    return muc in bat or ('1' in bat and muc in MUC_SO_MAC_DINH)


def hen_so(phien, h, muc, t, them=None):
    """Xếp việc `anh_trang` chế độ so (tham_so.so) cho máy thợ: `muc` 'gt' (dò thẻ trang GT `t`) / 'bia' (đọc mã bìa `t`), ảnh của trang
    vào tham_so.tep (viec_tep lúc giao). Mỗi trang (bìa: mỗi bia_rev) một việc mở."""
    sha = phien.get(M.Tep, t.tep_id).sha256
    khoa = f'anh_so:{muc}:{t.id}' + (f':{h.bia_rev}' if muc == 'bia' else '')
    try:
        viec.tao(phien, None, h.dia_ban_id, LOAI_VIEC_ANH, {'so': True, 'muc': muc, 'ho_so_id': h.id, 'trang_id': t.id, 'tep': [sha], **(them or {})},
                 khoa_trung=khoa)
    except LoiApi as e:
        if e.ma != DA_CO:
            raise


def hen_gt(phien, h, t):
    """Xếp việc LOAI_VIEC_GT cho trang GT `t` vừa nhận, trong giao dịch của yêu cầu (viec.nen_qua_hang bật — KT-5 phần 2): máy làm việc
    của máy chủ dò ở làn ngắn (lam_do_gt) thay BackgroundTasks của tiến trình API. Mỗi trang một việc (khoa_trung do_gt:<id trang>)."""
    try:
        viec.tao(phien, None, h.dia_ban_id, LOAI_VIEC_GT, {'ho_so_id': h.id, 'trang_id': t.id}, khoa_trung=f'do_gt:{t.id}')
    except LoiApi as e:
        if e.ma != DA_CO:
            raise
    if anh_so_bat('gt'):
        hen_so(phien, h, 'gt', t)


# So nhãn mờ / tối (GĐ C của *Đẩy xử lý ảnh sang máy thợ*, hướng A — 01/12/2026): tuyến gửi trang bản Rust sẽ giữ byte gốc (không
# normalize_image), nên nhãn của nó tính trên ảnh khác ảnh bản Python lưu. TRUNG_TAM_ANH_SO có `nhan` (không nằm trong `1`): mỗi trang
# vừa nhận, SAU khi tuyến đã trả lời (BackgroundTasks), tính số đo bằng bản Rust trên byte gốc (banin_loi.anh_do_anh_tep) cạnh bản
# Python trên ảnh đã lưu, ghi một việc so `image_page` đã xong (muc `nhan`) — chỉ số đo, nhãn hai bên, cỡ ảnh, id trang. So:
# `python -m trung_tam.anh_so`. Lỗi của phần so chỉ ghi nhật ký máy chủ, không bao giờ đụng trang.
_log_so = logging.getLogger('trung_tam.anh_so')


def so_nhan_nen(nha_may, kho, trang_id, du_lieu):
    """Chạy nền sau khi nhận trang `trang_id` từ byte gửi lên `du_lieu` (xem đoạn trên). Không có module Rust / module cũ → bỏ (ghi nhật
    ký); trang đã bị thay / xóa → bỏ."""
    try:
        _, _, anh, _, _ = loi()
        import loi_rust
        m = loi_rust.load()
        f = getattr(m, 'anh_do_anh_tep', None)
        if f is None:
            _log_so.warning('so nhãn: không có banin_loi.anh_do_anh_tep (module chưa dựng / bản cũ) — bỏ')
            return
        with nha_may() as phien:
            t = phien.get(M.TnTrang, trang_id)
            if t is None:
                return
            h = phien.get(M.TnHoSo, t.ho_so_id)
            loai, rong, cao, sha, dia_ban_id, ho_so_id = t.loai, t.rong, t.cao, phien.get(M.Tep, t.tep_id).sha256, h.dia_ban_id, h.id
        py = anh.measure_image(kho.mo(sha).read_bytes())
        try:
            net, sang, r_rong, r_cao = f(du_lieu)
            rust = {'net': net, 'sang': sang, 'rong': r_rong, 'cao': r_cao, 'nhan': anh.receive_image({'net': net, 'sang': sang}, loai, r_rong, r_cao)}
        except m.KhongChac:
            rust = None                                   # bản Rust không giải được ảnh mà Python giải được: tính là lệch
        kq = {'muc': 'nhan', 'may_chu': {**py, 'rong': rong, 'cao': cao, 'nhan': anh.receive_image(py, loai, rong, cao)}, 'rust': rust}
        with nha_may() as phien, phien.begin():
            phien.add(M.Viec(dia_ban_id=dia_ban_id, loai=LOAI_VIEC_ANH, trang_thai='xong', xong_luc=func.now(), ket_qua=kq,
                             tham_so={'so': True, 'muc': 'nhan', 'ho_so_id': ho_so_id, 'trang_id': trang_id, 'loai_trang': loai}))
    except Exception as e:  # noqa: BLE001 — phần so không được làm hỏng gì: trang đã nhận, trả lời đã gửi
        _log_so.warning("so nhãn trang %s lỗi: %r", trang_id, e)


def hen_so_nhan(bg, nha_may, kho, t, du_lieu):
    """Tuyến nhận trang gọi sau nhan_trang (trang mới, không phải gửi lại cùng op): xếp so_nhan_nen vào BackgroundTasks khi bật `nhan`."""
    if anh_so_bat('nhan'):
        bg.add_task(so_nhan_nen, nha_may, kho, t.id, du_lieu)


def xoa_tep_anh(kho, sha):
    """Xóa ảnh `sha` khỏi đĩa kho tệp cùng các bản làm rõ của nó (bản trên Drive — nếu có — giữ, như trước)."""
    kho.duong(sha).unlink(missing_ok=True)
    xoa_lam_ro(kho, sha)


def xoa_tep_neu_bo(nha_may, kho, sha):
    """Xóa ảnh `sha` đã dọn khỏi đĩa (xoa_tep_anh) nếu KHÔNG còn dòng `tep` nào của nó → True đã xóa | False giữ. Một giao dịch riêng
    giữ khoa_tep từ lúc xét tới lúc xóa xong: ảnh cùng nội dung đang được gửi lại (nhan_trang giữ khóa tới commit) thì chờ nó xong rồi
    mới xét — thấy dòng `tep` thì giữ tệp; ngược lại lượt gửi chờ xóa xong rồi ghi lại tệp."""
    with nha_may() as p, p.begin():
        khoa_tep(p, sha)
        if p.execute(select(M.Tep.id).where(M.Tep.sha256 == sha)).first() is not None:
            return False
        xoa_tep_anh(kho, sha)
    return True


def hen_xoa_anh(phien, dia_ban_id, cac_sha):
    """Dọn ảnh cũ vừa xóa dòng `tep` của `cac_sha` (viec.nen_qua_hang bật): xếp việc LOAI_VIEC_XOA_ANH trong giao dịch của yêu cầu — máy
    làm việc xóa tệp khỏi đĩa (lam_xoa_anh) thay BackgroundTasks của tiến trình API (chết giữa chừng là còn tệp thừa)."""
    if cac_sha:
        viec.tao(phien, None, dia_ban_id, LOAI_VIEC_XOA_ANH, {'sha256': list(cac_sha)})


def lam_xoa_anh(nha_may, kho, viec_id, lan_nhan):
    """Làm việc LOAI_VIEC_XOA_ANH: xóa từng tệp khỏi đĩa, TRỪ tệp đã có lại dòng `tep` (ảnh cùng nội dung được gửi lại sau lúc dọn — việc
    chạy chậm hơn BackgroundTasks cũ nên phải xét; xét từng tệp dưới khóa theo sha256 — xoa_tep_neu_bo), rồi XÓA việc khỏi bảng. Một
    tệp xóa hỏng (PermissionError…) không chặn tệp sau; còn tệp hỏng thì báo lỗi, còn lượt thì về hàng (tệp đã xóa thì lần sau bỏ qua),
    hết lượt thì `loi` (docs/loi-thuong-gap.md: tệp mồ côi). → 'xong' | 'loi'."""
    log = logging.getLogger(__name__)
    hong = 0
    try:
        with nha_may() as p:
            v = p.get(M.Viec, viec_id)
            cac = [s for s in ((v.tham_so or {}).get('sha256') or []) if isinstance(s, str)] if v is not None else []
        for sha in cac:
            try:
                xoa_tep_neu_bo(nha_may, kho, sha)
            except (OSError, ValueError):
                log.warning('không xóa được ảnh đã dọn %s…, việc %s', sha[:12], viec_id, exc_info=True)
                hong += 1
    except Exception:                                  # noqa: BLE001 — lỗi không lường (CSDL…): việc không được treo ở "đang làm"
        log.exception('lỗi khi xóa ảnh đã dọn, việc %s', viec_id)
        hong = -1
    if hong:
        cau = ('Máy chủ gặp lỗi khi xóa ảnh đã dọn khỏi đĩa — báo quản trị viên.' if hong < 0 else
               f'Máy chủ không xóa được {hong} tệp ảnh đã dọn khỏi đĩa — báo quản trị viên (docs/loi-thuong-gap.md).')
        with nha_may.begin() as p:
            viec.bao_loi(p, None, viec_id, lan_nhan, cau, thu_lai=True)
        return 'loi'
    with nha_may.begin() as p:
        p.delete(viec.xong(p, None, viec_id, lan_nhan))
    return 'xong'


def lam_do_gt(nha_may, kho, viec_id, lan_nhan):
    """Làm việc LOAI_VIEC_GT đã nhận: xu_ly_gt_nen (trang đã bị xóa / thay / chỉnh tay thì nó tự bỏ), rồi XÓA việc khỏi bảng như
    lam_doc_bia. Hỏng bất ngờ → báo lỗi, còn lượt thì về hàng. → 'xong' | 'loi'; LoiApi mat_viec khi máy không còn giữ việc."""
    with nha_may() as p:
        v = p.get(M.Viec, viec_id)
        ts = (v.tham_so or {}) if v is not None else {}
    ho_so_id, trang_id = ts.get('ho_so_id'), ts.get('trang_id')
    try:
        if isinstance(ho_so_id, int) and isinstance(trang_id, int):
            xu_ly_gt_nen(nha_may, kho, ho_so_id, trang_id)
    except Exception:                                  # noqa: BLE001 — lỗi không lường (CSDL…): việc không được treo ở "đang làm"
        logging.getLogger(__name__).exception('lỗi khi dò thẻ trang GT, việc %s', viec_id)
        with nha_may.begin() as p:
            viec.bao_loi(p, None, viec_id, lan_nhan, 'Máy chủ gặp lỗi khi dò thẻ trên trang GT — báo quản trị viên.', thu_lai=True)
        return 'loi'
    with nha_may.begin() as p:
        p.delete(viec.xong(p, None, viec_id, lan_nhan))
    return 'xong'


def _the_lam_ro(kho, sha, du_lieu, goc):
    """bytes JPEG tấm thẻ đã nắn + làm rõ (đọc bản đã làm sẵn, chưa có thì làm và ghi lại) hoặc None khi ảnh không ra hình thẻ / lỗi."""
    p = _duong_lam_ro(kho, sha, goc)
    if p.is_file():
        return p.read_bytes()
    try:
        bgr = _the_bgr(du_lieu, goc)
        return None if bgr is None else _ghi_lam_ro(kho, sha, goc, bgr)
    except Exception as e:
        print(f'[tiếp nhận] không làm rõ được trang GT: {e!r}', file=sys.stderr)
        return None


def xoa_lam_ro(kho, sha):
    """Xóa các bản làm rõ của ảnh `sha` (dọn ảnh cũ)."""
    for p in (kho.goc / THU_MUC_LAM_RO / sha[:2]).glob(f'{sha}_*.jpg'):
        p.unlink(missing_ok=True)


def jpeg_trang(kho, phien, t, canh=None, nan=True):
    """JPEG của một trang như trang hiện ra: nắn theo `goc` (Chỉnh 4 góc; nan=False — khung chấm góc — bỏ qua), trang GT ra hình tấm
    thẻ thì làm rõ như CCCD của đơn (_the_lam_ro; nan=False không làm), rồi xoay theo `xoay`, thu về cạnh `canh` nếu có. KhongCoTep
    khi tệp không còn trong kho."""
    from PIL import Image
    sha = phien.get(M.Tep, t.tep_id).sha256
    du_lieu = kho.mo(sha).read_bytes()
    goc = t.goc if nan else None
    if nan and t.loai == 'GT' and (goc or _la_the(t.rong, t.cao)):
        the = _the_lam_ro(kho, sha, du_lieu, goc)
        if the is not None:
            du_lieu, goc = the, None
    if not t.xoay and not canh and not goc:
        return du_lieu
    im = Image.open(io.BytesIO(du_lieu))
    if goc:
        im = anh_rust().flatten_page(im.convert('RGB'), goc, mod('nan').nan)
    if t.xoay:
        im = im.rotate(-t.xoay, expand=True)          # xoay theo chiều kim đồng hồ
    if canh:
        im.thumbnail((canh, canh))
    ra = io.BytesIO()
    im.convert('RGB').save(ra, 'JPEG', quality=85 if canh else 92)
    return ra.getvalue()


# ------------------------------------------------------------------------------------------------------------ đọc mã bìa (RapidOCR)
def khoa_doc_bia(ho_so_id):
    """`khoa_trung` của việc đọc bìa: mỗi hồ sơ một việc mở."""
    return f'doc_bia:{ho_so_id}'


def hen_doc_bia(phien, h):
    """Xếp việc LOAI_VIEC_BIA cho hồ sơ `h` trong giao dịch của yêu cầu vừa đổi bìa (KT-5, 28/11/2026 — trước đó BackgroundTasks của
    tiến trình API: tiến trình chết giữa chừng là mất lượt đọc). Máy làm việc của máy chủ làm ở làn ngắn (trung_tam/lam_viec.py →
    lam_doc_bia). Hồ sơ đã có việc mở thì không xếp trùng: việc đang chờ đọc bìa mới nhất lúc được nhận; việc đang làm thấy bia_rev đổi
    lúc xong thì tự xếp thêm một lượt."""
    try:
        viec.tao(phien, None, h.dia_ban_id, LOAI_VIEC_BIA, {'ho_so_id': h.id}, khoa_trung=khoa_doc_bia(h.id))
    except LoiApi as e:
        if e.ma != DA_CO:
            raise
    if anh_so_bat('bia') and (t := _bia(phien, h.id)) is not None:
        hen_so(phien, h, 'bia', t, {'bia_rev': h.bia_rev, 'loai_trang': t.loai, 'goc': t.goc, 'xoay': t.xoay})


def lam_doc_bia(nha_may, kho, viec_id, lan_nhan):
    """Làm việc LOAI_VIEC_BIA đã nhận (đúng lần nhận `lan_nhan`): đọc bìa như doc_bia_nen với bia_rev lúc bắt đầu, rồi XÓA việc khỏi
    bảng (mỗi bìa một việc — để lại thì chen hết danh sách việc của địa bàn); bìa đổi trong lúc đọc mà vẫn cần đọc → xếp lượt mới. Hỏng
    bất ngờ → báo lỗi, còn lượt thì về hàng. → 'xong' | 'loi'; LoiApi mat_viec khi máy không còn giữ việc."""
    with nha_may() as p:
        v = p.get(M.Viec, viec_id)
        ho_so_id = (v.tham_so or {}).get('ho_so_id') if v is not None else None
        h = p.get(M.TnHoSo, ho_so_id) if isinstance(ho_so_id, int) else None
        bia_rev = h.bia_rev if h is not None else None
    try:
        if h is not None:
            doc_bia_nen(nha_may, kho, ho_so_id, bia_rev)
    except Exception:                                  # noqa: BLE001 — lỗi không lường (CSDL…): việc không được treo ở "đang làm"
        logging.getLogger(__name__).exception('lỗi khi đọc mã bìa, việc %s', viec_id)
        with nha_may.begin() as p:
            viec.bao_loi(p, None, viec_id, lan_nhan, 'Máy chủ gặp lỗi khi đọc mã từ bìa — báo quản trị viên.', thu_lai=True)
        return 'loi'
    with nha_may.begin() as p:
        # khóa hồ sơ TRƯỚC việc, cùng thứ tự với tuyến đổi bìa (khóa hồ sơ rồi mới xếp việc) — ngược lại thì hai bên chờ nhau
        h = p.execute(select(M.TnHoSo).where(M.TnHoSo.id == ho_so_id).with_for_update()).scalar() if h is not None else None
        p.delete(viec.xong(p, None, viec_id, lan_nhan))
        p.flush()
        if h is not None and h.bia_rev != bia_rev and can_doc_bia(p, h):
            hen_doc_bia(p, h)
    return 'xong'


def doc_bia_nen(nha_may, kho, ho_so_id, bia_rev):
    """Đọc mã từ bìa (trang GCN 1, đã nắn + xoay) bằng RapidOCR — máy làm việc chạy SAU khi yêu cầu đã ghi (việc LOAI_VIEC_BIA —
    lam_doc_bia), phiên CSDL riêng, như goi_y_nen của 8510. Bìa đổi trong lúc đọc (bia_rev khác) → bỏ kết quả. Lỗi đọc không làm hỏng
    hồ sơ: ghi 'bien_the_loi', cần kiểm."""
    with nha_may() as phien:
        h = phien.get(M.TnHoSo, ho_so_id)
        t = _bia(phien, ho_so_id) if h is not None and h.bia_rev == bia_rev else None
        if t is None:
            return
        try:
            jpeg = jpeg_trang(kho, phien, t)
        except (KhongCoTep, OSError, ValueError):
            return
    try:
        kq = mod('goi_y_ma').read_code(jpeg)
    except Exception:                                  # model lỗi: mã để người kiểm gõ
        kq = {'ma': None, 'can_kiem': True, 'ung_vien': [], 'ly_do': 'bien_the_loi'}
    if kq.get('ly_do') == 'khong_rapidocr':            # máy chủ chưa cài RapidOCR: không ghi gì (Hoàn tất không mã thì cần kiểm như cũ)
        return
    with nha_may() as phien, phien.begin():
        lich_su.dat(phien, nguon='tu_dong')
        h = phien.execute(select(M.TnHoSo).where(M.TnHoSo.id == ho_so_id).with_for_update()).scalar()
        if h is None or h.bia_rev != bia_rev:
            return
        ghi_goi_y(phien, h, kq)


def ghi_goi_y(phien, h, kq):
    """Kết quả đọc bìa (như KhoTam.write_suggestion của 8510): luôn ghi ma_goi_y / ứng viên / lý do; đặt làm mã khi mã chưa do người /
    điện thoại đặt và hồ sơ chưa chuyển (ma_nguon 'rapidocr', cần kiểm khi đọc không chắc)."""
    config, ingest, _, _, _ = loi()
    ma = kq.get('ma') or None
    truoc = (h.ma_goi_y, list(h.ma_ung_vien or []), h.ly_do_kiem, h.ma, h.can_kiem, h.ma_nguon)
    h.ma_goi_y, h.ma_ung_vien = ma, list(kq.get('ung_vien') or [])
    h.ly_do_kiem = kq.get('ly_do') or ('khong_doc_duoc' if not ma else '')
    if h.ma_nguon not in ('dien_thoai', 'tay') and h.trang_thai in ('dang_chup', 'cho_chuyen'):
        sach = ingest.code_from_folder(ma) if ma else ''
        h.ma, h.khoa_ma = sach or None, config.dossier_code_key(sach) if sach else None
        h.can_kiem = bool(kq.get('can_kiem')) or not sach
        h.ma_nguon = 'rapidocr' if sach else ''
    if (h.ma_goi_y, list(h.ma_ung_vien or []), h.ly_do_kiem, h.ma, h.can_kiem, h.ma_nguon) == truoc:
        return                                         # đọc lại ra như cũ: không tăng rev (điện thoại đang giữ rev khỏi bị 409)
    _sua(h)
    nhat_ky.ghi(phien, None, 'goi_y_ma', DOI_TUONG, h.id, sau={'ma': ma, 'can_kiem': h.can_kiem, 'ly_do': h.ly_do_kiem},
                dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def doc_vung(kho, phien, h, trang_id, vung):
    """Khoanh vùng đọc mã (như /doc-vung của trang Tiếp nhận trên máy): RapidOCR chỉ trong vùng [x0, y0, x1, y1] 0–1 trên ảnh như trang
    hiện ra → {ma, ung_vien}. Chỉ đọc — mã điền vào ô để người kiểm bấm Xác nhận."""
    t = _trang_cua(phien, h, trang_id)
    x0, y0, x1, y1 = (min(max(v, 0.0), 1.0) for v in vung)
    if abs(x1 - x0) < 0.01 or abs(y1 - y0) < 0.005:
        raise LoiApi(422, DU_LIEU_SAI, 'Vùng khoanh quá nhỏ — kéo một khung bao quanh số phát hành.', truong='vung')
    try:
        jpeg = jpeg_trang(kho, phien, t)
    except KhongCoTep:
        raise LoiApi(404, 'chua_co_tep', 'Ảnh của trang này không còn trong kho tệp của máy chủ.') from None
    try:
        kq = mod('goi_y_ma').read_code_region(jpeg, [x0, y0, x1, y1])
    except RuntimeError as e:
        raise LoiApi(409, 'khong_rapidocr', str(e)) from None
    except (OSError, ValueError):
        raise LoiApi(422, 'khong_doc_duoc', f'Không đọc được ảnh {t.loai} {t.stt}.') from None
    return {'ma': kq['ma'] or '', 'ung_vien': kq['ung_vien']}


# ------------------------------------------------------------------------------------------------------------ chuyển
def _da_co_ma(phien, dia_ban_id):
    """{khóa mã: câu} của mã đã có ở địa bàn: hồ sơ tiếp nhận đã chuyển + hồ sơ của các phiên OCR (trùng thì không chuyển)."""
    config = loi()[0]
    out = {}
    for ma, ten in phien.execute(select(M.HoSo.ma, M.PhienOcr.ma).join(M.PhienOcr, M.PhienOcr.id == M.HoSo.phien_ocr_id)
                                 .where(M.PhienOcr.dia_ban_id == dia_ban_id)):
        out.setdefault(config.dossier_code_key(ma), f'Mã {ma} đã OCR ở phiên {ten} — hồ sơ chụp trùng hoặc đọc sai mã')
    for khoa, ma, ngay in phien.execute(select(M.TnHoSo.khoa_ma, M.TnHoSo.ma, M.TnHoSo.ngay)
                                        .where(M.TnHoSo.dia_ban_id == dia_ban_id, M.TnHoSo.trang_thai == 'da_chuyen',
                                               M.TnHoSo.khoa_ma.is_not(None))):
        out.setdefault(khoa, f'Trùng mã với hồ sơ đã chuyển ngày {ngay.strftime("%d/%m/%Y")}')
    return out


def dung_pdf(phien, kho, h, trang):
    """Ghép "<Mã> - GCN.pdf", "<Mã> - GT.pdf" (ảnh đã xoay) vào kho tệp → [{ten, sha256, so_trang}]."""
    config, ingest, _, _, _ = loi()
    tam = Path(tempfile.mkdtemp(prefix='banin_tn_'))
    try:
        ra = []
        for loai in M.LOAI_TRANG:
            cac = [t for t in trang if t.loai == loai]
            if not cac:
                continue
            anh = []
            for t in cac:
                p = tam / f'{t.id}.jpg'
                p.write_bytes(jpeg_trang(kho, phien, t))
                anh.append(p)
            if config.SERVER_CLARIFY_PDF and loai != 'GT':            # trang GT ra hình thẻ đã làm rõ trong jpeg_trang
                from may_chu import lam_ro
                anh = lam_ro.clarify_in(anh, tam / f'_lam_ro_{loai}')
            ten = f'{h.ma} - {loai}.pdf'
            dich = tam / f'_{loai}.pdf'
            n = ingest.merge_pdf(anh, dich)
            sha, co, _ = kho.nhap(dich)
            tep_id(phien, sha, co)
            ra.append({'ten': ten, 'sha256': sha, 'so_trang': n})
        return ra
    finally:
        shutil.rmtree(tam, ignore_errors=True)


def khoa_ocr(thon, loai_ho_so):
    """khoa_trung của việc OCR một phiên: 'ocr:<mã phiên>' (ocr_<thôn> / ddk_<thôn>) — như lệnh "OCR mới" của máy thợ (GĐ5), nên một phiên
    chỉ có một việc OCR mở. Tên thôn không dùng được làm mã phiên → None (không khóa)."""
    config = loi()[0]
    try:
        return 'ocr:' + (config.dkdd_session_of if loai_ho_so == 'ddk' else config.ocr_session_of)(thon)
    except ValueError:
        return None


def _viec_mo(phien, dia_ban_id, khoa, khoa_hang=False):
    """Việc OCR đang mở của phiên — cả các lô khi phiên chia cho nhiều máy thợ (khóa '<khoa>#<lô>', may_tho.xep_ocr); đang chạy trước."""
    cau = select(M.Viec).where(M.Viec.dia_ban_id == dia_ban_id, M.Viec.trang_thai.in_(viec.DANG_MO),
                               (M.Viec.khoa_trung == khoa) | M.Viec.khoa_trung.startswith(khoa + '#', autoescape=True)
                               ).order_by(M.Viec.trang_thai.desc(), M.Viec.id)
    return phien.execute(cau.with_for_update() if khoa_hang else cau).scalar()


def _gop_duoc(v, loai_ho_so):
    """Việc OCR đang mở mà lần chuyển này gộp thêm hồ sơ vào được: còn chờ (chưa máy thợ nào nhận) và là việc tiếp nhận / nhập đơn cùng loại."""
    ts = v.tham_so or {}
    return v.trang_thai == 'cho' and not ts.get('don_vi') and ts.get('loai_ho_so') == loai_ho_so and isinstance(ts.get('ho_so'), list)


def kiem_dang_ocr(phien, dia_ban_id, cac_thon, loai_ho_so):
    """Gọi TRƯỚC khi đổi gì: thôn nào đang chạy OCR (hay có việc OCR khác đang chờ) thì không chuyển — 409 dang_ocr, như trang trên máy
    ("Đang chạy … — chờ xong rồi chuyển")."""
    ban = []
    for thon in sorted(set(cac_thon)):
        khoa = khoa_ocr(thon, loai_ho_so)
        v = khoa and _viec_mo(phien, dia_ban_id, khoa)
        if v and not _gop_duoc(v, loai_ho_so):
            ban.append(thon)
    if ban:
        t = cap_dia_ban._config().first_village_owner(cap_dia_ban.cap_xa_id(phien, dia_ban_id))
        raise LoiApi(409, 'dang_ocr', f'{t} {", ".join(ban)} đang chạy OCR (hoặc đã có việc OCR khác chờ chạy) — chờ xong rồi chuyển.',
                     thon=ban)


def xep_viec_ocr(phien, ai, dia_ban_id, thon, loai_ho_so, nguon, ho_so):
    """Một việc OCR cho các hồ sơ vừa chuyển của một thôn → Viec. Phiên đã có việc của tiếp nhận / nhập đơn còn chờ → gộp hồ sơ vào việc
    đó (một phiên một việc OCR mở); việc đó vừa được máy thợ nhận → 409 dang_ocr (cả lượt chuyển hủy, bấm lại sau)."""
    khoa = khoa_ocr(thon, loai_ho_so)
    v = khoa and _viec_mo(phien, dia_ban_id, khoa, khoa_hang=True)
    if v:
        if not _gop_duoc(v, loai_ho_so):
            t = cap_dia_ban._config().first_village_owner(cap_dia_ban.cap_xa_id(phien, dia_ban_id))
            raise LoiApi(409, 'dang_ocr', f'{t} {thon} vừa bắt đầu chạy OCR — chờ xong rồi chuyển.', thon=[thon])
        ts = dict(v.tham_so)
        co = {h.get('id') for h in ts['ho_so']}
        ts['ho_so'] = ts['ho_so'] + [h for h in ho_so if h['id'] not in co]
        v.tham_so = ts
        return viec._phat(phien, v, 'sua')
    return viec.tao(phien, ai.nguoi.id, dia_ban_id, LOAI_VIEC_OCR, tham_so={'nguon': nguon, 'loai_ho_so': loai_ho_so, 'thon': thon,
                                                                        'ho_so': ho_so}, khoa_trung=khoa)


def chuyen(phien, kho, ai, dia_ban_id, ngay, ca_chua_kiem=False, chi_id=None, nguoi=None):
    """Chuyển hồ sơ chờ chuyển của MỘT ngày vào OCR → {ket_qua: [{id, ma, thon, ket_qua, ghi_chu}], viec: [...]}. Giữ khóa hàng mọi
    hồ sơ của ngày (FOR UPDATE) để hai người bấm Chuyển cùng lúc không chuyển một hồ sơ hai lần. Chuyển hồ sơ của mọi người ở địa bàn
    (thay_duoc — đang lọc một người: hồ sơ của người đó); kiểm lô (trùng mã trong ngày) vẫn tính trên mọi hồ sơ."""
    _, _, _, _, KL = loi()
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == dia_ban_id, M.TnHoSo.ngay == ngay)
                        .order_by(M.TnHoSo.id).with_for_update()).scalars().all()
    trang_cua = cac_trang(phien, [h.id for h in cac])
    kiem = kiem_ngay(cac, trang_cua)
    da_co = _da_co_ma(phien, dia_ban_id)
    bay_gio = datetime.now(timezone.utc)
    duoc = [h for h in cac if (h.trang_thai == 'cho_chuyen' or h.trang_thai == 'dang_chup' and not dang_nhan(h, trang_cua[h.id], bay_gio))
            and (chi_id is None or h.id in chi_id) and thay_duoc(ai, h, nguoi) and KL.convert_can(kiem.get(h.id, []), ca_chua_kiem)]
    kiem_dang_ocr(phien, dia_ban_id, [h.thon for h in duoc if h.ma], 'gcn')
    ket_qua, theo_thon = [], {}
    for h in duoc:
        if not h.ma:
            ly_do, tt = 'Chưa có mã hồ sơ hợp lệ — sửa mã rồi chuyển lại', 'loi_chuyen'
        else:
            ly_do, tt = da_co.get(h.khoa_ma, ''), 'trung'
        tep = []
        if not ly_do:
            try:
                tep = dung_pdf(phien, kho, h, trang_cua[h.id])
            except (OSError, ValueError, KhongCoTep) as e:
                ly_do, tt = f'Không dựng được hồ sơ: {getattr(e, "strerror", None) or "thiếu ảnh trang trong kho tệp"}', 'loi_chuyen'
        truoc = h.trang_thai
        if truoc == 'dang_chup':                    # không ai bấm Hoàn tất: chuyển là xong
            h.hoan_tat_luc, h.open_again = func.now(), False
        if ly_do:
            h.trang_thai, h.chuyen = tt, {'luc': datetime.now(GIO_VN).isoformat(timespec='seconds'), 'ly_do': ly_do}
        else:
            h.trang_thai = 'da_chuyen'
            h.chuyen = {'luc': datetime.now(GIO_VN).isoformat(timespec='seconds'), 'ly_do': '', 'tep': tep}
            da_co[h.khoa_ma] = f'Trùng mã với hồ sơ đã chuyển ngày {ngay.strftime("%d/%m/%Y")}'
            theo_thon.setdefault(h.thon, []).append(h)
        _sua(h)
        nhat_ky.ghi(phien, ai, 'chuyen', DOI_TUONG, h.id, truoc={'trang_thai': truoc}, sau={'trang_thai': h.trang_thai, 'ly_do': ly_do},
                    dia_ban_id=dia_ban_id)
        phat(phien, 'sua', h)
        ket_qua.append({'id': h.id, 'ma': h.ma or '', 'thon': h.thon, 'ket_qua': h.trang_thai, 'ghi_chu': ly_do})
    cac_viec = []
    for thon, ds in theo_thon.items():
        v = xep_viec_ocr(phien, ai, dia_ban_id, thon, 'gcn', 'tiep_nhan',
                         [{'id': h.id, 'ma': h.ma, 'tep': [{'ten': t['ten'], 'sha256': t['sha256']} for t in h.chuyen['tep']]} for h in ds])
        for h in ds:
            h.chuyen = {**h.chuyen, 'viec_id': v.id}
        cac_viec.append({'id': v.id, 'thon': thon, 'so_ho_so': len(ds)})
    return {'ket_qua': ket_qua, 'viec': cac_viec}


# ------------------------------------------------------------------------------------------------------------ thu hồi
def _b4():
    """scripts/4_ocr_processor.py (merge_manifest / merge_total_result) — chỉ nạp khi thu hồi hồ sơ đã OCR."""
    import importlib.util
    loi()
    ten = 'banin_buoc_4'
    if ten not in sys.modules:
        spec = importlib.util.spec_from_file_location(ten, GOC_DU_AN / 'scripts' / '4_ocr_processor.py')
        m = importlib.util.module_from_spec(spec)
        sys.modules[ten] = m
        spec.loader.exec_module(m)
    return sys.modules[ten]


def go_ket_qua_ocr(phien, dia_ban_id, ma, phien_ocr, ghi_chu, lan):
    """Gỡ kết quả OCR của mã khỏi một phiên OCR trong CSDL — như core/go_phien.remove_record_from_sessions của trang trên máy: mọi dòng rà soát của mã đặt
    "Loại bỏ" (dòng chưa có ghi chú người kiểm thì ghi lý do; ID dòng giữ nguyên nên lần OCR sau đánh số tiếp), bản ghi hồ sơ (JSON +
    PDF đã OCR) bỏ khỏi phiên để chuyển lại cùng mã không bị báo trùng và Bước 4 OCR lại như hồ sơ mới, manifest / tổng kết bỏ phần của
    hồ sơ. → {'phien', 'row_count'} | None khi phiên không có gì của mã."""
    config = loi()[0]
    from trung_tam.ra_soat import loi as loi_rs
    review = loi_rs()[1]
    khoa = config.dossier_code_key(ma)
    po = phien.execute(select(M.PhienOcr).where(M.PhienOcr.dia_ban_id == dia_ban_id, M.PhienOcr.ma == phien_ocr)
                       .with_for_update()).scalar()
    if po is None:
        return None
    so_dong = 0
    with lich_su.voi_nguon(phien, 'thu_hoi'):              # chỉ đoạn này: gỡ thường là một phần của tuyến tay (sửa / hủy đơn, gửi lại trang)
        for bg in phien.execute(select(M.RaSoatDong).where(M.RaSoatDong.phien_ocr_id == po.id).with_for_update()).scalars():
            if config.dossier_code_key(bg.ma_ho_so) != khoa or bg.trang_thai == review.STATUS_REJECTED:
                continue
            bg.trang_thai = review.STATUS_REJECTED
            if not bg.ghi_chu:
                bg.ghi_chu = ghi_chu
            bg.phien_ban, bg.sua_luc = bg.phien_ban + 1, func.now()
            so_dong += 1
    hs = [x for x in phien.execute(select(M.HoSo).where(M.HoSo.phien_ocr_id == po.id)).scalars() if config.dossier_code_key(x.ma) == khoa]
    if not so_dong and not hs:
        return None
    ket_qua = hs[0].ket_qua if hs else None
    for x in hs:
        phien.delete(x)
    if isinstance(po.manifest, dict):
        b4 = _b4()
        from ocr import ingest
        cu = po.manifest
        mf = b4.merge_manifest(cu, [], [], po.ma, cu.get('don_vi') or '', cu.get('nguon') or '', cu.get('moi_truong') or {}, run_info=lan,
                             set_code={khoa})
        mf['thu_muc'], mf['dia_ban'] = cu.get('thu_muc') or '', cu.get('dia_ban') or mf.get('dia_ban')
        if cu.get('loai'):
            mf['loai'] = cu['loai']
        if isinstance(po.tong_ket, dict):
            tk_cu = po.tong_ket
            entries = b4._from_dict(mf['files'])
            luc = datetime.now()
            giu = {k: tk_cu[k] for k in ('don_vi', 'loai', 'ma_xa') if k in tk_cu}
            po.tong_ket = b4.merge_total_result(tk_cu, po.ma, entries, ingest.group_by_dossier(entries), [],
                                          {'ho_so': 0, **{k: 0 for k in b4.PAGE_KEYS}}, tk_cu.get('moi_truong') or {}, luc, luc, {}, set(),
                                          lan, giu, dossier_redo=[ket_qua] if isinstance(ket_qua, dict) else ())
        po.manifest = mf
    phien.flush()
    dong_bo.phat(phien, 'nhap', 'ra_soat_bang', po.id, dia_ban_id, {'phien_ocr_id': po.id, 'phien': po.ma, 'go_ho_so': ma,
                                                                    'so_dong': so_dong})
    return {'phien': po.ma, 'so_dong': so_dong}


def thu_hoi(phien, ai, h, tu_dong=False):
    """Thu hồi hồ sơ ĐÃ CHUYỂN (kể cả đã OCR) về Chờ chuyển để sửa / chụp lại rồi chuyển lại — như /ho-so/thu-hoi của trang Tiếp nhận
    trên máy: việc OCR còn chờ thì bỏ hồ sơ khỏi việc (hết hồ sơ thì hủy việc); máy thợ đang OCR thôn đó → 409 dang_ocr; đã OCR thì gỡ
    PDF khỏi hồ sơ quét của thôn và gỡ kết quả OCR khỏi phiên (go_ket_qua_ocr). Ảnh trang đã dọn → 409. tu_dong: điện thoại gửi / xóa
    trang hồ sơ đã chuyển (_mo_cho_dien_thoai) — câu lỗi và ghi chú dòng rà soát nói rõ."""
    config, ingest, _, _, _ = loi()
    kiem_xoa(ai, h, 'thu hồi hồ sơ đã chuyển để sửa tiếp' if tu_dong else 'thu hồi')
    if h.trang_thai != 'da_chuyen':
        raise LoiApi(409, 'chua_chuyen', f'Hồ sơ đang {TEN_TRANG_THAI[h.trang_thai].lower()} — chỉ thu hồi hồ sơ Đã chuyển.')
    cu = dict(h.chuyen or {})
    if cu.get('don_anh'):
        raise LoiApi(409, 'da_don_anh', 'Ảnh trang của hồ sơ này đã được dọn — không ' + ('sửa' if tu_dong else 'thu hồi')
                     + ' được; chụp hồ sơ mới.')
    khoa_v = khoa_ocr(h.thon, 'gcn')
    dang = khoa_v and _viec_mo(phien, h.dia_ban_id, khoa_v, khoa_hang=True)
    if dang and dang.trang_thai == 'dang_lam':
        t = cap_dia_ban._config().village_owner(cap_dia_ban.cap_xa_id(phien, h.dia_ban_id))
        raise LoiApi(409, 'dang_ocr', f'Hồ sơ đã chuyển, {t} {h.thon} đang chạy OCR — chờ xong rồi '
                     + ('gửi lại phần sửa.' if tu_dong else 'thu hồi.'), thon=[h.thon])
    v = phien.execute(select(M.Viec).where(M.Viec.id == cu['viec_id']).with_for_update()).scalar() if cu.get('viec_id') else None
    ket = {'luc': datetime.now(GIO_VN).isoformat(timespec='seconds'), 'viec_id': cu.get('viec_id'), 'phien': []}
    if v is not None and v.trang_thai == 'cho' and not (v.tham_so or {}).get('don_vi'):
        ts = dict(v.tham_so)
        ts['ho_so'] = [x for x in ts.get('ho_so') or () if x.get('id') != h.id]
        if ts['ho_so']:
            v.tham_so = ts
            viec._phat(phien, v, 'sua')
        else:
            viec.huy(phien, v.id)
        ket['bo_khoi_viec'] = True
    elif h.ma:
        khoa = config.dossier_code_key(h.ma)
        try:
            don_vi = config.unit_name(h.thon)
        except ValueError:
            don_vi = None
        if don_vi:
            from trung_tam import ho_so_quet as HQ
            bo = [(d, sha) for d, (sha, _) in HQ.doc(phien, h.dia_ban_id, 'gcn', don_vi).items()
                  if '/' in d and config.dossier_code_key(d.split('/', 1)[0]) == khoa]
            if bo:
                ket['ho_so_quet'] = HQ.ap_doi(phien, h.dia_ban_id, 'gcn', don_vi, bo, [], ai.nguoi.id)
                dong_bo.phat(phien, 'sua', 'ho_so_quet', h.dia_ban_id, h.dia_ban_id, {'loai': 'gcn', 'don_vi': don_vi, **ket['ho_so_quet']})
        try:
            ten_phien = config.ocr_session_of(h.thon)
        except ValueError:
            ten_phien = None
        if ten_phien:
            luc = datetime.now(GIO_VN)
            ghi_chu = (f'Điện thoại gửi phần sửa {luc:%d/%m/%Y %H:%M} — tự thu hồi, hồ sơ chuyển và OCR lại' if tu_dong else
                       f'Thu hồi ở trang Tiếp nhận hồ sơ {luc:%d/%m/%Y %H:%M} — hồ sơ được sửa / chụp lại rồi chuyển và OCR lại')
            lan = {'thoi_gian': luc.isoformat(timespec='seconds'), 'go_ho_so': h.ma, 'ly_do': ghi_chu}
            g = go_ket_qua_ocr(phien, h.dia_ban_id, h.ma, ten_phien, ghi_chu, lan)
            if g:
                ket['phien'].append(g)
    h.trang_thai, h.chuyen = 'cho_chuyen', {'ly_do': '', 'thu_hoi': ket, 'truoc': {k: cu.get(k) for k in ('luc', 'viec_id') if k in cu}}
    _sua(h)
    nhat_ky.ghi(phien, ai, 'thu_hoi', DOI_TUONG, h.id, truoc={'trang_thai': 'da_chuyen', 'chuyen': cu}, sau={'thu_hoi': ket},
                dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)
    return ket


# ------------------------------------------------------------------------------------------------------------ dọn ảnh cũ
NGAY_GIU_ANH = 30


def don_anh(phien, ai, dia_ban_id, truoc_ngay, ids=None):
    """Dọn ảnh trang của hồ sơ đã chuyển / đã hủy nhận TRƯỚC truoc_ngay (như "Dọn ảnh cũ" của trang Tiếp nhận trên máy — may_chu/
    don_vung_cho): PDF đã ghép lúc chuyển + kết quả OCR giữ nguyên, chỉ bỏ ảnh từng trang. Hồ sơ giữ lại (mã, thôn, ngày, lần chuyển)
    với chuyen.don_anh; không thu hồi được nữa. → (tóm tắt, [sha256 có thể xóa khỏi kho]) — bên gọi xóa tệp SAU khi ghi xong. ai=None:
    tự dọn theo hạn lưu (trung_tam/han_luu.py) — mọi hồ sơ, nhật ký không người; ids: chỉ các hồ sơ này (han_luu đã lọc tệp đã lên
    Drive, lúc chuyển / hủy)."""
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == dia_ban_id, M.TnHoSo.ngay < truoc_ngay,
                                               M.TnHoSo.trang_thai.in_(XONG)).with_for_update()).scalars().all()
    cac = [h for h in cac if (ai is None or xoa_duoc(ai, h)) and (ids is None or h.id in ids)]          # nhân viên dọn ảnh hồ sơ của chính mình (xóa ảnh = như xóa)
    trang_cua = cac_trang(phien, [h.id for h in cac])
    luc = datetime.now(GIO_VN).isoformat(timespec='seconds')
    tep, so_ho_so, so_trang = set(), 0, 0
    for h in cac:
        if not trang_cua[h.id]:
            continue
        for t in trang_cua[h.id]:
            tep.add(t.tep_id)
            phien.delete(t)
        so_ho_so, so_trang = so_ho_so + 1, so_trang + len(trang_cua[h.id])
        h.chuyen = {**(h.chuyen or {}), 'don_anh': luc}
        _sua(h)
        phat(phien, 'sua', h)
    phien.flush()
    xoa = []
    for tid in tep:                                    # tệp còn chỗ khác dùng (GT chép sang hồ sơ khác, hồ sơ chưa dọn…) thì giữ
        t = phien.get(M.Tep, tid)
        if t is None:
            continue
        lop = phien.begin_nested()
        try:
            phien.delete(t)
            phien.flush()
            lop.commit()
            xoa.append(t.sha256)
        except Exception:
            lop.rollback()
    tom = {'truoc_ngay': truoc_ngay.isoformat(), 'ho_so': so_ho_so, 'trang': so_trang, 'tep_xoa': len(xoa)}
    nhat_ky.ghi(phien, ai, 'don_anh', DOI_TUONG, None, sau=tom, dia_ban_id=dia_ban_id)
    return tom, xoa
