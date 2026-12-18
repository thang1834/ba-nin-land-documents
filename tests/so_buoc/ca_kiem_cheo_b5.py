"""Ca so thêm của lượt kiểm chéo GĐ3 Bước 5 / báo cáo ngày (23/11/2026): file đã qua Excel thật — sổ theo dõi và báo cáo ngày người dùng
mở, sửa, lưu trong Excel (chuỗi dùng chung, kiểu ô, calcChain, phần mở rộng x14 do Excel ghi, khác hẳn file openpyxl dựng), thêm / xóa sheet
thôn (chỉ trên Windows cài Excel — COM qua pywin32); và ca bản Rust nhường SAU khi đã ghi sổ / báo cáo (file tóm tắt bị một thư mục
chiếm chỗ): hoàn tác phải trả cây về như cũ trước khi bản Python chạy lại. Nạp ở cuối ca_buoc.py."""

import contextlib
import os
import re
import tempfile
import zipfile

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


def _com_lai(viec, lan=20):
    """Gọi một lệnh COM, Excel bận thì chờ rồi gọi lại: nhiều worker xdist cùng DispatchEx trên một máy, Excel đang xử lý
    lệnh khác trả RPC_E_CALL_REJECTED (0x80010001, "Call was rejected by callee") / RPC_E_SERVERCALL_RETRYLATER
    (0x8001010A) / RPC_E_DISCONNECTED (0x80010108, tiến trình vừa thoát) — flake Kiểm #687/#689, Quit cũng bị từ chối
    nên Excel còn sống giữ file. Chỉ thử lại đúng ba mã bận/mất kết nối đó, tối đa ~10 giây; lỗi khác, hoặc hết lượt
    thử lại, vẫn ném ra như cũ — không che lỗi thật của ca kiểm."""
    import time

    import pythoncom
    for i in range(lan):
        try:
            return viec()
        except pythoncom.com_error as e:
            if e.hresult not in (-2147418111, -2147417846, -2147417848) or i == lan - 1:
                raise
            time.sleep(0.5)


@contextlib.contextmanager
def _khoa_excel():
    """Một Excel COM tại một thời điểm trên cả máy, kể cả 4 worker xdist: flake Kiểm #687/#689
    (RPC_E_CALL_REJECTED / RPC_E_DISCONNECTED khi nhiều worker cùng DispatchEx) và Kiểm #717 treo
    ở ~60% với Windows fatal exception 0x80010108 rồi đứng yên gần 2 giờ — lệnh COM kẹt không ném
    lỗi nên _com_lai không cứu được, chỉ còn cách không cho các Excel giẫm nhau. Khóa file qua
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


def excel(ten, *viec):
    """Mở db/ten bằng Excel thật, làm các việc rồi lưu (Excel ghi lại toàn bộ gói). viec: ('o', sheet, ô, giá trị) | ('them', tên sheet)
    | ('xoa', sheet) | ('luu',) chỉ lưu."""
    def f(db):
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        try:
            with _khoa_excel():
                xl = _com_lai(lambda: win32com.client.DispatchEx('Excel.Application'))
                try:
                    _com_lai(lambda: setattr(xl, 'Visible', False))
                    _com_lai(lambda: setattr(xl, 'DisplayAlerts', False))
                    # không hộp thoại modal nào được chặn Workbooks.Open/Save vô hạn (macro, link ngoài,
                    # sự kiện workbook) — DisplayAlerts=False chưa đủ cho các hộp này (Kiểm #717)
                    _com_lai(lambda: setattr(xl, 'AutomationSecurity', 3))   # msoAutomationSecurityForceDisable
                    _com_lai(lambda: setattr(xl, 'AskToUpdateLinks', False))
                    _com_lai(lambda: setattr(xl, 'EnableEvents', False))
                    wb = _com_lai(lambda: xl.Workbooks.Open(str((db / ten).resolve()), 0, False))
                    for v in viec:
                        if v[0] == 'o':
                            _com_lai(lambda v=v: setattr(wb.Worksheets(v[1]).Range(v[2]), 'Value', v[3]))
                        elif v[0] == 'them':
                            _com_lai(lambda v=v: setattr(wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count)), 'Name', v[1]))
                        elif v[0] == 'xoa':
                            _com_lai(lambda v=v: wb.Worksheets(v[1]).Delete())
                    _com_lai(wb.Save)
                    _com_lai(lambda: wb.Close(False))
                except BaseException:
                    try:
                        _com_lai(xl.Quit)      # đóng Excel để không giữ file, nhưng không che lỗi gốc ở trên
                    except Exception:
                        pass
                    raise
                _com_lai(xl.Quit)
        finally:
            pythoncom.CoUninitialize()
    return f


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


# sổ đã ghi (kèm sao lưu) rồi mới hỏng ở cap_nhat_so.json: Rust nhường → hoàn tác sổ + sao lưu → Python ghi lại đúng một lần rồi chết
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
