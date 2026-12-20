"""Chia bảng rà soát cho nhiều người và gộp các bảng trả về — trên máy chủ trung tâm (16/11/2026; người dùng chốt GIỮ tính năng này
khi bảng nằm trong CSDL). Bản trên máy: ui/core/chia_gop_ra_soat.py + ui/api/routers/ra_soat_ocr_chia_gop.py (13/11/2026).

Dùng khi một phần hồ sơ phải giao cho người KHÔNG làm trên máy chủ (không có tài khoản, không có mạng): họ nhận một file ZIP, làm
bằng bản chỉ Rà soát trên máy mình, trả lại bảng `.xlsx`; người có quyền sửa nạp bảng đó vào đây, so ba chiều rồi ghi vào bảng chung.

Quy tắc không viết lại — lõi `core.chia_gop_ra_soat` (cg): kiểm bảng giao, lọc bảng + tab ẩn `_CHIA`, so ba chiều theo `ID dòng` × cột,
lựa chọn mặc định, dạng JSON cho màn hình Gộp. Khác bản trên máy ở nơi đọc / ghi:

- CHIA: bảng lúc chia dựng từ CSDL bằng `bo_chay.ghi_bang` (đúng file Bước 5 đọc) → `goc.xlsx`; cùng `chia.json` (như bản trên máy)
  nằm trong CÂY TỆP của địa bàn ở `dot/<phiên>/chia/<mã lần chia>/` (trung_tam/tep_dia_ban.py — không thêm bảng CSDL nào).
- FILE ZIP của từng phần KHÔNG lưu: dựng lúc tải (bảng đã lọc từ `goc.xlsx` + manifest / tổng kết + JSON và PDF hồ sơ lấy từ kho tệp) —
  ZIP chứa lại mọi PDF của phần đó, lưu thì kho tệp (và Drive giữ bản gốc) phình gấp đôi. Phát dạng LUỒNG (ke_hoach_zip → goi_zip.GoiZip):
  không file tạm trên đĩa máy chủ, phần nhiều GB tải thẳng xuống đĩa người dùng qua vé tải, đứt mạng thì tải tiếp được
  (routers/ra_soat_chia_gop.py).
- GỘP: bảng chính là các dòng `ra_soat_dong` hiện tại, đưa về đúng dạng đọc từ file (`bo_chay.dong_nhu_buoc_5`) để so với bảng trả về.
  Trên máy chủ người khác vẫn lưu trong lúc gộp, nên lúc GHI không đòi "bảng không đổi từ lúc so" như bản trên máy: khóa các dòng của
  bảng rồi kiểm TỪNG Ô — ô nào trong CSDL không còn giá trị lúc so thì giữ của người vừa sửa, báo lại; dòng đề xuất xóa mà vừa bị sửa
  thì không xóa. Mỗi dòng đổi có nhật ký trước / sau và sự kiện `ra_soat_dong` như một lần lưu thường (người đang mở bảng thấy ngay).
- Bảng trả về không có tab `_CHIA`: bản gốc chọn được là bảng chính hiện tại (so thẳng hai bảng) hoặc bảng lúc chia của một lần chia
  (máy chủ không có bản sao lưu file như trên máy)."""

import json
import shutil
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from trung_tam import bo_chay
from trung_tam.kiem_office import kiem_office_zip
from trung_tam import mo_hinh as M
from trung_tam import ra_soat as RS
from trung_tam import so_sach as SS
from trung_tam import tep_dia_ban as TDB

CAU_KHONG_DOC_DUOC = 'không đọc được — không phải bảng rà soát (thiếu tab Rà soát / cột ID dòng) hoặc file hỏng'


def loi():
    """→ (core.chia_gop_ra_soat, ocr.review, ocr.ingest) của mã dùng chung với giao diện trên máy."""
    _, review = RS.loi()
    from core import chia_gop_ra_soat as cg
    from ocr import ingest
    return cg, review, ingest


