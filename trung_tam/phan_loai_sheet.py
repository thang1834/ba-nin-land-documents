"""Google Sheet "Danh sách phân loại" của một phiên Bước 1, CÓ PHỦ QUY CHỦ, tự cập nhật (21/11/2026 — người dùng: "có thêm nút để mở cái
danh sách phân loại ra nhé, tôi cần check 1 số thứ"; rồi "cách cập nhật data sheet phân loại, khi quy chủ trên bản đồ thì cũng ghi vào
danh sách phân loại", chọn làm Sheet tự cập nhật).

Danh sách phân loại = dot/<phiên>/phan_loai/PHAN_LOAI_DAT.xlsx trong cây tệp của địa bàn (Bước 1 trên máy chủ ghi vào — trung_tam/
buoc_1.py; Bước 1 chạy trên máy quản trị thì lệnh day_len đẩy file lên). Kho tệp đưa nó lên Drive dưới tên = sha256 nên không có chỗ cố
định để mở. Ở đây máy chủ giữ MỘT Google Sheet cho mỗi (địa bàn, phiên), cùng đường với Sheet Báo cáo ngày / Sổ theo dõi theo thôn
(trung_tam/bao_cao_drive.dong_bo_chung — thư mục `0. Bảng theo dõi` của xã, tên ở ten()), nhận ra bằng thuộc tính
`banin_pl_<sha1(phiên)[:16]>` = id địa bàn (mã phiên có thể có chữ có dấu — khóa thuộc tính chỉ dùng chữ hex).

Nội dung = file Bước 1 PHỦ quy chủ (trung_tam/phan_loai_phu.py, chạy ở tiến trình riêng): Tên chủ / Ghi chú / Thông tin chủ mới nhất của
từng thửa — quy chủ trên bản đồ máy chủ (quy_chu_sua), nhật ký quy chủ của máy quản trị đã đẩy (quy_chu_thua), phần trang Nhập đơn tự điền
— ghép theo từng cột, lúc sửa mới hơn thắng (ban_do.ghep_quy_chu, như trang Bản đồ); quy chủ mang TDP khác TDP của phiên thì bỏ (như
quy_chu.moi_nhat của chế độ máy). Ô có quy chủ chữ đỏ đậm, thêm tab "Quy chủ trên bản đồ". Thửa đã có hồ sơ (sổ theo dõi, sheet THEO
DÕI: đã nộp hồ sơ GCN/GT hoặc đơn ĐKĐĐ — ho_so) tô vàng cả dòng, cột Tên hồ sơ ghi mã hồ sơ. File Bước 1 trong kho tệp KHÔNG bị sửa: chạy lại
Bước 1 thì bản phủ dựng lại từ file mới, quy chủ vẫn giữ (nằm ở CSDL).

Khi nào cập nhật: dấu = sha256 file + quy chủ đang áp + hồ sơ của sổ (dau); dấu đổi mới dựng lại + tải lên (thay nội dung chính Sheet đó, giữ link).
- Luồng nền bat_dau(): mỗi CHU_KY giây, cho phiên Bước 1 mới nhất của từng TDP (bảng phan_loai_thua) CÓ file trong cây tệp — chưa có
  Sheet thì tạo luôn — và các phiên có người bấm Mở trong DA_MO_NGAY ngày qua (bảng phan_loai_da_mo). Lượt đó (luot) chạy được ngoài
  API: timer banin-phan-loai-sheet (trung_tam/lich_nen.py, KT-5) — timer đã bật thì luồng trong API thôi.
- Nút Mở danh sách phân loại (POST /dia-ban/{id}/buoc-1/google-sheet): đồng bộ ngay rồi trả link.
- Nút Tải về của file này ở trang Chạy bước Excel (GET …/tep/tai?phu_quy_chu=true): cùng bản phủ (ban_phu)."""

import hashlib
import json
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from trung_tam import ban_do as BDT
from trung_tam import bao_cao_drive as BCD
from trung_tam import buoc_2
from trung_tam import mo_hinh as M
from trung_tam import tep_dia_ban as TDB
from trung_tam import theo_doi as TD

