"""
Gọi Google Sheets API v4 bằng REST trên cùng phiên HTTP đã xác thực với Drive (xac_thuc.phien_http), cùng cơ chế thử lại và
phân loại lỗi của drive_rest (429 / 5xx / lỗi mạng: chờ giãn dần, theo Retry-After).

Hạn mức: 60 lượt đọc + 60 lượt ghi mỗi phút cho mỗi người dùng, 300 cho cả dự án
(https://developers.google.com/workspace/sheets/api/limits). Số lời gọi mỗi thao tác của lớp bảng ghi ở docstring kho/bang.py: sửa
một dòng có sẵn (upsert_theo_khoa — Lưu một dòng Rà soát OCR / Sổ theo dõi, tự lưu ô Bản đồ) = 2 đọc + 2 ghi (đọc bảng, ghi ô, đọc
lại cột khóa, ghi _NHAT_KY; người dùng chốt giữ 29/10/2026 — docs/kho-drive.md mục 5.5), trang vẽ lại sau Lưu thường thêm 1 đọc.
Không có compare-and-swap: batchUpdate nguyên tử trong một lời gọi nhưng người khác vẫn sửa xen giữa hai lời gọi.
"""

from urllib.parse import quote

from kho.drive_rest import DriveRest

GOC_SHEETS = 'https://sheets.googleapis.com/v4/spreadsheets'


class SheetsRest(DriveRest):
    """DriveRest + các lời gọi Sheets (một đối tượng cho cả hai, chung phiên và chung bộ thử lại)."""

    def sheets_lay(self, sheet_id, fields=None, ranges=None, include_grid=False):
        """spreadsheets.get: thuộc tính bảng, các tab (ẩn/hiện, ô gộp, kiểm tra dữ liệu, vùng khóa…)."""
        params = {'includeGridData': str(bool(include_grid)).lower()}
        if fields:
            params['fields'] = fields
        if ranges:
            params['ranges'] = list(ranges)
        return self._goi('GET', f'{GOC_SHEETS}/{sheet_id}', params=params).json()

    def sheets_doc(self, sheet_id, ranges, gia_tri='UNFORMATTED_VALUE', ngay='SERIAL_NUMBER', chieu='ROWS'):
        """values.batchGet nhiều vùng một lượt → [values của từng vùng] (vùng trống → [])."""
        params = {'ranges': list(ranges), 'valueRenderOption': gia_tri, 'majorDimension': chieu}
        if gia_tri != 'FORMATTED_VALUE':
            params['dateTimeRenderOption'] = ngay
        d = self._goi('GET', f'{GOC_SHEETS}/{sheet_id}/values:batchGet', params=params).json()
        return [v.get('values') or [] for v in d.get('valueRanges') or []]

    def sheets_ghi_gia_tri(self, sheet_id, vung, gia_tri, kieu_nhap='RAW'):
        """values.update một vùng (kieu_nhap 'RAW' giữ nguyên chuỗi; 'USER_ENTERED' như người gõ: đọc số, ngày, công thức theo locale)."""
        return self._goi('PUT', f'{GOC_SHEETS}/{sheet_id}/values/{quote(vung, safe="")}', params={'valueInputOption': kieu_nhap},
                         json={'range': vung, 'majorDimension': 'ROWS', 'values': gia_tri}).json()

    def sheets_ghi_nhieu(self, sheet_id, du_lieu, kieu_nhap='RAW'):
        """values.batchUpdate: nhiều vùng trong một lời gọi; du_lieu = [(vùng A1, [[giá trị…]…])…], '' xóa ô."""
        body = {'valueInputOption': kieu_nhap, 'data': [{'range': v, 'majorDimension': 'ROWS', 'values': g} for v, g in du_lieu]}
        return self._goi('POST', f'{GOC_SHEETS}/{sheet_id}/values:batchUpdate', json=body).json()

    def sheets_noi_dong(self, sheet_id, vung, gia_tri, kieu_nhap='RAW', chen=True, thu_lai_mang=False):
        """values.append sau bảng dữ liệu trong vùng: chen=True chèn dòng mới (INSERT_ROWS), False ghi vào dòng trống sẵn có (OVERWRITE).
        Không lũy đẳng: mặc định lỗi mạng / hết giờ đọc không gửi lại (máy chủ có thể đã chèn) mà ném KhoMatKetNoi — bên gọi đọc lại
        bảng rồi mới quyết gửi lại (kho/bang.py); thu_lai_mang=True khi dòng trùng vô hại (nhật ký)."""
        return self._goi('POST', f'{GOC_SHEETS}/{sheet_id}/values/{quote(vung, safe="")}:append',
                         params={'valueInputOption': kieu_nhap, 'insertDataOption': 'INSERT_ROWS' if chen else 'OVERWRITE'},
                         json={'range': vung, 'majorDimension': 'ROWS', 'values': gia_tri}, thu_lai_mang=thu_lai_mang).json()

    def sheets_cap_nhat(self, sheet_id, requests, tra_ve=False):
        """batchUpdate: mọi request chạy nguyên tử theo thứ tự trong một lời gọi."""
        body = {'requests': list(requests)}
        if tra_ve:
            body['includeSpreadsheetInResponse'] = True
        return self._goi('POST', f'{GOC_SHEETS}/{sheet_id}:batchUpdate', json=body).json()