def thu_muc(po, ma_chia=''):
    """Đường dẫn trong cây tệp của địa bàn: dot/<phiên>/chia/[<mã lần chia>/]."""
    cg, _, _ = loi()
    return f'dot/{po.ma}/{cg.THU_MUC}/' + (f'{ma_chia}/' if ma_chia else '')


def _bay_gio():
    return datetime.now(SS.GIO_VN).replace(tzinfo=None)


def _nhap_noi_dung(kho, ten, noi_dung):
    """Đưa một nội dung (bytes) vào kho tệp → (sha256, số byte)."""
    with tempfile.TemporaryDirectory(prefix='banin_chia_') as tam:
        f = Path(tam) / ten
        f.write_bytes(noi_dung)
        sha256, co, _ = kho.nhap(f)
    return sha256, co


def _ra_xlsx(kho, sha256, thu_muc_tam):
    """Tệp trong kho (tên là sha256, không đuôi) → bản chép `goc.xlsx` trong thư mục tạm: openpyxl chỉ mở file có đuôi .xlsx."""
    cg, _, _ = loi()
    dich = Path(thu_muc_tam) / cg.TEP_GOC
    shutil.copyfile(kho.mo(sha256), dich)
    return dich


# ------------------------------------------------------------------------------------------------------------ chia
def cac_lan_chia(phien, kho, po):
    """Các lần chia của phiên (nội dung chia.json trong cây tệp, mới nhất trước), mỗi lần thêm '_goc': sha256 của goc.xlsx | None."""
    cg, _, _ = loi()
    tep = TDB.doc(phien, po.dia_ban_id, thu_muc(po))
    kq = []
    for duong in sorted(tep, reverse=True):
        if not duong.endswith('/' + cg.TEP_CHIA):
            continue
        try:
            c = json.loads(kho.mo(tep[duong]['sha256']).read_text(encoding='utf-8'))
        except Exception:                                  # noqa: BLE001 — tệp không còn trong kho / JSON hỏng: bỏ lần chia đó
            continue
        goc = tep.get(duong[:-len(cg.TEP_CHIA)] + cg.TEP_GOC)
        kq.append({**c, '_goc': goc['sha256'] if goc else None})
    return kq


def chia(phien, kho, ai, po, bang, giao):
    """Chia bảng `bang` của phiên thành các phần. giao: [(tên phần, [mã hồ sơ])] → nội dung chia.json. Giao sai → ValueError (câu cho
    người dùng, của cg._kiem_giao)."""
    cg, _, _ = loi()
    ban_ghi = RS.doc_bang(phien, po.id, bang)
    ds = cg._kiem_giao(giao, {b.ma_ho_so for b in ban_ghi})
    luc = _bay_gio()
    da_co = {c['id'] for c in cac_lan_chia(phien, kho, po)}
    ma_chia, n = luc.strftime('%Y%m%d_%H%M%S'), 1
    while ma_chia in da_co:
        n += 1
        ma_chia = f'{luc:%Y%m%d_%H%M%S}_{n}'
    with tempfile.TemporaryDirectory(prefix='banin_chia_') as tam:
        goc = Path(tam) / cg.TEP_GOC
        bo_chay.ghi_bang(phien, po, bang, goc, bo_chay.may_doc_cua_bang(phien, po, ban_ghi), ban_ghi)
        sha_goc, co_goc, _ = kho.nhap(goc)
    so_dong = Counter(b.ma_ho_so for b in ban_ghi)
    co_ho_so = set(phien.execute(select(M.HoSo.ma).where(M.HoSo.phien_ocr_id == po.id)).scalars())
    nguoi = [{'ten': ten, 'ma': ma, 'so_dong': sum(so_dong[m] for m in ma), 'zip': f'{po.ma}__{tep}.zip',
              'thieu_ho_so': [m for m in ma if m not in co_ho_so], 'gop': None} for ten, tep, ma in ds]
    kq = {'id': ma_chia, 'phien': po.ma, 'luc': luc.isoformat(timespec='seconds'), 'bang': bang, 'nguoi': nguoi}
    sha_chia, co_chia = _nhap_noi_dung(kho, cg.TEP_CHIA, json.dumps(kq, ensure_ascii=False, indent=1).encode('utf-8'))
    d = thu_muc(po, ma_chia)
    TDB.ghi(phien, po.dia_ban_id, [(d + cg.TEP_GOC, sha_goc, co_goc), (d + cg.TEP_CHIA, sha_chia, co_chia)], ai.nguoi.id if ai else None)
    return kq


