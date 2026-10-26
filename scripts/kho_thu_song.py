"""
Kiểm thử SỐNG kho Drive — bước R4 của kế hoạch kiểm lại giai đoạn 1. Chạy trên Google thật nhưng CHỈ với dữ liệu giả (byte ngẫu
nhiên, JSON/xlsx tên giả), trong thư mục _thu_nghiem/<lần chạy>/ của kho; xong thì bỏ dữ liệu thử vào thùng rác (Drive tự dọn
sau 30 ngày). Không đụng tới thư mục địa bàn nào.

Cần trên CÙNG một máy (thường là máy quản trị), sau phần chuẩn bị:
  - token kho:   python -X utf8 scripts/kho_dang_nhap.py --kho
  - token người: python -X utf8 scripts/kho_dang_nhap.py          (Gmail thành viên, KHÁC Gmail kho)
  - Gmail kho và ID thư mục gốc: có sẵn trong config.py (KHO_EMAIL_MAC_DINH, KHO_GOC_ID_MAC_DINH)

  python -X utf8 scripts/kho_thu_song.py                 # chạy mọi mục (khoảng 1–3 phút, tùy mạng)
  python -X utf8 scripts/kho_thu_song.py --giu-lai       # không dọn, để xem dữ liệu thử trên web Drive
  python -X utf8 scripts/kho_thu_song.py --co-lon-mb 20  # cỡ file thử tải lên nối tiếp (mặc định 12 MB, phải > 5 MB)

Mỗi mục in ✓ đạt / ✗ không đạt / • ghi nhận. F-13 (thành viên di chuyển file của kho) và F-14 (chuyển sở hữu thành viên → kho)
là câu hỏi về Drive thật: kết quả nào cũng được, thiết kế có phương án cho cả hai — chỉ cần biết Drive làm gì. Kết quả ghi
data/_he_thong/kho_thu_song/KET_QUA_<lần chạy>.md và .json (có email và ID file thử, không có token/mật khẩu): gửi file .json để
phân tích. Mã thoát 1 nếu có mục ✗.
"""

import argparse
import dataclasses
import hashlib
import json
import os
import sys
import tempfile
import time
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import chia_se, dinh_danh as dd, dung_luong, kiem_tra, mo_kho, so_huu, ten_may  # noqa: E402
from kho.loi import KhoKhongCoQuyen, KhoLoi, KhoLoiHttp, KhoXungDot  # noqa: E402

THU = '_thu_nghiem'
DAT, KHONG_DAT, GHI_NHAN = 'dat', 'khong_dat', 'ghi_nhan'
KY = {DAT: '✓', KHONG_DAT: '✗', GHI_NHAN: '•'}
CHO_TOI_DA = 20          # giây chờ Drive đưa thay đổi (quyền, file mới) vào kết quả tìm kiếm


def cho(ham, giay=CHO_TOI_DA, nhip=1.5, ngu=time.sleep):
    """Gọi ham tới khi trả giá trị khác rỗng/None hoặc hết giờ (chỉ mục tìm kiếm của Drive có độ trễ)."""
    het = time.monotonic() + giay
    while True:
        kq = ham()
        if kq or time.monotonic() >= het:
            return kq
        ngu(nhip)


def _loi(e):
    return f'{type(e).__name__}: {e}'


class SoGhi:
    def __init__(self):
        self.muc = []

    def __call__(self, ma, ten, ham):
        t0 = time.monotonic()
        try:
            kq, chi_tiet = ham()
        except Exception as e:  # noqa: BLE001 — lỗi nào cũng là kết quả cần ghi lại, chạy tiếp mục sau
            kq, chi_tiet = KHONG_DAT, _loi(e)
        self.muc.append({'ma': ma, 'ten': ten, 'ket_qua': kq, 'chi_tiet': chi_tiet, 'giay': round(time.monotonic() - t0, 1)})
        print(f'{KY[kq]} {ma} {ten} — {chi_tiet}', flush=True)
        return kq


