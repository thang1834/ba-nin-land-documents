"""Chặn tuyến ghi quên nhật ký: mọi tuyến POST / PUT / PATCH / DELETE của máy chủ trung tâm hoặc dẫn tới `nhat_ky.ghi` / `M.NhatKy(`
(bắc cầu qua các hàm của trung_tam/ — phân tích AST theo tên module, không chạy máy chủ), hoặc nằm trong MIEN kèm lý do. Danh sách MIEN
thừa (tuyến không còn, hoặc tuyến đã có nhật ký) cũng hỏng."""

import ast
from pathlib import Path

import pytest

pytest.importorskip('fastapi')
pytest.importorskip('sqlalchemy')

GOC = Path(__file__).resolve().parents[2] / 'trung_tam'
GHI = {'POST', 'PUT', 'PATCH', 'DELETE'}

# 'PHƯƠNG THỨC đường dẫn': lý do không cần nhật ký
_DON_MO = 'đơn đang mở là bản tạm của trang Nhập đơn (bị dọn) — lưu thành đơn mới có nhật ký'
_XEM = 'chỉ tính / dựng từ dữ liệu gửi lên, không ghi gì vào CSDL'
_KIEM = 'chỉ kiểm, trả kết quả cho trang — không ghi gì'
_TEP = 'nội dung vào kho tệp theo sha256, chưa thuộc bản ghi nào — gắn vào đơn / hồ sơ mới có nhật ký'
_TRIPOD = 'lệnh chụp giữa máy tính và điện thoại (bảng tạm tripod) — ảnh về thành trang hồ sơ / đơn mới có nhật ký'
_MAY = 'nhịp của máy làm việc (gia hạn, nhật ký đang chạy, thông tin máy), gọi mỗi vài giây'
_VE = 'chỉ cấp vé tải — lượt tải bằng vé ghi nhật ký tai_zip'
MIEN = {
    'POST /api/v1/quan-tri-dia-ban/kiem-ten': _KIEM,
    'POST /api/v1/quan-tri-dia-ban/thon/kiem': _KIEM,
    'POST /api/v1/quan-tri-dia-ban/quy-doi-to/thu': _KIEM,
    'PUT /api/v1/dia-ban/{id_}/dang-lam': 'nhịp báo ai đang mở hồ sơ nào (bảng tạm dang_lam, tự hết hạn)',
    'DELETE /api/v1/dia-ban/{id_}/dang-lam': 'nhịp báo ai đang mở hồ sơ nào (bảng tạm dang_lam, tự hết hạn)',
    'POST /api/v1/phien-ocr/{id_}/chia-gop/{ma_chia}/ve-tai': _VE,
    'POST /api/v1/bao-cao/{id_}/ho-so/ve-tai': _VE,
    'PUT /api/v1/phien-ocr/{id_}/chia-gop/nap': 'bảng nạp tạm để so (tự xóa sau hạn) — bấm Ghi mới đổi bảng chính và có nhật ký gop',
    'POST /api/v1/phien-ocr/{id_}/chia-gop/so-sanh': _KIEM,
    'POST /api/v1/viec/{id_}/gia-han': _MAY,
    'POST /api/v1/tho/viec/{id_}/nhat-ky': _MAY,
    'PUT /api/v1/tho/thong-tin': _MAY,
    'POST /api/v1/nhap/tep/thieu': _KIEM,
    'POST /api/v1/nhap/dia-ban/{id_}/ban-do/to-khac': _KIEM,
    'PUT /api/v1/nhap/tep/{sha256}': _TEP,
    'POST /api/v1/dia-ban/{id_}/tep/thieu': _KIEM,
    'PUT /api/v1/dia-ban/{id_}/tep/{sha256}': _TEP,
    'POST /api/v1/tiep-nhan/{id_}/trang/{trang_id}/doc-vung': 'đọc mã trong vùng khoanh, chỉ trả chữ — bấm Xác nhận mã mới ghi',
    'POST /api/v1/dia-ban/{id_}/don-mo': _DON_MO,
    'POST /api/v1/don-mo/{id_}/anh': _DON_MO,
    'DELETE /api/v1/don-mo/{id_}/anh/{loai}': _DON_MO,
    'PUT /api/v1/don-mo/{id_}/ket-qua': _DON_MO,
    'POST /api/v1/don-mo/{id_}/dong': _DON_MO,
    'POST /api/v1/dia-ban/{id_}/nhap-don/phien': _DON_MO,
    'POST /api/v1/dia-ban/{id_}/nhap-don/anh': _DON_MO,
    'POST /api/v1/dia-ban/{id_}/nhap-don/mo-da-luu': _DON_MO,
    'POST /api/v1/dia-ban/{id_}/nhap-don/dung-don': _XEM,
    'POST /api/v1/dia-ban/{id_}/nhap-don/xem-truoc': _XEM,
    'POST /api/v1/dia-ban/{id_}/nhap-don/word': _XEM,
    'POST /api/v1/dia-ban/{id_}/nhap-don/pdf': _XEM,
    'POST /api/v1/dia-ban/{id_}/nhap-don/thua': _KIEM,
    'POST /api/v1/dia-ban/{id_}/nhap-don/phieu-ke-thua': _XEM,
    'POST /api/v1/dia-ban/{id_}/nhap-don/phieu-ke-thua/word': _XEM,
    'POST /api/v1/dia-ban/{id_}/nhap-don/phieu-ke-thua/pdf': _XEM,
    'POST /api/v1/dia-ban/{id_}/nhap-don/phieu-ke-thua/doc': 'đọc Tờ / Thửa trên ảnh phiếu, chỉ trả kết quả cho trang — không ghi gì',
    'POST /api/v1/tien-do/moc': 'mốc số liệu hàng ngày trang tự chụp, không phải dữ liệu người dùng sửa',
    'POST /api/v1/dia-ban/{id_}/tripod/bat': _TRIPOD,
    'POST /api/v1/dia-ban/{id_}/tripod/tat': _TRIPOD,
    'POST /api/v1/dia-ban/{id_}/tripod/chup': _TRIPOD,
    'POST /api/v1/tripod/lenh/{lenh_id}/loi': _TRIPOD,
    'POST /api/v1/dia-ban/{id_}/buoc-0': _KIEM,
    'POST /api/v1/dia-ban/{id_}/buoc-1/kiem': _KIEM,
    'POST /api/v1/viec/{id_}/doi-ten/ke-hoach': _KIEM,
}

