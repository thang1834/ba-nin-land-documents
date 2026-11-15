"""Tiếp nhận hồ sơ quét trên máy chủ trung tâm (GĐ6) — thay vùng chờ tiep_nhan/<ngày>/ của máy chủ tiếp nhận 8510 (scripts/may_chu/).
Điện thoại Bá Nin Quét và app ở bất cứ đâu gửi hồ sơ GCN / GT vào đây, không cần máy quản trị bật.

Một bộ quy tắc với máy chủ 8510 (không viết lại): chuẩn hóa ảnh + lời nhắc chất lượng (may_chu/anh.py: chuan_hoa_anh, cham_anh), mã dùng
được làm thư mục (ocr/ingest.ma_tu_thu_muc), phần còn thiếu theo số trang (may_chu/kho_tam.thieu), kiểm lô ba mức (may_chu/kiem_lo.py),
ghép PDF lúc chuyển (ocr/ingest.ghep_pdf), khóa so mã (config.khoa_ma_ho_so). JSON một hồ sơ (`ra_ho_so`) cùng tên trường với
`GET /api/ho-so/{id}` của 8510 (`id`, `thon`, `ma`, `can_kiem`, `trang_thai`, `ten_trang_thai`, `rev`, `mo_lai`, `thieu`, `trang`…) để
hàng gửi của Bá Nin Quét (BaNinSync) dùng nguyên được — `rev` là `phien_ban` của bản ghi.

Trạng thái: dang_chup → (Hoàn tất) cho_chuyen → (Chuyển) da_chuyen | trung | loi_chuyen; hủy được khi chưa chuyển. Sửa mã / đổi thôn đưa
hồ sơ trung / lỗi chuyển về cho_chuyen. Chuyển = ghép "<Mã> - GCN.pdf", "<Mã> - GT.pdf" vào kho tệp rồi xếp một việc OCR mỗi thôn cho máy
thợ (GĐ5) — máy thợ tải hai PDF về dau_vao/ho_so_quet/<thôn>/<Mã>/ và chạy Bước 4 như hồ sơ quét thường."""

import hashlib
import io
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import dong_bo, nhat_ky, viec
from trung_tam import mo_hinh as M
from trung_tam.kho_tep import KhongCoTep
from trung_tam.loi import DU_LIEU_SAI, KHONG_CO, LoiApi

GOC_DU_AN = Path(__file__).resolve().parent.parent
GIO_VN = timezone(timedelta(hours=7))            # ngày nhận / giờ hiện trên trang theo giờ Việt Nam, không theo múi giờ máy chủ
DOI_TUONG = 'tn_ho_so'
LOAI_VIEC_OCR = 'ocr'                            # việc OCR cho máy thợ (GĐ5) — tham_so: nguon, loai_ho_so, thon, ho_so [{id, ma, tep}];
                                                 # khoa_trung 'ocr:<mã phiên>' (khoa_ocr)
TEN_TRANG_THAI = {'dang_chup': 'Đang chụp', 'cho_chuyen': 'Chờ chuyển', 'trung': 'Trùng mã', 'loi_chuyen': 'Lỗi chuyển',
                  'da_chuyen': 'Đã chuyển', 'huy': 'Đã hủy'}
CHO = ('cho_chuyen', 'trung', 'loi_chuyen')      # đã Hoàn tất, chưa chuyển
XONG = ('da_chuyen', 'huy')


def loi():
    """→ (config, ingest, anh, kho_tam, kiem_lo) của scripts/ — mã dùng chung với máy chủ tiếp nhận 8510."""
    duong = str(GOC_DU_AN / 'scripts')
    if duong not in sys.path:
        sys.path.insert(0, duong)
    import config
    from may_chu import anh, kho_tam, kiem_lo
    from ocr import ingest
    return config, ingest, anh, kho_tam, kiem_lo


def hom_nay():
    return datetime.now(GIO_VN).date()


def _gio(luc):
    return luc.astimezone(GIO_VN).strftime('%H:%M') if luc else ''