LOG = logging.getLogger(__name__)
PHIEN_BAN = 2                   # đổi cách phủ (cột, tab, màu) thì tăng: mọi Sheet được dựng lại ở lượt sau
CHU_KY = 300                    # giây giữa hai lượt đồng bộ nền
HAN_PHU_GIAY = 900              # tiến trình phủ quá lâu (file rất lớn, máy quá tải) → bỏ lượt này
HAN_RUST_GIAY = 120             # như trên cho bản Rust (file Cẩm Lý vài giây): quá thì lùi về bản Python
PHU_RUST = '/opt/banin/rust/banin-phu-phan-loai'        # dua_len.py --rust đặt (docs/may-chu-trung-tam.md mục 9)
GOC = Path(__file__).resolve().parent.parent

DA_MO_NGAY = 7
_ban = {}                       # (id địa bàn, phiên) → (dấu, bytes xlsx đã phủ) — bản gần nhất, khỏi phủ lại khi không đổi
_khoa = threading.Lock()


def khoa(dot):
    return 'banin_pl_' + hashlib.sha1(dot.encode('utf-8'), usedforsecurity=False).hexdigest()[:16]  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- khóa/dấu định danh tương thích dữ liệu cũ (Drive/appProperties), không dùng cho bảo mật


def ten(ten_xa, dot='', tdp=None):
    """Tên Sheet của phiên `dot`; tdp: {phiên Bước 1 mới nhất: TDP} của địa bàn. Một TDP: `Danh sách phân loại — <xã>`; nhiều TDP thêm
    `— <TDP>`; phiên cũ (không còn là phiên mới nhất của TDP nào) thêm `— <phiên>`. muc_luc_drive sửa tên Sheet đang có theo đây."""
    goc = f'Danh sách phân loại — {ten_xa}'
    if not dot:
        return goc
    if dot not in (tdp or {}):
        return f'{goc} — {dot}'
    return f'{goc} — {tdp[dot] or dot}' if len(tdp) > 1 else goc


def cac_tdp(phien, db_id):
    """{phiên Bước 1 mới nhất của một TDP: TDP} của địa bàn."""
    return {p: t for p, t in phien.execute(select(M.PhanLoaiThua.phien, M.PhanLoaiThua.tdp).where(M.PhanLoaiThua.dia_ban_id == db_id)
                                           .distinct()) if p}


def duong(dot):
    """Đường dẫn danh sách phân loại của phiên trong cây tệp của địa bàn."""
    return buoc_2.duong_nguon(dot)


# ------------------------------------------------------------------------------------------------------------ quy chủ
def tdp_cua(phien, db_id, dot):
    """TDP của phiên Bước 1 trong bảng phan_loai_thua ('' khi phiên không còn ở đó / chưa gắn TDP → không lọc quy chủ theo TDP)."""
    return phien.execute(select(M.PhanLoaiThua.tdp).where(M.PhanLoaiThua.dia_ban_id == db_id, M.PhanLoaiThua.phien == dot)
                         .limit(1)).scalar_one_or_none() or ''


def quy_chu(phien, db_id, tdp=''):
    """(can, ngoai): quy chủ của địa bàn đang áp — {mã: {cột của COT_QUY_CHU: giá trị, 'Thời điểm': lúc sửa cuối}} cho thửa trong danh
    sách phân loại (lọc theo `tdp` như quy_chu.moi_nhat: quy chủ chưa gắn TDP coi là khớp) và cho thửa ngoài danh sách."""
    _, cfg, _ = BDT.loi()
    qt = dict(phien.execute(select(M.QuyChuThua.ma_to_thua, M.QuyChuThua.gia_tri).where(M.QuyChuThua.dia_ban_id == db_id)).all())
    qs = dict(phien.execute(select(M.QuyChuSua.ma_to_thua, M.QuyChuSua.gia_tri).where(M.QuyChuSua.dia_ban_id == db_id)).all())
    k = cfg.chuan_tdp(tdp) if tdp else ''

    def gon(d):
        return {**{c: str(d[c] or '') for c in BDT.COT_QUY_CHU if c in d}, 'Thời điểm': str(d.get('Thời điểm') or '')}
    can = {ma: gon(d) for ma, d in BDT.ghep_quy_chu(qt, qs).items()
           if not k or not d.get('TDP') or cfg.chuan_tdp(d['TDP']) == k}
    return can, {ma: gon(d) for ma, d in BDT.ghep_quy_chu(qt, qs, ngoai=True).items()}


