"""
Việc nền của máy quản trị (token kho — đăng nhập trước: kho_dang_nhap.py --kho), mỗi lượt:
  1. nhận sở hữu mọi file người trong nhóm đã đề nghị chuyển về kho;
  2. làm các yêu cầu chỉ chủ sở hữu làm được (_he_thong/yeu_cau/, kho/yeu_cau.py — bỏ vào thùng rác đầu ra cũ của người khác);
     yêu cầu địa bàn mới của thành viên chỉ báo, quản trị làm ở trang Quản trị kho. Lỗi ở một yêu cầu chỉ báo ✗ (mã thoát 1), lượt
     vẫn làm các yêu cầu sau và bước 3–5; hai lượt chồng nhau (lịch + ▶ Chạy ngay) thì lượt sau bỏ qua yêu cầu lượt trước đã làm;
  3. siết vùng khóa dòng tiêu đề (gtdd:tieu_de) của Google Sheet về chỉ tài khoản kho: Sheets tự thêm người tạo vùng khóa vào danh
     sách người sửa, nên người chạy Bước 2 lần đầu vẫn sửa được tiêu đề sổ. Xét Sheet vừa nhận sở hữu và Sheet của kho có sửa từ
     lượt trước (mốc trong _he_thong/viec_nen.json; chưa có mốc → mọi Sheet của kho, một lượt đọc mỗi Sheet);
  4. dọn khóa thuê của kho đã hết hạn quá 1 ngày, báo khóa hết hạn của người khác (họ tự dọn ở lần chạy sau);
  5. ghi dung lượng kho vào _he_thong/dung_luong.json cho mọi máy đọc (người trong nhóm không xem được dung lượng tài khoản kho).

  python -X utf8 scripts/kho_nhan_so_huu.py                # chạy một lượt, in ra màn hình
  python -X utf8 scripts/kho_nhan_so_huu.py --chi-xem      # liệt kê file chưa thuộc kho, không làm gì
  python -X utf8 scripts/kho_nhan_so_huu.py --cai-lich     # Task Scheduler chạy --lich mỗi 10 phút (--phut N để đổi)
  python -X utf8 scripts/kho_nhan_so_huu.py --go-lich      # gỡ lịch
  python -X utf8 scripts/kho_nhan_so_huu.py --lich         # (lịch gọi) chạy một lượt, ghi data/_he_thong/kho_nhan_so_huu/<ngày>.log

Lịch chạy dưới tài khoản Windows đang đăng nhập (token kho mã hóa DPAPI chỉ tài khoản này đọc được) và chỉ khi tài khoản đó đang
đăng nhập máy. Máy quản trị tắt thì file mới nằm tạm ở dung lượng người tạo — Bước 0 của mọi máy báo "việc nền không cập nhật".
Trang Quản trị kho của giao diện (chế độ kho, máy quản trị) chạy các lệnh trên qua JobRunner và đọc TRANG_THAI + log của --lich.
"""

import argparse
import contextlib
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import bang, dinh_danh as dd, dung_luong, khoa, mo_kho, so_huu, yeu_cau  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402

OK, WARN, ERR = '✓', '⚠', '✗'
TEN_LICH = 'GTDD kho nhan so huu'
KHOA_CU_SAU = timedelta(days=1)
TRANG_THAI = '_he_thong/viec_nen.json'             # mốc lượt siết khóa tiêu đề trước (giờ Drive)