# ------------------------------------------------------------------------------------------------------------ đọc / JSON
def ra_trang(t):
    return {'id': t.id, 'loai': t.loai, 'stt': t.stt, 'rong': t.rong, 'cao': t.cao, 'xoay': t.xoay, 'canh_bao': list(t.canh_bao or [])}


def dict_kiem(h, trang):
    """Hồ sơ ở dạng ho_so.json mà may_chu/kiem_lo.py + kho_tam.thieu đọc."""
    return {'id': h.id, 'ma': h.ma or '', 'trang_thai': h.trang_thai, 'can_kiem': h.can_kiem, 'ly_do_kiem': h.ly_do_kiem,
            'thon': h.thon, 'tao_luc': h.tao_luc.astimezone(GIO_VN).isoformat() if h.tao_luc else '', 'chuyen': h.chuyen or {},
            'trang': [{'loai': t.loai, 'stt': t.stt, 'canh_bao': list(t.canh_bao or [])} for t in trang]}


def ra_ho_so(h, trang, ai=None, kiem=None):
    """JSON một hồ sơ — cùng trường với GET /api/ho-so/{id} của 8510, thêm phần trang Tiếp nhận cần."""
    _, _, _, KT, KL = loi()
    so = {l: sum(1 for t in trang if t.loai == l) for l in M.LOAI_TRANG}
    kq = {'id': h.id, 'dia_ban_id': h.dia_ban_id, 'ngay': h.ngay.isoformat(), 'thon': h.thon, 'ma': h.ma, 'ma_goi_y': None,
          'can_kiem': h.can_kiem, 'ly_do_kiem': h.ly_do_kiem, 'ma_nguon': h.ma_nguon, 'trang_thai': h.trang_thai,
          'ten_trang_thai': TEN_TRANG_THAI.get(h.trang_thai, h.trang_thai), 'rev': h.phien_ban, 'phien_ban': h.phien_ban,
          'mo_lai': h.mo_lai, 'thieu': KT.thieu(dict_kiem(h, trang)), 'so_trang': so, 'gt_chep_tu': h.gt_chep_tu,
          'trang': [ra_trang(t) for t in trang], 'thiet_bi': {'ten': h.ten_thiet_bi}, 'gio': _gio(h.tao_luc),
          'tao_luc': h.tao_luc.isoformat() if h.tao_luc else None, 'chuyen': h.chuyen}
    if ai is not None:
        kq['cua_toi'] = h.nguoi_dung_id == ai.nguoi.id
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
    h = phien.execute(cau.with_for_update() if khoa else cau).scalar()
    if h is None:
        raise LoiApi(404, KHONG_CO, 'Không có hồ sơ tiếp nhận này (có thể đã bị xóa).')
    return h


def kiem_ngay(cac, trang_cua):
    """{id: [(mức, câu)]} của kiem_lo cho các hồ sơ của MỘT ngày (hồ sơ đã Hoàn tất chưa chuyển)."""
    _, _, _, _, KL = loi()
    return KL.kiem_lo([dict_kiem(h, trang_cua[h.id]) for h in cac])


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


def tao(phien, ai, dia_ban_id, thon):
    co = phien.execute(select(M.Thon.ten).where(M.Thon.dia_ban_id == dia_ban_id, M.Thon.ten == thon)).scalar()
    if co is None:
        raise LoiApi(422, DU_LIEU_SAI, f'Thôn "{thon}" không có trong danh sách thôn của địa bàn.', truong='thon')
    h = M.TnHoSo(dia_ban_id=dia_ban_id, ngay=hom_nay(), thon=thon, nguoi_dung_id=ai.nguoi.id, thiet_bi_id=ai.thiet_bi.id,
                 ten_thiet_bi=ai.thiet_bi.ten)
    phien.add(h)
    phien.flush()
    phien.refresh(h)
    nhat_ky.ghi(phien, ai, 'them', DOI_TUONG, h.id, sau={'thon': thon}, dia_ban_id=dia_ban_id)
    phat(phien, 'them', h)
    return h