def ho_so(phien, db_id):
    """{mã tờ-thửa: mã hồ sơ} thửa sổ theo dõi (sheet THEO DÕI) đã nộp hồ sơ GCN/GT hoặc đơn ĐKĐĐ (cờ da_nop_gcn / da_nop_don như hai ô
    lọc của trang Sổ theo dõi); mã = "Hồ sơ GCN/GT" và "Đơn ĐKĐĐ" khác rỗng nối "; " ('' khi đã nộp mà sổ không ghi mã)."""
    _, T = TD.loi()
    out = {}
    for ma, g in phien.execute(select(M.TheoDoiThua.ma_to_thua, M.TheoDoiThua.gia_tri).where(
            M.TheoDoiThua.dia_ban_id == db_id, M.TheoDoiThua.tab == T.TRACKER_SHEET,
            M.TheoDoiThua.da_nop_gcn | M.TheoDoiThua.da_nop_don)):
        out[ma] = '; '.join(dict.fromkeys(m for m in (str(g.get(T.HO_SO_GCN) or '').strip(), str(g.get(T.DON_DKDD) or '').strip()) if m))
    return out


def dau(sha256, can, ngoai, hs=None):
    """Dấu của bản phủ: file Bước 1 + quy chủ đang áp + hồ sơ của sổ + cách phủ."""
    return hashlib.sha256(json.dumps([PHIEN_BAN, sha256, can, ngoai, hs or {}], ensure_ascii=False, sort_keys=True)
                          .encode('utf-8')).hexdigest()


# ------------------------------------------------------------------------------------------------------------ dựng bản phủ
def _phu(kho, sha256, can, ngoai, hs):
    """bytes xlsx đã phủ — chạy ở tiến trình riêng (không giữ GIL của tiến trình API): nhị phân Rust (PHU_RUST; biến TRUNG_TAM_PHU_RUST trỏ
    chỗ khác, "0" = không dùng) khi có; không có hay lỗi thì trung_tam.phan_loai_phu. Hai bản ra cùng kết quả từng ô."""
    with tempfile.TemporaryDirectory(prefix='banin_pl_') as t:
        qc, ra = Path(t) / 'quy_chu.json', Path(t) / 'ra.xlsx'
        qc.write_text(json.dumps({'can': can, 'ngoai': ngoai, 'ho_so': hs}, ensure_ascii=False), encoding='utf-8')

        def chay(lenh, han):
            return subprocess.run([*lenh, str(kho.mo(sha256)), str(qc), str(ra)], cwd=GOC, capture_output=True, text=True, encoding='utf-8',
                                  errors='replace', timeout=han)
        rust = os.environ.get('TRUNG_TAM_PHU_RUST') or PHU_RUST
        if rust != '0' and os.path.isfile(rust):
            try:
                r = chay([rust], HAN_RUST_GIAY)
                if r.returncode == 0 and zipfile.is_zipfile(ra):
                    return ra.read_bytes()
                LOG.warning('Phủ danh sách phân loại bằng Rust hỏng (mã %s), dùng bản Python: %s', r.returncode, (r.stderr or '').strip()[-800:])
            except (OSError, subprocess.SubprocessError) as e:
                LOG.warning('Phủ danh sách phân loại bằng Rust hỏng, dùng bản Python: %s', type(e).__name__)
        r = chay([sys.executable, '-X', 'utf8', '-m', 'trung_tam.phan_loai_phu'], HAN_PHU_GIAY)
        if r.returncode != 0:
            raise RuntimeError(f'Phủ quy chủ lên danh sách phân loại hỏng: {(r.stderr or "").strip()[-800:]}')
        return ra.read_bytes()


def _lay_ban(kho, db_id, dot, sha256, d, can, ngoai, hs):
    k = (db_id, dot)
    with _khoa:
        c = _ban.get(k)
    if c and c[0] == d:
        return c[1]
    b = _phu(kho, sha256, can, ngoai, hs)
    with _khoa:
        _ban[k] = (d, b)
    return b


def ban_phu(kho, phien, db, dot, sha256):
    """bytes xlsx danh sách phân loại của phiên đã phủ quy chủ (nút Tải về)."""
    can, ngoai = quy_chu(phien, db.id, tdp_cua(phien, db.id, dot))
    hs = ho_so(phien, db.id)
    return _lay_ban(kho, db.id, dot, sha256, dau(sha256, can, ngoai, hs), can, ngoai, hs)