def siet_khoa(kho, nhan_moi, sr=None):
    """Bước 3 của lượt: siết vùng khóa dòng tiêu đề của Sheet vừa nhận (nhan_moi: ID) và Sheet của kho sửa từ mốc lượt trước.
    Mốc chỉ dời khi mọi Sheet siết được (lỗi thì lượt sau xét lại). → (số Sheet đã siết, số Sheet đã xét, [(ID, lỗi)])."""
    tt = json.loads(kho.doc_bytes(TRANG_THAI)) if kho.thong_tin(TRANG_THAI) else {}
    bat_dau = khoa._iso(kho.dr.gio_may_chu())
    q = f"mimeType = '{dd.MIME_SHEET}' and 'me' in owners and properties has {{ key='gk' and value='sheet' }} and trashed = false"
    if tt.get('siet_khoa_den'):
        q += f" and modifiedTime > '{tt['siet_khoa_den']}'"
    ids = [f['id'] for f in kho.dr.files_list(q)]
    ids += [fid for fid in nhan_moi if fid not in ids and kho.dr.files_get(fid).get('mimeType') == dd.MIME_SHEET]
    da_siet, loi = 0, []
    for fid in ids:
        try:
            if sr is None:
                from kho.sheets_rest import SheetsRest
                sr = SheetsRest(kho.dr.phien)
            da_siet += bool(bang.siet_khoa_tieu_de(sr, fid, kho.kho_email))
        except KhoLoi as e:
            loi.append((fid, str(e)))
    if not loi:
        kho.ghi_bytes(TRANG_THAI, json.dumps({**tt, 'siet_khoa_den': bat_dau}, ensure_ascii=False, indent=1).encode('utf-8'))
    return da_siet, len(ids), loi


def mot_luot(kho, sr=None):
    """Một lượt việc nền (sr: kết nối Sheets — mặc định cùng phiên với kho). → mã thoát (1 nếu có lỗi)."""
    loi = 0
    kq = so_huu.nhan_so_huu(kho.dr, kho.ai.email)
    print(f'{OK} Đã nhận sở hữu {len(kq.xong)} file')
    if kq.chua_de_nghi:
        print(f'{WARN} {len(kq.chua_de_nghi)} file app tạo chưa thuộc kho mà chủ chưa đề nghị chuyển (lần chạy bị ngắt?) — app '
              'của người tạo sẽ đề nghị ở lần chạy bước sau; xem: --chi-xem')
    for fid, ly_do in kq.loi:
        print(f'{ERR} {fid}: {ly_do}')
        loi += 1
    try:
        bao_cao = yeu_cau.xu_ly(kho)
    except KhoLoi as e:                                   # không đọc được thư mục yêu cầu: các bước sau của lượt vẫn chạy
        print(f'{ERR} Yêu cầu: {e}')
        bao_cao, loi = [], loi + 1
    for bc in bao_cao:
        if bc.get('cho_quan_tri'):
            print(f'{WARN} Yêu cầu {bc["yeu_cau"]} của {bc["tu"]}: địa bàn mới "{bc["dia_ban"]}" — chờ quản trị làm ở trang Quản trị kho')
            continue
        for p, ket in bc['ket_qua']:
            ky = OK if ket in ('xong', 'da_khong_con') else ERR if ket.startswith('loi') else WARN
            print(f'{ky} Yêu cầu {bc["yeu_cau"]} của {bc["tu"]}: {p} — {ket}')
            loi += ket.startswith('loi')
    da_siet, da_xet, loi_siet = siet_khoa(kho, kq.xong, sr)
    if da_siet:
        print(f'{OK} Siết khóa dòng tiêu đề {da_siet}/{da_xet} Google Sheet về chỉ tài khoản kho')
    for fid, ly_do in loi_siet:
        print(f'{ERR} Siết khóa tiêu đề {fid}: {ly_do}')
        loi += 1
    bay_gio = kho.dr.gio_may_chu()
    cu = [f for f in kho.dr.files_list("properties has { key='gk' and value='khoa' } and trashed = false")
          if (f.get('properties') or {}).get('gx', '9') < khoa._iso(bay_gio - KHOA_CU_SAU)]
    cua_kho = [f for f in cu if f.get('ownedByMe')]
    for f in cua_kho:
        kho.dr.vao_thung_rac(f['id'])
    if cua_kho:
        print(f'{OK} Dọn {len(cua_kho)} khóa hết hạn của kho')
    khac = {}
    for f in cu:
        if not f.get('ownedByMe'):
            chu = ((f.get('owners') or [{}])[0]).get('emailAddress', '?')
            khac[chu] = khac.get(chu, 0) + 1
    for chu, so in khac.items():
        print(f'{WARN} {so} khóa hết hạn quá 1 ngày của {chu} — máy của người đó tự dọn ở lần chạy bước sau')
    dl = dung_luong.doc(kho.dr)
    dung_luong.ghi_ban_ghi_kho(kho, dl)
    ky_hieu, cau = dung_luong.danh_gia_kho(dl)
    print(f'{ky_hieu} {cau} — đã ghi {dung_luong.BAN_GHI_KHO}')
    return 1 if loi else 0