def tep_id(phien, sha256, co):
    """id dòng `tep` của nội dung này (thêm nếu chưa có; hai yêu cầu cùng lúc không trùng)."""
    phien.execute(pg_insert(M.Tep).values(sha256=sha256, co=co).on_conflict_do_nothing(index_elements=['sha256']))
    return phien.execute(select(M.Tep.id).where(M.Tep.sha256 == sha256)).scalar_one()


def _danh_so(phien, ho_so_id, loai):
    """stt 1..n liên tục cho trang của một loại (sau xóa / thay)."""
    for i, t in enumerate(phien.execute(select(M.TnTrang).where(M.TnTrang.ho_so_id == ho_so_id, M.TnTrang.loai == loai)
                                        .order_by(M.TnTrang.stt, M.TnTrang.id)).scalars(), 1):
        t.stt = i
    phien.flush()


def _phai_dang_chup(h):
    if h.trang_thai != 'dang_chup':
        raise LoiApi(409, 'khong_dang_chup', f'Hồ sơ đang ở trạng thái "{TEN_TRANG_THAI[h.trang_thai]}" — chỉ thêm / bớt trang khi hồ sơ '
                                             'đang chụp (bấm Mở lại để chụp bổ sung).')


def nhan_trang(phien, kho, ai, h, loai, du_lieu, op=None, thay=None):
    """Một trang ảnh điện thoại gửi → (TnTrang, đã có từ trước). `op` gửi lại → trả trang lần trước, không thêm; `thay` = id trang cũ
    (chụp lại): trang mới vào đúng chỗ trang cũ nếu cùng loại."""
    _, _, anh, _, _ = loi()
    if op:
        cu = phien.execute(select(M.TnTrang).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.op == op)).scalar()
        if cu is not None:
            return cu, True
    _phai_dang_chup(h)
    try:
        jpeg, rong, cao = anh.chuan_hoa_anh(du_lieu)
    except (anh.AnhKhongHopLe, anh.AnhQuaLon, anh.AnhHong) as e:
        raise LoiApi(422, 'anh_sai', str(e), truong='anh') from None
    canh_bao = anh.cham_anh(jpeg, loai, rong, cao)
    sha = hashlib.sha256(jpeg).hexdigest()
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
    t = M.TnTrang(ho_so_id=h.id, loai=loai, stt=stt, tep_id=tid, rong=rong, cao=cao, canh_bao=canh_bao, op=op or None)
    phien.add(t)
    phien.flush()
    phien.refresh(t)
    _sua(h)
    nhat_ky.ghi(phien, ai, 'them_trang', DOI_TUONG, h.id, sau={'trang': t.id, 'loai': loai, 'stt': stt, 'thay': thay},
                dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)
    return t, False