def danh_dau_da_gop(phien, kho, ai, po, da_gop):
    """Ghi giờ gộp vào chia.json của các lần chia. da_gop: {(mã lần chia, tên phần)}."""
    cg, _, _ = loi()
    luc = _bay_gio().isoformat(timespec='seconds')
    for c in cac_lan_chia(phien, kho, po):
        if not any((c['id'], ng.get('ten')) in da_gop for ng in c.get('nguoi', [])):
            continue
        c = {k: v for k, v in c.items() if k != '_goc'}
        for ng in c['nguoi']:
            if (c['id'], ng.get('ten')) in da_gop:
                ng['gop'] = luc
        sha256, co = _nhap_noi_dung(kho, cg.TEP_CHIA, json.dumps(c, ensure_ascii=False, indent=1).encode('utf-8'))
        TDB.ghi(phien, po.dia_ban_id, [(thu_muc(po, c['id']) + cg.TEP_CHIA, sha256, co)], ai.nguoi.id if ai else None)


def ke_hoach_zip(phien, kho, po, dia_ban, lan, ten_phan):
    """Nội dung file ZIP của một phần — cùng tệp và đường dẫn bên trong như bản trên máy (cg.chia_phien): giải nén vào thư mục cài bản
    chỉ Rà soát là mở được. → ([(đường dẫn, bytes | (sha256, số byte))] cho goi_zip.GoiZip, [tên file không còn trong kho]). Phần /
    bảng gốc không có → KeyError. Mọi thứ cần CSDL đọc ở đây; lúc phát gói chỉ đọc kho tệp."""
    cg, _, ingest = loi()
    cfg, _, _ = SS.loi()
    ng = next((n for n in lan.get('nguoi', []) if n.get('ten') == ten_phan), None)
    if ng is None or not lan.get('_goc'):
        raise KeyError(ten_phan)
    td = cfg.thu_muc_dot(po.ma, dot_dir=Path('dot'))                       # chỉ lấy tên file manifest / tổng kết
    tien_to = f'data/{dia_ban.ma}/dot/{po.ma}'
    dau = {'id': lan['id'], 'phien': po.ma, 'nguoi': ng['ten'], 'luc': lan.get('luc'), 'bang': lan['bang']}
    with tempfile.TemporaryDirectory(prefix='banin_chia_') as tam:
        bang = Path(tam) / 'bang.xlsx'
        cg.loc_bang(_ra_xlsx(kho, lan['_goc'], tam), bang, ng['ma'], dau)
        muc = [(f'{tien_to}/{lan["bang"]}', bang.read_bytes())]
    for ten, noi_dung in ((td['MANIFEST'].name, po.manifest), (td['TONG_KET'].name, po.tong_ket)):
        if noi_dung is not None:
            muc.append((f'{tien_to}/{ten}', json.dumps(noi_dung, ensure_ascii=False).encode('utf-8')))
    thieu = []
    ho_so = phien.execute(select(M.HoSo).where(M.HoSo.phien_ocr_id == po.id, M.HoSo.ma.in_(ng['ma'])).order_by(M.HoSo.ma)).scalars().all()
    for hs in ho_so:
        d = f'{tien_to}/ho_so/{ingest.ten_thu_muc_ho_so(hs.ma)}'
        muc.append((f'{d}/{ingest.safe_stem(hs.ma)}.json', json.dumps(hs.ket_qua, ensure_ascii=False).encode('utf-8')))
        cac_tep = phien.execute(select(M.HoSoTep.ten, M.Tep.sha256, M.Tep.co).join(M.Tep, M.Tep.id == M.HoSoTep.tep_id)
                                .where(M.HoSoTep.ho_so_id == hs.id).order_by(M.HoSoTep.ten)).all()
        for ten, sha256, co in cac_tep:
            if kho.co(sha256):
                muc.append((f'{d}/{ten}', (sha256, co)))
            else:
                thieu.append(f'{hs.ma}/{ten}')
    return muc, thieu


