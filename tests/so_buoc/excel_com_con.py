"""Tiến trình con chạy Excel COM thật cho ca_kiem_cheo_b5.excel() — đọc JSON ở stdin:
{"tep": đường dẫn file, "viec": [[...]...], "tep_pid": file ghi PID của EXCEL.EXE}.

Vì sao tiến trình riêng: lệnh COM kẹt (hộp thoại modal, Excel chết nửa chừng) không ném lỗi,
_com_lai không cứu được và worker xdist treo vô hạn (Kiểm #717/#718/#719 — faulthandler #719
chỉ rõ test_rust_trung_python kẹt trong ca Excel này từ đầu). Tiến trình cha giữ khóa
_khoa_excel, đặt hạn giờ và giết cả tiến trình con lẫn EXCEL.EXE (PID ghi ra tep_pid ngay khi
DispatchEx xong, vì COM server do DCOM khởi động, không nằm trong cây tiến trình con) khi quá
hạn — test đỏ rõ ràng thay vì treo cả Kiểm tổng."""

import json
import sys


def doc_yeu_cau(du_lieu):
    """JSON yêu cầu từ byte stdin, luôn UTF-8: cha ghi UTF-8 (tên sheet tiếng Việt), con chạy
    không có -X utf8 thì sys.stdin theo locale Windows (cp1258/cp437) làm mojibake tên sheet →
    Worksheets(tên) DISP_E_BADINDEX tất định, thử lại không cứu được (subset #734)."""
    return json.loads(du_lieu.decode('utf-8'))


def _com_lai(viec, lan=20):
    """Gọi một lệnh COM, Excel bận thì chờ rồi gọi lại: Excel đang xử lý lệnh khác trả
    RPC_E_CALL_REJECTED (0x80010001) / RPC_E_SERVERCALL_RETRYLATER (0x8001010A) /
    RPC_E_DISCONNECTED (0x80010108, tiến trình vừa thoát), CO_E_CLASSSTRING (0x800401F3, Excel vừa
    bị giết ở lượt trước chưa đăng ký lại — Kiểm #730) và CO_E_SERVER_EXEC_FAILURE (0x80080005,
    máy quá tải không sinh nổi EXCEL.EXE) và DISP_E_EXCEPTION (0x80020009, mã trong
    DISP_E_BADINDEX 0x8002000B khi Worksheets chưa nạp xong lúc Excel vừa khởi động lại —
    subset #733 phần [0]/[1]/[6] đỏ cả 4 lượt thử lại của tiến trình cha) — flake Kiểm
    #687/#689/#730/#733, Quit cũng bị
    từ chối nên Excel còn sống giữ file. Chỉ thử lại đúng ba mã đó, tối đa ~10 giây; lỗi khác,
    hoặc hết lượt thử lại, vẫn ném ra — không che lỗi thật. Lệnh kẹt hẳn không ném lỗi thì hạn
    giờ của tiến trình cha xử lý (giết cả cây), không phải hàm này."""
    import time

    import pythoncom
    for i in range(lan):
        try:
            return viec()
        except pythoncom.com_error as e:
            # DISP_E_EXCEPTION chỉ thử lại khi mã trong là DISP_E_BADINDEX (Worksheets chưa nạp
            # xong); ngoại lệ COM thật khác vẫn ném ngay, không che lỗi thật
            trong = e.excepinfo[5] if getattr(e, 'excepinfo', None) and len(e.excepinfo) > 5 else None
            if (e.hresult not in (-2147418111, -2147417846, -2147417848, -2147221005, -2146959355)
                    and not (e.hresult == -2147352567 and trong == -2147352565)) or i == lan - 1:
                raise
            time.sleep(0.5)


def _ghi_pid_excel(xl, tep_pid):
    """Ghi PID của EXCEL.EXE để tiến trình cha giết được khi COM kẹt; không ghi được cũng không
    chặn ca kiểm (cha vẫn giết được tiến trình con, Excel sót lại giữ file thì test đỏ rõ)."""
    try:
        import ctypes
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(int(xl.Hwnd), ctypes.byref(pid))
        if pid.value:
            with open(tep_pid, 'w', encoding='ascii') as f:
                f.write(str(pid.value))
    except Exception:
        pass


def main():
    yeu_cau = doc_yeu_cau(sys.stdin.buffer.read())
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    try:
        xl = _com_lai(lambda: win32com.client.DispatchEx('Excel.Application'))
        _ghi_pid_excel(xl, yeu_cau['tep_pid'])
        try:
            _com_lai(lambda: setattr(xl, 'Visible', False))
            _com_lai(lambda: setattr(xl, 'DisplayAlerts', False))
            # không hộp thoại modal nào được chặn Workbooks.Open/Save vô hạn (macro, link ngoài,
            # sự kiện workbook) — DisplayAlerts=False chưa đủ cho các hộp này (Kiểm #717)
            _com_lai(lambda: setattr(xl, 'AutomationSecurity', 3))   # msoAutomationSecurityForceDisable
            _com_lai(lambda: setattr(xl, 'AskToUpdateLinks', False))
            _com_lai(lambda: setattr(xl, 'EnableEvents', False))
            wb = _com_lai(lambda: xl.Workbooks.Open(yeu_cau['tep'], 0, False))
            try:
                for v in yeu_cau['viec']:
                    if v[0] == 'o':
                        _com_lai(lambda v=v: setattr(wb.Worksheets(v[1]).Range(v[2]), 'Value', v[3]))
                    elif v[0] == 'them':
                        _com_lai(lambda v=v: setattr(wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count)), 'Name', v[1]))
                    elif v[0] == 'xoa':
                        _com_lai(lambda v=v: wb.Worksheets(v[1]).Delete())
            except pythoncom.com_error as e:
                # đỏ thì nói rõ sheet Excel thật có gì + việc đang làm: DISP_E_BADINDEX vì tên
                # sheet lệch (mã hóa) khác hẳn Worksheets chưa nạp xong (subset #734)
                try:
                    ten_sheet = [wb.Worksheets(i).Name for i in range(1, wb.Worksheets.Count + 1)]
                except Exception:
                    ten_sheet = '(không liệt kê được)'
                raise RuntimeError(f'Excel COM lỗi {e.hresult} khi làm {yeu_cau["viec"]!r}; '
                                   f'sheet trong file: {ten_sheet!r}') from e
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


if __name__ == '__main__':
    main()