def xoa_trang(phien, ai, h, trang_id):
    t = phien.get(M.TnTrang, trang_id)
    if t is None or t.ho_so_id != h.id:
        raise LoiApi(404, KHONG_CO, 'Trang này không còn trong hồ sơ.')
    if h.trang_thai in XONG:
        raise LoiApi(409, 'khong_dang_chup', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không xóa trang được.')
    if h.trang_thai != 'dang_chup' and t.loai == 'GCN':
        con = phien.execute(select(func.count()).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.loai == 'GCN')).scalar_one()
        if con <= 1:
            raise LoiApi(422, 'can_gcn', 'Hồ sơ đã Hoàn tất phải còn ít nhất một trang GCN.')
    truoc = {'trang': t.id, 'loai': t.loai, 'stt': t.stt}
    phien.delete(t)
    phien.flush()
    _danh_so(phien, h.id, truoc['loai'])
    _sua(h)
    nhat_ky.ghi(phien, ai, 'xoa_trang', DOI_TUONG, h.id, truoc=truoc, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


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


def dat_ma(phien, ai, h, ma, boi):
    """boi: 'dien_thoai' (seri điện thoại đọc / người gõ trên điện thoại) | 'tay' (người kiểm trên trang Tiếp nhận)."""
    config, ingest, _, KT, _ = loi()
    sach = ingest.ma_tu_thu_muc(ma or '')
    if not sach:
        raise LoiApi(422, DU_LIEU_SAI, KT.LOI_MA, truong='ma')
    if h.trang_thai in XONG:
        raise LoiApi(409, 'da_chuyen', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không đổi mã ở đây được.')
    truoc = {'ma': h.ma, 'trang_thai': h.trang_thai}
    h.ma, h.khoa_ma, h.ma_nguon, h.can_kiem, h.ly_do_kiem = sach, config.khoa_ma_ho_so(sach), boi, False, ''
    if h.trang_thai in ('trung', 'loi_chuyen'):
        h.trang_thai = 'cho_chuyen'
    _sua(h)
    nhat_ky.ghi(phien, ai, 'sua_ma', DOI_TUONG, h.id, truoc=truoc, sau={'ma': sach, 'trang_thai': h.trang_thai}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def doi_thon(phien, ai, h, thon):
    if phien.execute(select(M.Thon.id).where(M.Thon.dia_ban_id == h.dia_ban_id, M.Thon.ten == thon)).scalar() is None:
        raise LoiApi(422, DU_LIEU_SAI, f'Thôn "{thon}" không có trong danh sách thôn của địa bàn.', truong='thon')
    if h.trang_thai in XONG:
        raise LoiApi(409, 'da_chuyen', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không đổi thôn ở đây được.')
    truoc = h.thon
    h.thon = thon
    if h.trang_thai in ('trung', 'loi_chuyen'):
        h.trang_thai = 'cho_chuyen'
    _sua(h)
    nhat_ky.ghi(phien, ai, 'doi_thon', DOI_TUONG, h.id, truoc={'thon': truoc}, sau={'thon': thon}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def hoan_tat(phien, ai, h):
    if h.trang_thai in CHO:
        return                                   # gửi lại lệnh Hoàn tất: không đổi gì
    _phai_dang_chup(h)
    if not phien.execute(select(func.count()).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.loai == 'GCN')).scalar_one():
        raise LoiApi(422, 'can_gcn', 'Chưa có trang GCN — chụp bìa GCN trước khi Hoàn tất.')
    h.trang_thai, h.hoan_tat_luc, h.mo_lai = 'cho_chuyen', func.now(), False
    if not h.ma:
        h.can_kiem = True
    _sua(h)
    nhat_ky.ghi(phien, ai, 'hoan_tat', DOI_TUONG, h.id, sau={'ma': h.ma}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def mo_lai(phien, ai, h):
    if h.trang_thai in XONG:
        raise LoiApi(409, 'da_chuyen', f'Hồ sơ đã {TEN_TRANG_THAI[h.trang_thai].lower()} — không mở lại được.')
    truoc = h.trang_thai
    h.trang_thai, h.mo_lai = 'dang_chup', True
    _sua(h)
    nhat_ky.ghi(phien, ai, 'mo_lai', DOI_TUONG, h.id, truoc={'trang_thai': truoc}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def huy(phien, ai, h):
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
    """Hồ sơ lấy được GT cho h (như KhoTam.nguon_gt của 8510): cùng địa bàn, cùng ngày, chưa hủy, có trang GT, không phải chính nó —
    của mọi điện thoại, mới nhất trước."""
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == h.dia_ban_id, M.TnHoSo.ngay == h.ngay, M.TnHoSo.id != h.id,
                                               M.TnHoSo.trang_thai != 'huy').order_by(M.TnHoSo.tao_luc.desc(), M.TnHoSo.id.desc())).scalars().all()
    trang_cua = cac_trang(phien, [x.id for x in cac])
    return [ra_khac(x, trang_cua[x.id], ai) for x in cac if any(t.loai == 'GT' for t in trang_cua[x.id])]


def chep_gt(phien, ai, h, nguon_id):
    """Dùng GT của hồ sơ khác (một chủ nhiều GCN cùng một CCCD — như KhoTam.chep_gt của 8510): mọi trang GT của nguồn thành trang GT
    của h, cùng tệp trong kho (kho tệp theo sha256 nên không chép byte), giữ thứ tự, độ xoay, lời nhắc; ghi gt_chep_tu. Gửi lại với cùng
    nguồn (mất mạng) → không chép lần hai. Từ chối khi h không đang chụp / đã có GT, nguồn là chính nó / khác ngày / khác địa bàn / đã
    hủy / không có GT."""
    co_gt = phien.execute(select(func.count()).where(M.TnTrang.ho_so_id == h.id, M.TnTrang.loai == 'GT')).scalar_one()
    if co_gt and h.gt_chep_tu == nguon_id:
        return
    _phai_dang_chup(h)
    if co_gt:
        raise LoiApi(409, 'da_co_gt', 'Hồ sơ này đã có trang GT — xóa các trang GT đang có trước nếu muốn dùng GT của hồ sơ khác.')
    if nguon_id == h.id:
        raise LoiApi(409, 'nguon_sai', 'Chọn một hồ sơ khác để lấy GT.')
    nguon = phien.get(M.TnHoSo, nguon_id)
    if nguon is None or nguon.dia_ban_id != h.dia_ban_id:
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
    h.gt_chep_tu = nguon_id
    phien.flush()
    _sua(h)
    nhat_ky.ghi(phien, ai, 'chep_gt', DOI_TUONG, h.id, sau={'nguon': nguon_id, 'so_trang': len(cac)}, dia_ban_id=h.dia_ban_id)
    phat(phien, 'sua', h)


def bo_sung(phien, ai, dia_ban_id):
    """Hồ sơ hôm nay đã Hoàn tất mà chưa chuyển (chờ chuyển / trùng mã / lỗi chuyển) của MỌI điện thoại — để chụp bổ sung không cần ai
    ở máy tính bấm Mở lại (như /api/ho-so/bo-sung của 8510): hồ sơ còn thiếu trước, rồi mới nhất trước."""
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == dia_ban_id, M.TnHoSo.ngay == hom_nay(),
                                               M.TnHoSo.trang_thai.in_(CHO)).order_by(M.TnHoSo.tao_luc.desc(), M.TnHoSo.id.desc())).scalars().all()
    trang_cua = cac_trang(phien, [x.id for x in cac])
    ds = [ra_khac(x, trang_cua[x.id], ai) for x in cac]
    return sorted(ds, key=lambda x: not x['thieu'])


# ------------------------------------------------------------------------------------------------------------ ảnh
def jpeg_trang(kho, phien, t, canh=None):
    """JPEG của một trang đã xoay theo `xoay` (và thu về cạnh `canh` nếu có). KhongCoTep khi tệp không còn trong kho."""
    from PIL import Image
    sha = phien.get(M.Tep, t.tep_id).sha256
    du_lieu = kho.mo(sha).read_bytes()
    if not t.xoay and not canh:
        return du_lieu
    im = Image.open(io.BytesIO(du_lieu))
    if t.xoay:
        im = im.rotate(-t.xoay, expand=True)          # xoay theo chiều kim đồng hồ
    if canh:
        im.thumbnail((canh, canh))
    ra = io.BytesIO()
    im.convert('RGB').save(ra, 'JPEG', quality=85 if canh else 92)
    return ra.getvalue()


# ------------------------------------------------------------------------------------------------------------ chuyển
def _da_co_ma(phien, dia_ban_id):
    """{khóa mã: câu} của mã đã có ở địa bàn: hồ sơ tiếp nhận đã chuyển + hồ sơ của các phiên OCR (trùng thì không chuyển)."""
    config = loi()[0]
    out = {}
    for ma, ten in phien.execute(select(M.HoSo.ma, M.PhienOcr.ma).join(M.PhienOcr, M.PhienOcr.id == M.HoSo.phien_ocr_id)
                                 .where(M.PhienOcr.dia_ban_id == dia_ban_id)):
        out.setdefault(config.khoa_ma_ho_so(ma), f'Mã {ma} đã OCR ở phiên {ten} — hồ sơ chụp trùng hoặc đọc sai mã')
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
            if config.MAY_CHU_LAM_RO_PDF:
                from may_chu import lam_ro
                anh = lam_ro.lam_ro_vao(anh, tam / f'_lam_ro_{loai}')
            ten = f'{h.ma} - {loai}.pdf'
            dich = tam / f'_{loai}.pdf'
            n = ingest.ghep_pdf(anh, dich)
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
        return 'ocr:' + (config.phien_ddk_cua if loai_ho_so == 'ddk' else config.phien_ocr_cua)(thon)
    except ValueError:
        return None


def _viec_mo(phien, dia_ban_id, khoa, khoa_hang=False):
    cau = select(M.Viec).where(M.Viec.dia_ban_id == dia_ban_id, M.Viec.khoa_trung == khoa, M.Viec.trang_thai.in_(viec.DANG_MO))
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
        raise LoiApi(409, 'dang_ocr', f'Thôn {", ".join(ban)} đang chạy OCR (hoặc đã có việc OCR khác chờ chạy) — chờ xong rồi chuyển.',
                     thon=ban)


def xep_viec_ocr(phien, ai, dia_ban_id, thon, loai_ho_so, nguon, ho_so):
    """Một việc OCR cho các hồ sơ vừa chuyển của một thôn → Viec. Phiên đã có việc của tiếp nhận / nhập đơn còn chờ → gộp hồ sơ vào việc
    đó (một phiên một việc OCR mở); việc đó vừa được máy thợ nhận → 409 dang_ocr (cả lượt chuyển hủy, bấm lại sau)."""
    khoa = khoa_ocr(thon, loai_ho_so)
    v = khoa and _viec_mo(phien, dia_ban_id, khoa, khoa_hang=True)
    if v:
        if not _gop_duoc(v, loai_ho_so):
            raise LoiApi(409, 'dang_ocr', f'Thôn {thon} vừa bắt đầu chạy OCR — chờ xong rồi chuyển.', thon=[thon])
        ts = dict(v.tham_so)
        co = {h.get('id') for h in ts['ho_so']}
        ts['ho_so'] = ts['ho_so'] + [h for h in ho_so if h['id'] not in co]
        v.tham_so = ts
        return viec._phat(phien, v, 'sua')
    return viec.tao(phien, ai.nguoi.id, dia_ban_id, LOAI_VIEC_OCR, tham_so={'nguon': nguon, 'loai_ho_so': loai_ho_so, 'thon': thon,
                                                                        'ho_so': ho_so}, khoa_trung=khoa)


def chuyen(phien, kho, ai, dia_ban_id, ngay, ca_chua_kiem=False, chi_id=None):
    """Chuyển hồ sơ chờ chuyển của MỘT ngày vào OCR → {ket_qua: [{id, ma, thon, ket_qua, ghi_chu}], viec: [...]}. Giữ khóa hàng mọi
    hồ sơ của ngày (FOR UPDATE) để hai người bấm Chuyển cùng lúc không chuyển một hồ sơ hai lần."""
    _, _, _, _, KL = loi()
    cac = phien.execute(select(M.TnHoSo).where(M.TnHoSo.dia_ban_id == dia_ban_id, M.TnHoSo.ngay == ngay)
                        .order_by(M.TnHoSo.id).with_for_update()).scalars().all()
    trang_cua = cac_trang(phien, [h.id for h in cac])
    kiem = kiem_ngay(cac, trang_cua)
    da_co = _da_co_ma(phien, dia_ban_id)
    duoc = [h for h in cac if h.trang_thai == 'cho_chuyen' and (chi_id is None or h.id in chi_id)
            and KL.chuyen_duoc(kiem.get(h.id, []), ca_chua_kiem)]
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
