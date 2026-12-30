"""Ca so thêm của lượt kiểm chéo GĐ3 Bước 5 / báo cáo ngày (23/11/2026): file đã qua Excel thật — sổ theo dõi và báo cáo ngày người dùng
mở, sửa, lưu trong Excel (chuỗi dùng chung, kiểu ô, calcChain, phần mở rộng x14 do Excel ghi, khác hẳn file openpyxl dựng), thêm / xóa sheet
thôn (chỉ trên Windows cài Excel — COM qua pywin32); và ca bản Rust nhường SAU khi đã ghi sổ / báo cáo (file tóm tắt bị một thư mục
chiếm chỗ): hoàn tác phải trả cây về như cũ trước khi bản Python chạy lại. Nạp ở cuối ca_buoc.py."""

import contextlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from ca_buoc import AP, BA, BC, DK, N, SO, co_bao_cao, noi, them, thay_json, xa, _bg_ngay


def _co_excel():
    if os.name != 'nt':
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, 'Excel.Application'))
        import win32com.client  # noqa: F401
    except (ImportError, OSError):
        return False
    return True



@contextlib.contextmanager
def _khoa_excel():
    """Một Excel COM tại một thời điểm trên cả máy, kể cả 4 worker xdist: flake Kiểm #687/#689
    (RPC_E_CALL_REJECTED / RPC_E_DISCONNECTED khi nhiều worker cùng DispatchEx) và Kiểm #717 treo
    ở ~60% với Windows fatal exception 0x80010108 rồi đứng yên gần 2 giờ — lệnh COM kẹt không ném
    lỗi nên thử-lại-COM không cứu được, chỉ còn cách không cho các Excel giẫm nhau. Khóa file qua
    msvcrt (Windows), chờ tối đa 600 giây rồi ném lỗi rõ ràng thay vì treo vô hạn; máy không phải
    Windows thì không có ca Excel thật nên khóa là no-op."""
    if os.name != 'nt':
        yield
        return
    import msvcrt
    import time
    tep = open(os.path.join(tempfile.gettempdir(), 'banin-test-excel-com.lock'), 'a+b')
    try:
        han = time.monotonic() + 600
        while True:
            try:
                tep.seek(0)
                msvcrt.locking(tep.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= han:
                    raise TimeoutError('Chờ khóa Excel COM quá 600 giây — một worker khác đang giữ Excel (treo?)')
                time.sleep(0.5)
        try:
            yield
        finally:
            tep.seek(0)
            msvcrt.locking(tep.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        tep.close()


def _giet(pid):
    """Giết cả cây tiến trình theo PID (taskkill /T trên Windows, kill thường nơi khác)."""
    if not pid:
        return
    if os.name == 'nt':
        # taskkill cũng phải có hạn: nó treo là worker treo theo, đúng bệnh COM treo đang chữa (#1155)
        with contextlib.suppress(subprocess.TimeoutExpired, OSError):
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    else:
        with contextlib.suppress(OSError):
            os.kill(pid, 9)


def excel(ten, *viec):
    """Mở db/ten bằng Excel thật, làm các việc rồi lưu (Excel ghi lại toàn bộ gói). viec: ('o', sheet, ô, giá trị) | ('them', tên sheet)
    | ('xoa', sheet) | ('luu',) chỉ lưu.

    COM chạy trong tiến trình con (excel_com_con.py) có hạn giờ BANIN_TEST_EXCEL_GIAY (mặc định
    120 giây): lệnh COM kẹt không ném lỗi nên thử-lại-COM/khóa file không cứu được worker xdist
    (Kiểm #717/#718/#719 treo gần 2 giờ mỗi lần, faulthandler #719 chỉ rõ ca này). Quá hạn thì
    giết cả tiến trình con lẫn EXCEL.EXE (PID con ghi ra file) rồi ném TimeoutError — test đỏ
    rõ ràng thay vì treo cả Kiểm tổng. Khóa một-Excel giữ ở tiến trình cha suốt lượt chạy con.
    Tiến trình con thoát lỗi (RuntimeError, Kiểm #729/#730: 4 phần test_rust_trung_python, gồm
    CO_E_CLASSSTRING 0x800401F3 khi Excel vừa bị giết/đang khởi động lại) hay quá hạn (TimeoutError,
    đã giết cả cây) thì thử lại tối đa 3 lần nữa với Excel mới, nghỉ giãn cách 5, 15 rồi 30 giây cho
    (Kiểm #731 phần [0] vẫn đỏ sau 3 lượt — Excel đăng ký lại chậm hơn 15 giây trên máy tải nặng)
    EXCEL.EXE cũ chết hẳn, file khôi phục nguyên trạng trước mỗi lượt thử lại (việc 'them'/'xoa'
    không bị áp hai lần); lỗi mọi lượt mới ném, kèm lỗi các lượt trước. Khóa một-Excel vẫn giữ
    từng lượt nên các worker không giẫm nhau; thử lại chỉ cứu Excel chập chờn, không che lỗi thật
    (lỗi thật lặp lại cả 4 lượt)."""
    def f(db):
        import time
        han = float(os.environ.get('BANIN_TEST_EXCEL_GIAY', '120'))
        goc = (db / ten).read_bytes()
        loi_truoc = []
        for luot in (1, 2, 3, 4):
            if luot > 1:
                (db / ten).write_bytes(goc)
                time.sleep((5, 15, 30)[luot - 2])
            try:
                _excel_mot_luot(db, ten, viec, han)
                return
            except (RuntimeError, TimeoutError) as e:
                if luot == 4:
                    raise type(e)(f'{e}\n(lượt thử lại sau lỗi các lượt đầu: {loi_truoc})') from e
                loi_truoc.append(e)
    return f


def _excel_mot_luot(db, ten, viec, han):
    with _khoa_excel(), tempfile.TemporaryDirectory(prefix='banin-excel-com-') as tam:
        tep_pid = str(Path(tam) / 'excel.pid')
        # -X utf8 + JSON ASCII thuần (ensure_ascii mặc định, tên sheet tiếng Việt thành \uXXXX):
        # tiến trình con không thừa hưởng -X utf8 của pytest cha, đọc stdin theo locale Windows
        # (cp1258/cp437) thì tên sheet 'THEO DÕI'/'An Phú' thành mojibake, Worksheets(tên) ném
        # DISP_E_BADINDEX tất định — thử lại bao nhiêu lượt cũng đỏ (subset #734 phần [0]/[1]/[6],
        # sau cả _com_lai 20 lượt lẫn 4 lượt của excel()). Con còn tự đọc stdin.buffer UTF-8.
        con = subprocess.Popen(
            [sys.executable, '-X', 'utf8', str(Path(__file__).with_name('excel_com_con.py'))],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding='utf-8', errors='replace')
        yeu_cau = json.dumps({'tep': str((db / ten).resolve()),
                              'viec': [list(v) for v in viec], 'tep_pid': tep_pid})
        try:
            _, loi = con.communicate(yeu_cau, timeout=han)
        except subprocess.TimeoutExpired:
            pid_excel = None
            with contextlib.suppress(OSError, ValueError):
                pid_excel = int(Path(tep_pid).read_text(encoding='ascii').strip())
            _giet(pid_excel)       # EXCEL.EXE trước: nó giữ file, con chỉ chờ COM trả lời
            _giet(con.pid)
            loi = ''
            with contextlib.suppress(subprocess.TimeoutExpired):
                _, loi = con.communicate(timeout=30)
            if con.poll() is None:      # taskkill không giết nổi con: giết thẳng, không để sót giữ khóa/file
                with contextlib.suppress(OSError):
                    con.kill()
                with contextlib.suppress(subprocess.TimeoutExpired):
                    con.wait(timeout=10)
            raise TimeoutError(
                f'Excel COM quá {han:g} giây không xong ({ten}, việc {list(viec)!r}) — '
                f'đã giết tiến trình con {con.pid} và EXCEL.EXE {pid_excel}; '
                f'lỗi con in ra: {loi.strip()[-2000:] or "(trống)"}')
        if con.returncode:
            raise RuntimeError(
                f'Excel COM tiến trình con lỗi mã {con.returncode} ({ten}, việc {list(viec)!r}):\n'
                f'{loi.strip()[-4000:]}')


def thu_muc(*duong):
    """Tạo thư mục ở chỗ lệnh sẽ ghi file (ghi file đó lỗi)."""
    def f(db):
        for d in duong:
            (db / d).mkdir(parents=True, exist_ok=True)
    return f


def nhu_excel(ten):
    """Giả file Excel đã lưu (máy không có Excel): mọi ô công thức có giá trị tính sẵn (số 999 sai), hai <col> liền nhau giống nhau gộp thành
    một dải (H:I ẩn của TỔNG HỢP) như Excel ghi."""
    def gop(m):
        cot = re.findall(r'<col ([^>]*)/>', m.group(0))
        ra = []
        for c in cot:
            tt = dict(re.findall(r'(\w+)="([^"]*)"', c))
            if ra:
                truoc = ra[-1]
                if (int(truoc['max']) + 1 == int(tt['min']) and {k: v for k, v in truoc.items() if k not in ('min', 'max')}
                        == {k: v for k, v in tt.items() if k not in ('min', 'max')}):
                    truoc['max'] = tt['max']
                    continue
            ra.append(tt)
        return '<cols>' + ''.join('<col ' + ' '.join(f'{k}="{v}"' for k, v in c.items()) + '/>' for c in ra) + '</cols>'

    def f(db):
        p = db / ten
        with zipfile.ZipFile(p) as z:
            phan = {i: z.read(i) for i in z.infolist()}
        with zipfile.ZipFile(p, 'w', zipfile.ZIP_DEFLATED) as z:
            for i, b in phan.items():
                if i.filename.startswith('xl/worksheets/sheet'):
                    x = b.decode('utf-8')
                    x = re.sub(r'(<f>[^<]*</f>)(<v></v>|(?=</c>))', r'\1<v>999</v>', x)
                    x = re.sub(r'<cols>.*?</cols>', gop, x)
                    b = x.encode('utf-8')
                z.writestr(i, b)
    return f


# sổ đã ghi (kèm sao lưu) rồi mới hỏng ở update_number.json: Rust nhường → hoàn tác sổ + sao lưu → Python ghi lại đúng một lần rồi chết
them('kc5_b5_nhuong_sau_ghi_so', BA + '|--chi-cap-nhat-so', chuan_bi=xa(thu_muc('dot/ocr_binh_an/log/cap_nhat_so.json')))
them('kc5_b5_nhuong_sau_ghi_so_ap', AP + '|--chi-cap-nhat-so', chuan_bi=xa(thu_muc('dot/ocr_an_phu/log/cap_nhat_so.json')))
# báo cáo ngày đã ghi rồi mới hỏng ở bao_cao_ngay.json (đổi tên đè lên thư mục: PermissionError như bản Python)
them('kc5_ngay_tom_tat_la_thu_muc', N + '|--khong-tinh-lai', chuan_bi=xa(noi(co_bao_cao(), thu_muc('bao_cao_ngay/bao_cao_ngay.json'))))
them('kc5_ngay_tao_moi_tom_tat_la_thu_muc', N + '|--khong-tinh-lai', chuan_bi=xa(thu_muc('bao_cao_ngay/bao_cao_ngay.json')))
# sổ / báo cáo ngày như đã qua Excel (không cần Excel): giá trị tính sẵn cũ phải bỏ như openpyxl, cột giữa dải <col> như openpyxl
them('kc5_b5_so_gia_excel', AP, chuan_bi=xa(nhu_excel(SO)))
them('kc5_b5_so_gia_excel_chi_cap_nhat', BA + '|--chi-cap-nhat-so', chuan_bi=xa(nhu_excel(SO)))
them('kc5_ngay_gia_excel', N + '|--khong-tinh-lai', chuan_bi=xa(noi(co_bao_cao(), _bg_ngay, nhu_excel(BC))))
them('kc5_ngay_gia_excel_lo', N, lo=True, chuan_bi=xa(noi(co_bao_cao(), _bg_ngay, nhu_excel(BC))))

if _co_excel():
    # Bước 5 ghi vào sổ theo dõi Excel đã lưu (bản Rust chỉ sửa ô đổi trong gói của Excel)
    them('kc5_b5_so_excel', AP, chuan_bi=xa(excel(SO, ('luu',))))
    them('kc5_b5_so_excel_sua_tay', AP + '|--tach-chua-dat', chuan_bi=xa(excel(SO, ('o', 'THEO DÕI', 'Z3', 'ghi tay'), ('them', 'Ghi chú'))))
    them('kc5_b5_so_excel_chi_cap_nhat', BA + '|--chi-cap-nhat-so', chuan_bi=xa(excel(SO, ('luu',))))
    them('kc5_b5_so_excel_gom', '5|--ca-xa|--kem-ddk|--tach-chua-dat', chuan_bi=xa(excel(SO, ('luu',))))
    them('kc5_b5_so_excel_don', DK + '|--xuat-ho-so|theo-ho-so', chuan_bi=xa(excel(SO, ('luu',))))
    # báo cáo ngày người dùng sửa trong Excel: số nhập tay, sheet riêng, xóa sheet thôn, thôn mới trong thon.json
    them('kc5_ngay_excel', N + '|--khong-tinh-lai', chuan_bi=xa(noi(co_bao_cao(), _bg_ngay, excel(BC, ('luu',)))))
    them('kc5_ngay_excel_sua_tay', N + '|--khong-tinh-lai',
         chuan_bi=xa(noi(co_bao_cao(), _bg_ngay, excel(BC, ('o', 'An Phú', 'H8', 1), ('o', 'An Phú', 'I8', 4), ('o', 'Bình An', 'K7', '01/11/2026'),
                                                        ('them', 'Biểu đồ của tôi')))))
    them('kc5_ngay_excel_xoa_thon', N + '|--khong-tinh-lai', chuan_bi=xa(noi(co_bao_cao(), excel(BC, ('xoa', 'Đông Hải')))))
    them('kc5_ngay_excel_them_thon', N + '|--khong-tinh-lai',
         chuan_bi=xa(noi(co_bao_cao(thon=('An Phú', 'Bình An')), excel(BC, ('o', 'An Phú', 'H8', 2)),
                         thay_json('thon.json', thon=['An Phú', 'Bình An', 'Cầu Đá', 'Đông Hải', 'Thôn Mới']))))
    them('kc5_ngay_excel_lo', N, lo=True, chuan_bi=xa(noi(co_bao_cao(), _bg_ngay, excel(BC, ('o', 'An Phú', 'H8', 1)))))
    them('kc5_ngay_hai_luot_excel', N + '|--khong-tinh-lai', N + '|--khong-tinh-lai', chuan_bi=xa(noi(co_bao_cao(), excel(BC, ('luu',)))))