HUONG_DAN = ('Tuyến ghi chưa có nhật ký: {}.\nGọi nhat_ky.ghi(phien, ai, <hành động>, <đối tượng>, <id>, truoc=…, sau=…, dia_ban_id=…) trong cùng '
             'giao dịch với thay đổi (trung_tam/nhat_ky.py); tuyến thật sự không cần (xem trước, gia hạn, việc tạm…) thì thêm vào MIEN của '
             'tests/may_chu_trung_tam/test_nhat_ky_du.py kèm lý do.')


def _ten_module(duong):
    phan = duong.relative_to(GOC.parent).with_suffix('').parts
    return '.'.join(phan[:-1] if phan[-1] == '__init__' else phan)


class _Module:
    """Hàm của một module (kể cả phương thức, gọi bằng tên trần) và tên nào trong đó trỏ tới module / hàm khác của trung_tam."""

    def __init__(self, ten, cay, cac_module):
        self.ten, self.ham, self.ten_ngoai = ten, {}, {}
        for nut in cay.body:
            if isinstance(nut, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.ham[nut.name] = nut
            elif isinstance(nut, ast.ClassDef):
                for con in nut.body:
                    if isinstance(con, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        self.ham.setdefault(con.name, con)
        for nut in ast.walk(cay):
            if isinstance(nut, ast.ImportFrom) and nut.level == 0 and (nut.module or '').split('.')[0] == 'trung_tam':
                for a in nut.names:
                    day_du = f'{nut.module}.{a.name}'
                    self.ten_ngoai[a.asname or a.name] = (day_du, None) if day_du in cac_module else (nut.module, a.name)

    def dich(self, nut):
        """Biểu thức tên / thuộc tính → (module, hàm) của trung_tam, hoặc None."""
        if isinstance(nut, ast.Name):
            if nut.id in self.ham:
                return self.ten, nut.id
            mod, ham = self.ten_ngoai.get(nut.id, (None, None))
            return (mod, ham) if ham else None
        if isinstance(nut, ast.Attribute) and isinstance(nut.value, ast.Name):
            mod, ham = self.ten_ngoai.get(nut.value.id, (None, None))
            return (mod, nut.attr) if mod and not ham else None
        return None


def _doc_ma():
    cac = {_ten_module(d): ast.parse(d.read_text(encoding='utf-8')) for d in GOC.rglob('*.py') if 'migrations' not in d.parts}
    return {t: _Module(t, c, cac) for t, c in cac.items()}


def _tham_chieu(nut):
    """Mọi tên / thuộc tính trong thân hàm, trừ trong add_task(…): việc nền chạy sau khi trả lời không thay nhật ký của chính tuyến."""
    for con in ast.iter_child_nodes(nut):
        if isinstance(con, ast.Call) and isinstance(con.func, ast.Attribute) and con.func.attr == 'add_task':
            continue
        if isinstance(con, (ast.Name, ast.Attribute)):
            yield con
        yield from _tham_chieu(con)


class _Soat:
    def __init__(self, ma):
        self.ma, self.nho = ma, {}

    def co(self, mod, ham):
        """Hàm (mod, ham) có dẫn tới chỗ ghi nhật ký không."""
        if (mod, ham) in (('trung_tam.nhat_ky', 'ghi'), ('trung_tam.mo_hinh', 'NhatKy')):
            return True
        da_xem, cho = set(), [(mod, ham)]
        while cho:
            k = cho.pop()
            if k in da_xem or k[0] not in self.ma or k[1] not in self.ma[k[0]].ham:
                continue
            da_xem.add(k)
            if k not in self.nho:
                m = self.ma[k[0]]
                dich, ghi = set(), False
                nut_ham = m.ham[k[1]]
                for dong in nut_ham.body:
                    for x in (dong, *ast.walk(dong)):
                        if isinstance(x, ast.Call) and m.dich(x.func) == ('trung_tam.mo_hinh', 'NhatKy'):
                            ghi = True
                    for x in _tham_chieu(dong):
                        d = m.dich(x)
                        if d == ('trung_tam.nhat_ky', 'ghi'):
                            ghi = True
                        elif d:
                            dich.add(d)
                self.nho[k] = ghi, dich
            ghi, dich = self.nho[k]
            if ghi:
                return True
            cho.extend(dich)
        return False


def cac_tuyen_ghi():
    """{'PHƯƠNG THỨC đường dẫn': (module, hàm)} của mọi tuyến ghi app gắn (trung_tam/ung_dung.CAC_ROUTER)."""
    from trung_tam.ung_dung import CAC_ROUTER
    ra = {}
    for mod in CAC_ROUTER:
        for r in mod.router.routes:
            for pt in sorted(set(r.methods or ()) & GHI):
                ra[f'{pt} {r.path}'] = (r.endpoint.__module__, r.endpoint.__qualname__)
    return ra


@pytest.fixture(scope='module')
def ket_qua():
    soat = _Soat(_doc_ma())
    tuyen = cac_tuyen_ghi()
    return tuyen, {t for t, (mod, ham) in tuyen.items() if soat.co(mod, ham)}


def test_moi_tuyen_ghi_co_nhat_ky(ket_qua):
    tuyen, co = ket_qua
    assert len(tuyen) > 100                                    # app đổi cách gắn tuyến mà không đọc được gì thì hỏng ở đây, không qua lặng lẽ
    thieu = sorted(set(tuyen) - co - set(MIEN))
    assert not thieu, HUONG_DAN.format(', '.join(thieu))


def test_danh_sach_mien_khong_thua(ket_qua):
    tuyen, co = ket_qua
    la = sorted(set(MIEN) - set(tuyen))
    assert not la, f'MIEN có tuyến không còn: {la} — bỏ khỏi danh sách.'
    thua = sorted(set(MIEN) & co)
    assert not thua, f'MIEN có tuyến đã ghi nhật ký: {thua} — bỏ khỏi danh sách.'
    assert all(len(v) > 15 for v in MIEN.values())