# ------------------------------------------------------------------------------------------------------------ đồng bộ
def dong_bo(dr, kho, phien, db, dot, sha256):
    """Sheet danh sách phân loại phiên `dot` của địa bàn `db` mang đúng file `sha256` (tệp trong kho tệp) phủ quy chủ hiện có → id
    Sheet. Đã đúng thì không dựng, không tải lại."""
    def ban():
        can, ngoai = quy_chu(phien, db.id, tdp_cua(phien, db.id, dot))
        hs = ho_so(phien, db.id)
        d = dau(sha256, can, ngoai, hs)
        return d, lambda: _lay_ban(kho, db.id, dot, sha256, d, can, ngoai, hs)
    return BCD.dong_bo_chung(phien.get_bind().engine, dr, khoa(dot), db.id, db.ten_xa, ten(db.ten_xa, dot, cac_tdp(phien, db.id)), ban)


def da_mo(phien, db_id, dot):
    """Ghi nhớ phiên vừa có người bấm Mở — luồng nền giữ Sheet đó theo kịp quy chủ."""
    luc = {'luc': func.clock_timestamp()}
    phien.execute(pg_insert(M.PhanLoaiDaMo).values(dia_ban_id=db_id, phien=dot, **luc)
                  .on_conflict_do_update(index_elements=['dia_ban_id', 'phien'], set_=luc))


def cac_phien(phien):
    """[(id địa bàn, phiên)] luồng nền đồng bộ: phiên Bước 1 mới nhất của từng TDP (phan_loai_thua) + các phiên vừa có người bấm Mở."""
    ds = {(d, p) for d, p in phien.execute(select(M.PhanLoaiThua.dia_ban_id, M.PhanLoaiThua.phien).distinct()).all() if p}
    ds |= {tuple(r) for r in phien.execute(select(M.PhanLoaiDaMo.dia_ban_id, M.PhanLoaiDaMo.phien).where(
        M.PhanLoaiDaMo.luc > func.clock_timestamp() - timedelta(days=DA_MO_NGAY)))}
    return sorted(ds)


def chay_mot_luot(app):
    """Đồng bộ mọi phiên của cac_phien có file trong cây tệp (chưa có Sheet thì tạo). Lỗi của một phiên không chặn phiên sau →
    {(id địa bàn, phiên): id Sheet | None}."""
    if getattr(app.state, 'drive_kho', None) is None or getattr(app.state, 'kho_tep', None) is None:
        return {}
    dr, kho = app.state.drive_kho(), app.state.kho_tep
    with app.state.nha_may_phien() as phien:
        ds = cac_phien(phien)
    out = {}
    for db_id, dot in ds:
        try:
            with app.state.nha_may_phien() as phien:
                db, r = phien.get(M.DiaBan, db_id), TDB.mot(phien, db_id, duong(dot))
                out[(db_id, dot)] = dong_bo(dr, kho, phien, db, dot, r[1]) if db is not None and r is not None else None
        except Exception:                       # Drive chậm / token hết hiệu lực / file hỏng: lượt sau thử lại
            LOG.warning('Không đưa được danh sách phân loại %s của địa bàn %s lên Google Sheet', dot, db_id, exc_info=True)
            out[(db_id, dot)] = None
    return out


def chay_rust():
    """BANIN_LENH_RUST có drive-sheet: lượt này do `banin-may-chu kho-drive sheet phan-loai` làm (cùng Sheet, cùng dấu, cùng sheet_nho —
    rust/README.md mục Đồng bộ Sheet) → mã thoát; None (tắt, nhường) → bản Python làm lượt này."""
    from trung_tam import kho_drive as KD
    return KD.chay_rust(['sheet', 'phan-loai'], lenh='drive-sheet')


def luot(app):
    """Một lượt nền: bản Rust (chay_rust) làm được thì thôi, không thì chay_mot_luot — luồng nền _vong và timer (`python -m
    trung_tam.lich_nen phan-loai-sheet`, KT-5) cùng gọi."""
    if chay_rust() != 0:
        chay_mot_luot(app)


def _vong(app):
    from trung_tam import lich_nen
    while True:
        time.sleep(CHU_KY)
        try:
            if app.state.nen.la_minh() and not lich_nen.da_bat_timer('phan-loai-sheet'):     # timer đã bật: lượt do nó chạy
                luot(app)
        except Exception:                       # CSDL mất kết nối…: lượt sau thử lại, luồng không chết
            LOG.exception('Danh sách phân loại: lượt đồng bộ Google Sheet hỏng')


def bat_dau(app):
    """Bật luồng nền đồng bộ (daemon: tắt theo tiến trình); nhiều tiến trình cùng bật thì chỉ một làm (app.state.nen)."""
    threading.Thread(target=_vong, args=(app,), name='phan_loai_sheet', daemon=True).start()