# ------------------------------------------------------------------------------------------------------------ gộp: đọc
def doc_bang_tra_ve(du_lieu):
    """Một file .xlsx trả về (bytes, hoặc đường dẫn tệp tạm đuôi .xlsx — tuyến nap ghi thân ra đĩa theo khúc, #1029)
    → (dòng read_review(full=True), đầu chia | None). Không đọc được → ValueError (câu cho người dùng)."""
    kiem_office_zip(du_lieu)          # chặn zip-bomb trước khi openpyxl nạp vào RAM tiến trình API (#1028)
    cg, review, _ = loi()
    if isinstance(du_lieu, (str, Path)):
        try:
            return review.read_review(Path(du_lieu), full=True), cg.doc_dau_chia(Path(du_lieu))
        except SystemExit:
            raise ValueError(CAU_KHONG_DOC_DUOC) from None
        except Exception:                                  # noqa: BLE001 — không phải file xlsx
            raise ValueError(CAU_KHONG_DOC_DUOC) from None
    with tempfile.TemporaryDirectory(prefix='banin_gop_') as tam:
        f = Path(tam) / 'bang.xlsx'
        f.write_bytes(du_lieu)
        try:
            return review.read_review(f, full=True), cg.doc_dau_chia(f)
        except SystemExit:
            raise ValueError(CAU_KHONG_DOC_DUOC) from None
        except Exception:                                  # noqa: BLE001 — không phải file xlsx
            raise ValueError(CAU_KHONG_DOC_DUOC) from None


def doc_goc(kho, sha256):
    """Dòng của bảng lúc chia (goc.xlsx trong kho tệp)."""
    _, review, _ = loi()
    with tempfile.TemporaryDirectory(prefix='banin_gop_') as tam:
        return review.read_review(_ra_xlsx(kho, sha256, tam), full=True)


def dong_hien_tai(phien, po, bang, khoa=False):
    """Bảng chính lúc này → ([bản ghi], [dòng ở đúng dạng đọc từ file], {ID dòng: (bản ghi, dòng)}). khoa=True: giữ khóa mọi dòng của
    bảng tới hết giao dịch (lúc ghi kết quả gộp)."""
    cau = select(M.RaSoatDong).where(M.RaSoatDong.phien_ocr_id == po.id, M.RaSoatDong.bang == bang).execution_options(populate_existing=True)
    if khoa:
        cau = cau.with_for_update()
    ban_ghi = sorted(phien.execute(cau).scalars().all(), key=lambda b: b.id)           # thứ tự của bo_chay._dong_du_cot
    dong = bo_chay.dong_nhu_buoc_5(phien, po, bang, ban_ghi)
    return ban_ghi, dong, {b.ma_dong: (b, d) for b, d in zip(ban_ghi, dong)}


def ung_vien_goc(lan_chia):
    """Bản gốc chọn được cho bảng trả về không có tab `_CHIA`: bảng chính hiện tại (so thẳng hai bảng) + bảng lúc chia của từng lần."""
    cg, _, _ = loi()
    return [{'khoa': cg.NGUON_CHINH, 'nhan': 'Bảng chính hiện tại (so thẳng hai bảng)'}] + [
        {'khoa': f'chia:{c["id"]}', 'nhan': f'Bảng lúc chia {cg.gio_hien(c.get("luc"))}'} for c in lan_chia if c.get('_goc')]
