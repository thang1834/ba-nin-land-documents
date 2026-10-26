"""
Bộ chạy bước trên kho Drive (giai đoạn 2): giành khóa → kéo đầu vào về vùng tạm → chạy script bước KHÔNG ĐỔI với GTDD_DATA_ROOT
trỏ vào vùng tạm → đẩy kết quả lên → kiểm sha256 trên kho → đề nghị chuyển sở hữu → xóa vùng tạm → trả khóa.

  python -X utf8 scripts/chay_tren_kho.py --buoc 1 --dot phien01 -- 1_process_land_data.py ^
      --moi "kho:dau_vao/excel/TDP Cẩm Lý.xlsx" --dot phien01 --tdp "Cẩm Lý"

Đối số dạng kho:<đường dẫn trong địa bàn> (ví dụ kho:dau_vao/excel/x.xlsx) được kéo về và thay bằng đường dẫn trong vùng tạm;
Google Sheet kéo về thành .xlsx. Kéo/đẩy/khóa của từng bước: kho/ke_hoach.py (Bước 0–3; Bước 4–5 ở giai đoạn 4).

  --dia-ban TINH/PHUONG   mặc định biến GTDD_DIA_BAN (giao diện đặt) rồi data/cau_hinh.json
  --vai kho               chạy bằng token tài khoản kho (máy quản trị) thay cho Gmail người làm
  --giu-vung-tam          không xóa vùng tạm sau khi xong (xem lại kết quả trên máy)

Script lỗi giữa chừng thì phần đã ghi vẫn được đẩy (phiên "dở dang" như khi chạy trên máy) và mã thoát là mã của script. Đẩy hoặc
kiểm lỗi (mất mạng, mất khóa, lệch sha256) thì vùng tạm được giữ lại, in đường dẫn — chạy lại sau, không mất kết quả.
"""

import argparse
import dataclasses
import os
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from kho import dinh_danh as dd, dong_bo, ke_hoach, khoa, mo_kho, so_huu, vung_tam  # noqa: E402
from kho.loi import KhoLoi  # noqa: E402
from kho.su_kien import NhatKySuKien  # noqa: E402

SCRIPTS = Path(__file__).resolve().parent
SCRIPT_BUOC = {'0_kiem_tra.py': 0, '1_process_land_data.py': 1, '2_gcn_tracker.py': 2, '3_generate_forms.py': 3}
OK, WARN, ERR = '✓', '⚠', '✗'
TIEN_TO = 'kho:'


def doi_duong_dan_kho(tham_so, dia_ban, vt):
    """Thay đối số kho:<đường dẫn trong địa bàn> (hoặc --x=kho:…) bằng đường dẫn trong vùng tạm → (tham số mới, [đường dẫn logic cần kéo])."""
    moi, keo = [], []

    def doi(gia_tri):
        p = dd.chuan_duong_dan(f'{dia_ban}/{gia_tri[len(TIEN_TO):]}')
        keo.append(p)
        return str(vt.cuc_bo(p))
    for a in tham_so:
        if a.startswith(TIEN_TO):
            moi.append(doi(a))
        elif a.startswith('--') and f'={TIEN_TO}' in a:
            ten, gia_tri = a.split('=', 1)
            moi.append(f'{ten}={doi(gia_tri)}')
        else:
            moi.append(a)
    return moi, keo


def chay_script(script, tham_so, vt, dia_ban):
    """Chạy script bước như trên máy, nhưng gốc data/ là vùng tạm. Đầu ra in thẳng ra màn hình (log giao diện bắt được)."""
    env = {**os.environ, config.DATA_ROOT_ENV: str(vt.goc), 'GTDD_DIA_BAN': dia_ban, 'PYTHONIOENCODING': 'utf-8'}
    return subprocess.run([sys.executable, '-X', 'utf8', str(SCRIPTS / script), *tham_so], env=env, cwd=str(config.PROJECT_ROOT)).returncode