def chay(kk, kn, run, co_lon_mb, giu_lai, ghi):
    """kk: Kho bằng token kho, kn: Kho bằng token thành viên. Mọi đường dẫn thử nằm dưới _thu_nghiem/<run>/."""
    r = f'{THU}/{run}'
    s = {}
    ek, en = kk.ai.email, kn.ai.email

    def k01():
        if not kk.kho_email or ek.casefold() != kk.kho_email.casefold():
            return KHONG_DAT, f'token kho là {ek}, không phải tài khoản kho {kk.kho_email or "(chưa cấu hình)"}'
        if en.casefold() == ek.casefold():
            return KHONG_DAT, 'token người cũng là tài khoản kho — đăng nhập lại kho_dang_nhap.py bằng Gmail thành viên'
        return DAT, f'kho {ek}, thành viên {en}'
    if ghi('K01', 'Hai token, hai tài khoản khác nhau', k01) != DAT:
        return

    def k02():
        ky, cau = kiem_tra.kiem_quyen_goc(kk.dr, kk.goc_id)
        if ky == '✗':
            return KHONG_DAT, cau
        s['thu'] = kk.dam_bao_diem_vao(THU)
        chia_se.cap_quyen(kk, THU, en, 'writer')
        s['run'] = kk.tao_thu_muc(r)
        return DAT, f'{cau}; {THU} gắn điểm vào và chia sẻ (sửa) cho {en}; thư mục lần chạy {r}'
    if ghi('K02', 'Thư mục gốc, tạo và chia sẻ _thu_nghiem', k02) != DAT:
        return

    def k03():
        t = cho(lambda: kn.thong_tin(r))
        if t is None:
            return KHONG_DAT, f'sau {CHO_TOI_DA} giây thành viên vẫn không thấy {r} (tìm điểm vào bằng thuộc tính gv)'
        return (DAT if t.sua_duoc else KHONG_DAT), f'thấy {r}, ' + ('sửa được' if t.sua_duoc else 'chỉ xem được')
    if ghi('K03', 'Thành viên tìm thấy thư mục được chia sẻ qua điểm vào', k03) != DAT:
        return

    def k04():
        lech = abs(datetime.now(timezone.utc) - kn.dr.gio_may_chu()).total_seconds()
        return (DAT if lech <= kiem_tra.LECH_GIO_TOI_DA.total_seconds() else KHONG_DAT), f'lệch {lech:.1f} giây'
    ghi('K04', 'Đồng hồ máy so với giờ Drive', k04)

    def k05():
        p = f'{r}/nho/thu.json'
        b = json.dumps({'ghi_chu': 'dữ liệu thử — không phải hồ sơ thật', 'so': 1}, ensure_ascii=False).encode('utf-8')
        t = kn.ghi_bytes(p, b)
        s['nho'] = t
        with tempfile.TemporaryDirectory() as d:
            kn.tai_ve(p, Path(d) / 've.json')
            ve = (Path(d) / 've.json').read_bytes()
        loi = [x for x, ok in (('chủ không phải thành viên', t.chu.casefold() == en.casefold()),
                                ('sha256 Drive lệch', t.sha256 == hashlib.sha256(b).hexdigest()),
                                ('đọc vào bộ nhớ lệch', kn.doc_bytes(p) == b), ('tải về lệch', ve == b)) if not ok]
        return (KHONG_DAT, '; '.join(loi)) if loi else (DAT, f'{len(b)} byte, chủ {t.chu}, sha256 khớp')
    ghi('K05', 'Tải lên / đọc / tải về file nhỏ (thành viên)', k05)

    def k06():
        du_lieu = os.urandom(int(co_lon_mb * 1024 * 1024))
        sha = hashlib.sha256(du_lieu).hexdigest()
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'lon.bin'
            f.write_bytes(du_lieu)
            t0 = time.monotonic()
            t = kn.tai_len(f, f'{r}/lon.bin')
            len_s = time.monotonic() - t0
            t0 = time.monotonic()
            kn.tai_ve(f'{r}/lon.bin', Path(d) / 've.bin')
            ve_s = time.monotonic() - t0
            khop = (Path(d) / 've.bin').read_bytes() == du_lieu
        ok = khop and t.sha256 == sha and t.kich_thuoc == len(du_lieu)
        return (DAT if ok else KHONG_DAT), (f'{co_lon_mb:g} MB: lên {len_s:.1f} s ({co_lon_mb / max(len_s, 0.01):.1f} MB/s), '
                                            f'về {ve_s:.1f} s; ' + ('sha256 khớp' if ok else 'LỆCH nội dung/sha256'))
    ghi('K06', 'Tải lên nối tiếp file lớn và tải về', k06)

    def k07():
        if 'nho' not in s:
            return KHONG_DAT, 'bỏ qua vì K05 không đạt'
        p = s['nho'].duong_dan
        t1 = kn.thong_tin(p)
        t2 = kn.ghi_bytes(p, b'{"so": 2}')
        try:
            kn.ghi_bytes(p, b'{"so": 3}', neu_phien_ban=t1.phien_ban)
            chan = False
        except KhoXungDot:
            chan = True
        ok = t2.id == t1.id and t2.phien_ban > t1.phien_ban and chan
        return (DAT if ok else KHONG_DAT), (f'giữ ID, phiên bản {t1.phien_ban} → {t2.phien_ban}; '
                                            + ('chặn ghi theo phiên bản cũ' if chan else 'KHÔNG chặn ghi theo phiên bản cũ'))
    ghi('K07', 'Ghi lại giữ ID, chặn ghi đè phiên bản cũ', k07)

    def k08():
        from openpyxl import Workbook, load_workbook
        dong = ['U 1#1', 'Nguyễn Văn Thử', '012345678901', date(2020, 1, 15), 86.3]
        wb = Workbook()
        ws = wb.active
        ws.title = 'Rà soát'
        ws.append(['ID dòng', 'Họ tên (giả)', 'Số CCCD (giả)', 'Ngày cấp', 'Diện tích'])
        ws.append(dong)
        ws['C2'].number_format = '@'
        ws['D2'].number_format = 'dd/mm/yyyy'
        with tempfile.TemporaryDirectory() as d:
            wb.save(Path(d) / 'ra_soat.xlsx')
            t = kn.tai_len(Path(d) / 'ra_soat.xlsx', f'{r}/ra_soat.xlsx', kieu=dd.SHEET)
            s['sheet'] = t
            kn.tai_ve(f'{r}/ra_soat.xlsx', Path(d) / 've.xlsx')
            wb2 = load_workbook(Path(d) / 've.xlsx')
            ws2 = wb2[wb2.sheetnames[0]]
            ve = [c.value for c in ws2[2]][:5]
            ten_tab = ws2.title
        if t.kieu != dd.SHEET or t.ten_drive != 'ra_soat':
            return KHONG_DAT, f'Drive không chuyển thành Google Sheet tên ra_soat (kiểu {t.kieu}, tên {t.ten_drive})'
        ve_so = [v.date() if isinstance(v, datetime) else v for v in ve]
        khac = [f'cột {i + 1}: {a!r} → {b!r}' for i, (a, b) in enumerate(zip(dong, ve_so)) if a != b]
        if ten_tab != 'Rà soát':
            khac.append(f'tên tab: Rà soát → {ten_tab}')
        if not khac:
            return DAT, 'thành Google Sheet "ra_soat", xuất lại xlsx giữ nguyên tab, CCCD dạng chữ, ngày, số'
        return GHI_NHAN, 'chuyển đổi được nhưng khác: ' + '; '.join(khac) + ' (lớp Sheets giai đoạn 3 sẽ chuẩn hóa)'
    ghi('K08', 'xlsx → Google Sheet → xlsx', k08)

    def k09():
        p = f'{r}/dua'
        tao_that = kn.dr.tao_thu_muc

        def tao_xen(*a, **kw):                  # tài khoản kho tạo trọn thư mục ngay trước khi lệnh tạo của thành viên tới Drive
            if not tao_xen.da:
                tao_xen.da = True
                kk.tao_thu_muc(p)
            return tao_that(*a, **kw)
        tao_xen.da = False
        kn.dr.tao_thu_muc = tao_xen
        try:
            tn = kn.tao_thu_muc(p)
        finally:
            del kn.dr.tao_thu_muc
        tk = kk.thong_tin(p)
        q = f"'{s['run'].id}' in parents and name = 'dua' and mimeType = '{dd.MIME_THU_MUC}' and trashed = false"

        def con_mot():
            ds = kk.dr.files_list(q)
            return ds if len(ds) == 1 else None
        con = len(cho(con_mot) or kk.dr.files_list(q))
        ok = tn.id == tk.id and con == 1
        return (DAT if ok else KHONG_DAT), (f'hai bên dùng chung một thư mục (chủ {tk.chu}), còn {con} thư mục "dua" chưa vào thùng rác'
                                            if ok else f'thành viên dùng {tn.id}, kho dùng {tk.id}; còn {con} thư mục "dua"')
    ghi('K09', 'Hai tài khoản cùng tạo một thư mục', k09)

    def k10():
        kn.ghi_bytes(f'{r}/di/con/a.json', b'{}')
        kn.di_chuyen(f'{r}/di', f'{r}/_cu_thu/di')
        moi = cho(lambda: kn.thong_tin(f'{r}/_cu_thu/di/con/a.json'))
        cu = kn.thong_tin(f'{r}/di')
        doi = kn.di_chuyen(f'{r}/_cu_thu/di/con/a.json', f'{r}/_cu_thu/di/con/b.json')
        ok = moi is not None and cu is None and doi.ten_drive == 'b.json' and kn.thong_tin(f'{r}/_cu_thu/di/con/b.json') is not None
        return (DAT if ok else KHONG_DAT), ('chuyển cả thư mục, file con vẫn tìm thấy ở chỗ mới; đổi tên file giữ ID' if ok else
                                            f'chỗ mới {"thấy" if moi else "KHÔNG thấy"}, chỗ cũ {"còn" if cu else "hết"}, tên sau đổi {doi.ten_drive}')
    ghi('K10', 'Di chuyển thư mục, đổi tên file', k10)

    def k11():
        kk.ghi_bytes(f'{r}/cua_kho.json', b'{"chu": "kho"}')
        try:
            kn.vao_thung_rac(f'{r}/cua_kho.json')
            thanh_vien_bo_duoc = True
        except KhoKhongCoQuyen:
            thanh_vien_bo_duoc = False
        t = kk.ghi_bytes(f'{r}/cua_kho_2.json', b'{}')
        kk.vao_thung_rac(f'{r}/cua_kho_2.json')
        het = kk.thong_tin(f'{r}/cua_kho_2.json') is None
        lai = kk.khoi_phuc(t.id, f'{r}/cua_kho_2.json')
        ok = not thanh_vien_bo_duoc and het and lai.id == t.id
        return (DAT if ok else KHONG_DAT), (('thành viên KHÔNG bỏ được file của kho' if not thanh_vien_bo_duoc else
                                             'thành viên BỎ ĐƯỢC file của kho vào thùng rác — khác giả định của kế hoạch')
                                            + f'; kho bỏ và khôi phục {"được" if het and lai.id == t.id else "KHÔNG được"}')
    ghi('K11', 'Thùng rác chỉ chủ sở hữu; khôi phục', k11)

    def k12():
        kk.ghi_bytes(f'{r}/mau.json', b'{"mau": 1}')
        ban = kn.sao_chep(f'{r}/mau.json', f'{r}/ban_sao.json')
        ok = ban.chu.casefold() == en.casefold() and kn.doc_bytes(f'{r}/ban_sao.json') == b'{"mau": 1}'
        return (DAT if ok else KHONG_DAT), f'bản sao thuộc {ban.chu}'
    ghi('K12', 'Thành viên sao chép file của kho', k12)

    def k13():
        if 'nho' not in s:
            return KHONG_DAT, 'bỏ qua vì K05 không đạt'
        q = "not 'me' in owners and trashed = false"
        try:
            ds = cho(lambda: [f for f in kk.dr.files_list(q) if f['id'] == s['nho'].id])
        except KhoLoiHttp as e:
            return KHONG_DAT, f'Drive không nhận truy vấn {q!r} ({e}) — phải đổi cách liệt kê trong so_huu.cho_chuyen'
        return (DAT if ds else KHONG_DAT), ('tài khoản kho liệt kê được file thành viên tạo' if ds else
                                            f'truy vấn chạy nhưng không thấy file thử sau {CHO_TOI_DA} giây')
    ghi('K13', 'Kho liệt kê file chưa thuộc kho', k13)

    def f14():
        muc = {'file': s.get('nho'), 'thư mục': kn.thong_tin(f'{r}/nho'), 'Google Sheet': s.get('sheet')}
        muc = {k: v for k, v in muc.items() if v is not None}
        if not muc:
            return KHONG_DAT, 'không có file thử nào (K05/K08 lỗi)'

        def quyen_kho(fid):
            return [f'{q.get("role")}{"+pendingOwner" if q.get("pendingOwner") else ""}' for q in kn.dr.quyen_liet_ke(fid)
                    if (q.get('emailAddress') or '').casefold() == ek.casefold()]
        truoc = {k: quyen_kho(t.id) for k, t in muc.items()}
        dn = so_huu.de_nghi_chuyen(kn.dr, [t.id for t in muc.values()], ek)
        sau_dn = {k: quyen_kho(t.id) for k, t in muc.items()}
        out = []
        for k, t in muc.items():
            loi_dn = [ly_do for fid, ly_do in dn.loi if fid == t.id]
            if loi_dn:
                out.append(f'{k}: đề nghị LỖI ({loi_dn[0]}); quyền của kho trước {truoc[k]}')
                continue
            try:
                nhan = so_huu.nhan_mot(kk.dr, ek, t.id)
            except KhoLoi as e:
                out.append(f'{k}: đề nghị được (quyền kho {truoc[k]} → {sau_dn[k]}), nhận LỖI ({_loi(e)})')
                continue
            chu = ((kn.dr.files_get(t.id).get('owners') or [{}])[0]).get('emailAddress', '')
            out.append(f'{k}: đề nghị được (quyền kho {truoc[k]} → {sau_dn[k]}), '
                       + (f'kho nhận xong, chủ giờ là {chu}' if nhan and chu.casefold() == ek.casefold() else
                          f'nhận = {nhan}, chủ vẫn là {chu}'))
        if 'file' in muc:
            p = muc['file'].duong_dan
            try:
                kn.ghi_bytes(p, b'{"sau_chuyen": 1}')
                out.append('sau chuyển thành viên vẫn sửa được nội dung')
            except KhoLoi as e:
                out.append(f'sau chuyển thành viên KHÔNG sửa được ({_loi(e)})')
            try:
                kn.vao_thung_rac(p)
                out.append('thành viên vẫn bỏ được vào thùng rác')
                kn.khoi_phuc(muc['file'].id, p)
            except KhoKhongCoQuyen:
                out.append('thành viên không còn bỏ được vào thùng rác')
        out.append(f'xem hộp thư {ek}: có thư "chuyển quyền sở hữu" không (ghi tay vào kết quả)')
        return GHI_NHAN, '; '.join(out)
    ghi('F-14', 'Chuyển sở hữu thành viên → kho (file, thư mục, Sheet)', f14)

    def f13():
        kk.ghi_bytes(f'{r}/f13/cua_kho.json', b'{}')
        kk.tao_thu_muc(f'{r}/f13/thu_muc_kho')
        kn.tao_thu_muc(f'{r}/f13/dich')
        out = []
        for ten, cu in (('file của kho', f'{r}/f13/cua_kho.json'), ('thư mục của kho', f'{r}/f13/thu_muc_kho')):
            try:
                kn.di_chuyen(cu, f'{r}/f13/dich/{dd.ten(cu)}')
                out.append(f'{ten}: thành viên DI CHUYỂN ĐƯỢC')
            except KhoLoi as e:
                out.append(f'{ten}: thành viên KHÔNG di chuyển được ({_loi(e)})')
        return GHI_NHAN, '; '.join(out)
    ghi('F-13', 'Thành viên di chuyển file/thư mục của tài khoản kho', f13)

    def k14():
        dk, dn_ = dung_luong.doc(kk.dr), dung_luong.doc(kn.dr)
        return GHI_NHAN, f'kho: {dung_luong.mo_ta(dk)}; thành viên: {dung_luong.mo_ta(dn_)}'
    ghi('K14', 'Dung lượng hai tài khoản', k14)

    def don():
        if giu_lai:
            return GHI_NHAN, f'giữ lại {r} (--giu-lai) — khi xem xong, tài khoản kho bỏ thư mục này vào thùng rác trên web'
        # Mỗi bên tự bỏ file thử mình sở hữu (chỉ chủ bỏ được; bỏ thư mục của mình thì file người khác bên trong chỉ bị tách
        # ra chứ không vào thùng rác) — thành viên trước, kho sau. Giữ lại chính thư mục _thu_nghiem để lần sau dùng tiếp.
        q = f"properties has {{ key='gj' and value='{dd.thoat_truy_van(run)}' }} and trashed = false"
        loi = []
        for ai in (kn, kk):
            for f in ai.dr.files_list("'me' in owners and " + q):
                if f['id'] == s['thu'].id:
                    continue
                try:
                    ai.dr.vao_thung_rac(f['id'])
                except KhoLoi as e:
                    loi.append(f'{f.get("name")}: {_loi(e)}')
        con = sorted({f.get('name') for ai in (kn, kk) for f in ai.dr.files_list(q) if f['id'] != s['thu'].id})
        if loi or con:
            return GHI_NHAN, f'còn sót {", ".join(con)} {"; ".join(loi)} — bỏ tay trên web Drive'
        return DAT, f'đã bỏ {r} và mọi file thử vào thùng rác (giữ {THU} cho lần sau)'
    ghi('Dọn', 'Bỏ dữ liệu thử vào thùng rác', don)