def lenh_lich(phut):
    py = Path(sys.executable)
    exe = py.with_name('pythonw.exe') if py.with_name('pythonw.exe').exists() else py   # pythonw: không bật cửa sổ đen mỗi lần
    tr = f'"{exe}" -X utf8 "{Path(__file__).resolve()}" --lich'
    if len(tr) > 261:
        raise KhoLoi(f'Lệnh lịch dài {len(tr)} ký tự, Task Scheduler chỉ nhận 261 — chuyển dự án vào thư mục có đường dẫn ngắn hơn')
    return ['schtasks', '/Create', '/F', '/SC', 'MINUTE', '/MO', str(phut), '/TN', TEN_LICH, '/TR', tr]


def _schtasks(lenh, chay):
    r = chay(lenh, capture_output=True, text=True, errors='replace')
    return r.returncode, (r.stdout or '') + (r.stderr or '')


def main(argv=None, kho=None, chay=subprocess.run, sr=None):
    p = argparse.ArgumentParser(description='Máy quản trị: nhận sở hữu, làm yêu cầu, siết khóa tiêu đề Sheet, dọn khóa, ghi dung lượng kho')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--chi-xem', action='store_true', help='chỉ liệt kê file chưa thuộc kho (ai sở hữu, đã đề nghị chưa)')
    g.add_argument('--lich', action='store_true', help='chạy một lượt, ghi log vào data/_he_thong/kho_nhan_so_huu/<ngày>.log')
    g.add_argument('--cai-lich', action='store_true', help='đăng ký Task Scheduler chạy --lich định kỳ')
    g.add_argument('--go-lich', action='store_true', help='gỡ lịch đã đăng ký')
    p.add_argument('--phut', type=int, default=10, help='với --cai-lich: mấy phút một lượt (mặc định 10)')
    a = p.parse_args(argv)
    if a.cai_lich or a.go_lich:
        try:
            lenh = lenh_lich(a.phut) if a.cai_lich else ['schtasks', '/Delete', '/F', '/TN', TEN_LICH]
        except KhoLoi as e:
            print(f'{ERR} {e}')
            return 1
        ma, ra = _schtasks(lenh, chay)
        if ma:
            print(f'{ERR} schtasks lỗi (mã {ma}): {ra.strip()}')
            return 1
        print(f'{OK} ' + (f'Đã đặt lịch "{TEN_LICH}" mỗi {a.phut} phút (Task Scheduler, tài khoản Windows đang đăng nhập)'
                          if a.cai_lich else f'Đã gỡ lịch "{TEN_LICH}"'))
        return 0
    if a.lich:
        thu_muc = Path(config.HE_THONG_DIR) / 'kho_nhan_so_huu'
        thu_muc.mkdir(parents=True, exist_ok=True)
        with open(thu_muc / f'{datetime.now():%Y-%m-%d}.log', 'a', encoding='utf-8') as f, \
                contextlib.redirect_stdout(f), contextlib.redirect_stderr(f):
            print(f'--- {datetime.now():%Y-%m-%d %H:%M:%S}')
            return _chay(kho, a, sr)
    return _chay(kho, a, sr)


def _chay(kho, a, sr=None):
    try:
        kho = kho or mo_kho('kho')
        if a.chi_xem:
            ds = so_huu.cho_chuyen(kho.dr, kho.ai.email)
            print(f'{OK} {len(ds)} file chưa thuộc kho')
            for f in ds:
                print(f'   {f["name"]} — {f["chu"]}, tạo {f["tao_luc"]}, ' + ('đã đề nghị' if f['quyen_id'] else 'CHƯA đề nghị'))
            ycs = yeu_cau.cho_xu_ly(kho)
            print(f'{OK} {len(ycs)} yêu cầu chờ làm' + ''.join(f'\n   {t.duong_dan} — {d.get("tu")}: {d.get("dia_ban") or d.get("ly_do") or ""}' for t, d in ycs))
            return 0
        return mot_luot(kho, sr)
    except KhoLoi as e:
        print(f'{ERR} {e}')
        return 1


if __name__ == '__main__':
    sys.exit(main())