def _dem(da_day):
    dem = {}
    for kq in da_day.values():
        dem[kq.get('hanh_dong')] = dem.get(kq.get('hanh_dong'), 0) + 1
    return dem


TEN_HANH_DONG = {'tao': 'tạo', 'tao_lai': 'tạo lại', 'cap_nhat': 'cập nhật', 'trung_noi_dung': 'trùng nội dung, giữ bản trên kho',
                 'xung_dot': 'XUNG ĐỘT (kho đã đổi, đẩy bản riêng)', 'thung_rac': 'bỏ vào thùng rác', 'can_kho_bo': 'cần quản trị bỏ',
                 'giu_vi_kho_da_doi': 'giữ (kho đã đổi)', 'da_mat': 'đã không còn trên kho'}


def main(argv=None, kho=None, chay=chay_script):
    argv = sys.argv[1:] if argv is None else list(argv)
    if '--' not in argv:
        print(f'{ERR} Thiếu "--": chay_tren_kho.py --buoc N [--dot MÃ] -- <script bước> <tham số>')
        return 2
    i = argv.index('--')
    p = argparse.ArgumentParser(description='Chạy một bước trên kho Drive (kéo → chạy → đẩy → kiểm → dọn)')
    p.add_argument('--buoc', type=int, required=True, choices=ke_hoach.HO_TRO, help='số bước (0–3)')
    p.add_argument('--dot', '--phien', dest='dot', default=None, help='mã phiên (Bước 1, 3 bắt buộc)')
    p.add_argument('--dia-ban', default=None, metavar='TINH/PHUONG')
    p.add_argument('--vai', choices=('nguoi', 'kho'), default='nguoi', help='token dùng: Gmail người làm (mặc định) hoặc tài khoản kho')
    p.add_argument('--giu-vung-tam', action='store_true', help='không xóa vùng tạm sau khi xong')
    a = p.parse_args(argv[:i])
    lenh = argv[i + 1:]
    if not lenh or lenh[0] not in SCRIPT_BUOC or SCRIPT_BUOC[lenh[0]] != a.buoc:
        print(f'{ERR} Sau "--" phải là script của Bước {a.buoc}: '
              f'{next((s for s, b in SCRIPT_BUOC.items() if b == a.buoc), "?")}, nhận {lenh[:1]}')
        return 2
    script, tham_so = lenh[0], lenh[1:]
    dia_ban = a.dia_ban or os.environ.get('GTDD_DIA_BAN') or config.chon_dia_ban()
    if not dia_ban:
        print(f'{ERR} Chưa chọn địa bàn: thêm --dia-ban <tinh>/<phuong>')
        return 2
    print(f'[kho] Chạy {script} trên kho Drive — địa bàn {dia_ban}, phiên {a.dot or "-"}', flush=True)
    vt = None
    try:
        kho = kho or mo_kho(a.vai)
        kh = ke_hoach.lap(a.buoc, dia_ban, a.dot)
        vt = vung_tam.tao(a.buoc, a.dot)
        kho.ai = dataclasses.replace(kho.ai, viec=vt.job)
        nk = NhatKySuKien(kho, vt.job)
        nk.ghi('bat_dau', buoc=a.buoc, dia_ban=dia_ban, ma_phien=a.dot, script=script)
        tham_so, keo_them = doi_duong_dan_kho(tham_so, dia_ban, vt)
        print(f'[kho] Người làm: {kho.ai.email} trên máy {kho.ai.may}; vùng tạm {vt.goc}', flush=True)
        with ExitStack() as st:
            giu = [st.enter_context(khoa.GiuKhoa(kho, ten)) for ten in kh.khoa]
            if giu:
                print(f'[kho] {OK} Giữ khóa: {", ".join(kh.khoa)}', flush=True)
            dong_bo.keo(kho, vt, list(kh.keo) + keo_them)
            dong_bo.keo(kho, vt, list(kh.keo_neu_co), bat_buoc=False)
            dong_bo.ghi_goc(kho, vt, list(kh.goc_day))
            so_keo = len([d for d in vt.doc_nhat_ky() if d['hanh_dong'] == 'keo'])
            print(f'[kho] {OK} Kéo về {so_keo} file', flush=True)
            nk.ghi('keo_xong', so_file=so_keo)
            vt.ghi_trang_thai(pha='chay')
            ma = chay(script, tham_so, vt, dia_ban)
            vt.ghi_trang_thai(pha='chay_xong', ma_thoat=ma)
            print(f'[kho] Script xong, mã thoát {ma}{"" if ma == 0 else " — vẫn đẩy phần đã ghi"}', flush=True)
            mat = [g.ten for g in giu if g.mat or not khoa.con_giu(kho, g.khoa)]
            if mat:
                raise KhoLoi(f'Mất khóa {", ".join(mat)} trong lúc chạy (máy ngủ / mất mạng quá {khoa.TTL // 60} phút) — KHÔNG đẩy để '
                             'khỏi đè việc của máy khác')
            da_day = dong_bo.day(kho, vt, list(kh.day))
            dem = _dem(da_day)
            print(f'[kho] {OK if "xung_dot" not in dem else WARN} Đẩy lên: '
                  + (', '.join(f'{n} {TEN_HANH_DONG.get(k, k)}' for k, n in dem.items()) or 'không có thay đổi'), flush=True)
            for p_, kq in da_day.items():
                if kq.get('hanh_dong') in ('xung_dot', 'can_kho_bo'):
                    print(f'[kho]    {WARN} {p_}: {TEN_HANH_DONG[kq["hanh_dong"]]}{" → " + kq["dich"] if kq.get("dich") else ""}')
            dong_bo.kiem(kho, vt)
            print(f'[kho] {OK} Kiểm trên kho: khớp', flush=True)
            nk.ghi('day_xong', **dem)
        nk.ghi('xong', ma_thoat=ma)
        try:
            nk.day()                                      # trước khi đề nghị chuyển sở hữu: file nhật ký cũng là file job tạo
        except KhoLoi as e:
            print(f'[kho] {WARN} Không ghi được nhật ký sự kiện chung: {e}')
        kq = dong_bo.de_nghi_so_huu(kho, vt)
        kq_cu = so_huu.de_nghi_cua_toi(kho)              # gom cả phần lần chạy trước bị ngắt trước khi kịp đề nghị
        so = len(set(kq.xong) | set(kq_cu.xong))
        if so:
            print(f'[kho] {OK} Đề nghị chuyển {so} file/thư mục mới về tài khoản kho', flush=True)
        for fid, ly_do in kq.loi + kq_cu.loi:
            print(f'[kho] {WARN} Chưa đề nghị chuyển được {fid}: {ly_do}')
        if a.giu_vung_tam:
            vt.ghi_trang_thai(pha='kiem_xong')
            print(f'[kho] Giữ vùng tạm: {vt.goc}')
        else:
            vt.xoa()
            print(f'[kho] {OK} Đã xóa vùng tạm trên máy', flush=True)
        return ma
    except KhoLoi as e:
        print(f'[kho] {ERR} {e}', flush=True)
        if vt is not None and vt.goc.exists():
            if vt.trang_thai().get('pha') in ('moi', 'keo', 'keo_xong'):      # chưa chạy gì: không có kết quả để giữ, bỏ đầu vào đã kéo
                vt.ghi_trang_thai(pha='xong', loi=str(e))
                vt.xoa()
                return 1
            if vt.trang_thai().get('pha') != 'loi':
                vt.ghi_trang_thai(pha='loi', loi=str(e))
            print(f'[kho] Vùng tạm giữ lại (chưa xóa): {vt.goc}', flush=True)
        return 1


if __name__ == '__main__':
    sys.exit(main())