def ghi_bao_cao(so_ghi, run, kk, kn, thu_muc):
    thu_muc.mkdir(parents=True, exist_ok=True)
    d = {'lan_chay': run, 'luc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'may': ten_may(),
         'kho': kk.ai.email, 'thanh_vien': kn.ai.email, 'muc': so_ghi.muc}
    f_json = thu_muc / f'KET_QUA_{run}.json'
    f_json.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8')
    dong = [f'# Kiểm thử sống kho Drive — {run}', '', f'Kho: {kk.ai.email} · thành viên: {kn.ai.email} · máy: {ten_may()}', '',
            '| Mục | Nội dung | Kết quả | Chi tiết | Giây |', '|---|---|---|---|---|']
    dong += [f'| {m["ma"]} | {m["ten"]} | {KY[m["ket_qua"]]} | {str(m["chi_tiet"]).replace("|", "/")} | {m["giay"]} |' for m in so_ghi.muc]
    (thu_muc / f'KET_QUA_{run}.md').write_text('\n'.join(dong) + '\n', encoding='utf-8')
    return f_json


def main(argv=None, kk=None, kn=None):
    p = argparse.ArgumentParser(description='Kiểm thử sống kho Drive (dữ liệu giả trong _thu_nghiem/, cần token kho + token thành viên)')
    p.add_argument('--giu-lai', action='store_true', help='không bỏ dữ liệu thử vào thùng rác (để xem trên web Drive)')
    p.add_argument('--co-lon-mb', type=float, default=12, help='cỡ file thử tải lên nối tiếp, MB (mặc định 12; > 5 mới thử nối tiếp)')
    a = p.parse_args(argv)
    run = f'{datetime.now():%Y%m%d_%H%M%S}_{ten_may()}'
    try:
        kk = kk or mo_kho('kho')
        kn = kn or mo_kho('nguoi')
    except KhoLoi as e:
        print(f'✗ {e}')
        return 1
    kk.ai, kn.ai = dataclasses.replace(kk.ai, viec=run), dataclasses.replace(kn.ai, viec=run)   # gj = lần chạy → dọn đúng file thử
    print(f'Kiểm thử sống kho Drive — lần chạy {run}: dữ liệu giả trong {THU}/{run}/\n', flush=True)
    so_ghi = SoGhi()
    chay(kk, kn, run, a.co_lon_mb, a.giu_lai, so_ghi)
    f = ghi_bao_cao(so_ghi, run, kk, kn, Path(config.HE_THONG_DIR) / 'kho_thu_song')
    khong_dat = [m['ma'] for m in so_ghi.muc if m['ket_qua'] == KHONG_DAT]
    print(f'\n{"✗ Không đạt: " + ", ".join(khong_dat) if khong_dat else "✓ Mọi mục đạt hoặc đã ghi nhận"} — kết quả: {f}')
    return 1 if khong_dat else 0


if __name__ == '__main__':
    sys.exit(main())
