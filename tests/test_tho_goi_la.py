"""Máy thợ không tin thứ máy chủ gửi (28/11/2026): gói vùng tạm có `_tho.json` độc — script ngoài danh sách cho phép, đối số / đường
dẫn tuyệt đối hay có "..", sha256 sai dạng — thì việc bị từ chối (báo lỗi kèm lý do, không thử lại): không lệnh nào chạy, không tệp nào
được kéo, không gì được ghi ngoài vùng tạm. Máy chủ giả trong tiến trình test, không cần CSDL. Cùng bảng ca với bản Rust
(rust/crates/tho/src/viec.rs `kiem_goi_tu_choi_goi_doc`); hai bản chạy thật cùng kịch bản: tests/test_tho_rust_kc.py."""

import hashlib
import io
import json
import sys
import zipfile

import pytest

from trung_tam import day_len, tho

SHA = hashlib.sha256(b'x').hexdigest()                  # tệp máy chủ giả trả cho mọi sha256
VIEC = {'id': 41, 'lan_nhan': 1, 'tham_so': {}}
GOI_BUOC = {'ma_dia_ban': 't/x', 'dia_ban_id': 5, 'tep': [{'duong': 'data/t/x/a.dgn', 'sha256': SHA, 'co': 1}],
            'thu_muc_dia_ban': 'data/t/x', 'day': ['ban_do/bo_a/'], 'bo_qua': [], 'truoc': {}, 'tham_so': {'bo': 'bo_a'},
            'script': 'xuat_ban_do.py', 'doi_so': ['--bo', 'bo_a', '--dgn', '{dia_ban}/dau_vao/a.dgn', '--ghi-de', '--to', '81']}
TS_OCR = {'don_vi': 'Thôn A', 'ma_phien': 'p1', 'ocr_lai': ['AB 1']}
GOI_OCR = {'ma_dia_ban': 't/x', 'dia_ban_id': 5, 'tep': [{'duong': 'data/t/x/a.pdf', 'sha256': SHA, 'co': 1}],
           'thu_muc_nguon': 'data/t/x/quet/Thôn A', 'ma_phien': 'p1', 'nguon': {}, 'tham_so': TS_OCR}
DUONG, SCRIPT, THAM_SO = ('gói vùng tạm có đường dẫn lạ: ', 'gói vùng tạm gọi chương trình lạ: ', 'gói vùng tạm có tham số lạ: ')

# (khóa của _tho.json đổi, giá trị độc, lý do từ chối)
CA_BUOC = [
    ('script', '1_process_land_data.py', SCRIPT + '1_process_land_data.py'),          # Bước 1 nay chạy ở máy chủ: máy thợ không nhận
    ('script', '../xuat_ban_do.py', SCRIPT + '../xuat_ban_do.py'),
    ('script', 'C:\\Windows\\x.py', SCRIPT + 'C:\\Windows\\x.py'),
    ('doi_so', ['--out', 'x'], THAM_SO + '--out'),                                    # cờ có thật của script nhưng kế hoạch không dùng
    ('doi_so', ['--dgn', 'C:\\x.dgn'], THAM_SO + 'C:\\x.dgn'),
    ('doi_so', ['--dgn', '{dia_ban}/../../x.dgn'], DUONG + '../../x.dgn'),
    ('doi_so', ['--dgn', 'x{dia_ban}/a.dgn'], THAM_SO + 'x{dia_ban}/a.dgn'),
    ('doi_so', ['--bo', '..'], THAM_SO + '..'),
    ('thu_muc_dia_ban', '../ngoai', DUONG + '../ngoai'),
    ('thu_muc_dia_ban', 'C:/ngoai', DUONG + 'C:/ngoai'),
    ('day', ['ban_do/bo_a/', '../..'], DUONG + '../..'),
    ('day', ['/ngoai'], DUONG + '/ngoai'),
    ('ma_dia_ban', '../../x', DUONG + '../../x'),
    ('tep', [{'duong': '/ngoai/a.dgn', 'sha256': 'ab', 'co': 1}], DUONG + '/ngoai/a.dgn'),
    ('tep', [{'duong': 'a/../../b.dgn', 'sha256': 'ab', 'co': 1}], DUONG + 'a/../../b.dgn'),
    ('tep', [{'duong': 'a.dgn', 'sha256': '..\\..\\x', 'co': 1}], 'gói vùng tạm có sha256 lạ'),
    # thành phần Win32 đổi nghĩa / không ghi đúng tên: chỉ chấm và khoảng trắng, kết thúc bằng khoảng trắng, tên thiết bị
    ('thu_muc_dia_ban', '.. /.. /ngoai', DUONG + '.. /.. /ngoai'),
    ('thu_muc_dia_ban', ' ../x', DUONG + ' ../x'),
    ('thu_muc_dia_ban', '   ', DUONG + '   '),
    ('thu_muc_dia_ban', 'data/.../x', DUONG + 'data/.../x'),
    ('thu_muc_dia_ban', 'data/x /y', DUONG + 'data/x /y'),
    ('thu_muc_dia_ban', 'data/a\tb', DUONG + 'data/a\tb'),
    ('thu_muc_dia_ban', 'data/a.txt:x', DUONG + 'data/a.txt:x'),
    ('day', ['data/NUL'], DUONG + 'data/NUL'),
    ('day', ['data/nul.txt'], DUONG + 'data/nul.txt'),
    ('day', ['Com1 .x/a'], DUONG + 'Com1 .x/a'),
    ('day', ['lpt9'], DUONG + 'lpt9'),
    ('doi_so', ['--bo', 'NUL'], THAM_SO + 'NUL'),
    ('doi_so', ['--bo', 'bo_a '], THAM_SO + 'bo_a '),
    # sai kiểu
    ('tep', {}, THAM_SO + 'tep'),
    ('day', 'ket_qua', THAM_SO + 'day'),
    ('doi_so', '--bo', THAM_SO + 'doi_so'),
    ('script', 5, SCRIPT + '5'),
]
CA_OCR = [
    ('thu_muc_nguon', '../../Documents', DUONG + '../../Documents'),
    ('ma_phien', '../p', DUONG + '../p'),
    ('tep', [{'duong': 'D:\\a.pdf', 'sha256': 'ab', 'co': 1}], DUONG + 'D:\\a.pdf'),
    ('tham_so', {'don_vi': '../../Documents', 'ma_phien': 'p1'}, DUONG + '../../Documents'),
    ('tham_so', {'don_vi': 'Thôn A', 'ma_phien': 'C:\\p'}, DUONG + 'C:\\p'),
    ('tham_so', {'don_vi': 'Thôn A', 'ma_phien': 'p1', 'ocr_lai': ['AB 1', '--source']}, THAM_SO + '--source'),
    ('tham_so', {'don_vi': '--source', 'ma_phien': 'p1'}, THAM_SO + '--source'),
    ('tham_so', {'don_vi': 'Thôn A ', 'ma_phien': 'p1'}, DUONG + 'Thôn A '),
    ('tham_so', {'don_vi': 'Thôn A', 'ma_phien': 'p1', 'ocr_lai': 'AB 1'}, THAM_SO + 'ocr_lai'),
    ('tham_so', ['don_vi'], THAM_SO + 'tham_so'),
]
# tên hợp lệ thật không được từ chối nhầm: dấu tiếng Việt, dấu cách / dấu chấm / ngoặc ở giữa, tên bắt đầu bằng chữ của tên thiết bị,
# tên kết thúc bằng dấu chấm hay bắt đầu bằng dấu cách (thư mục hồ sơ quét từ máy Mac / ZIP)
TEN_LANH = ['data/Bá Nin/xã A (1)/Rà soát Thôn A.xlsx', 'data/t/x/dau_vao/ban_do/bo_a/DC81.dgn',
            'data/t/x/quet/Thôn Đông/AB 123456/AB 123456 - GCN.pdf', 'data/t/x/quet/HS ông A./ a.pdf',
            'data/console/COM10/LPT/Con dấu.pdf', 'data/v1.2/a..b/x.tar.gz']


class MayChuGia:
    """Thứ `tho.lam_mot_viec` gọi ở máy chủ: gói vùng tạm chỉ có _tho.json; ghi lại mọi lời gọi."""

    def __init__(self, goi, muc_zip=()):
        self.goi_, self.muc_zip, self.vet = goi, muc_zip, []

    def download(self, duong, dich):
        self.vet.append(('tai_ve', duong))
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            z.writestr('_tho.json', json.dumps(self.goi_, ensure_ascii=False))
            for ten in self.muc_zip:
                z.writestr(ten, 'x')
        with open(dich, 'wb') as f:
            f.write(b.getvalue() if '/goi' in duong else b'x')

    def extend_lease(self, *a, **kw):
        return {}

    log = extend_lease
    done = extend_lease

    def report_error(self, v, cau, result=None, retry=False):
        self.vet.append(('loi', cau, result, retry))

    def call(self, method, duong, **kw):
        self.vet.append((method, duong))
        return {}

    def send(self, method, duong, **kw):
        self.vet.append((method, duong))
        return {'thieu': []}


def _lam(tmp_path, loai, goi, muc_zip=()):
    """Làm việc `loai` với gói `goi` → (kết quả, lời gọi máy chủ, số lần script được chạy, file dưới tmp_path sau khi làm)."""
    mc, da_chay = MayChuGia(goi, muc_zip), []

    def chay(*a):
        da_chay.append(a)
        return 0, 'xong'
    tam = tmp_path / 'tam'
    tam.mkdir()
    lam = tho.run_ocr if loai == 'ocr' else tho.run_step
    kq = tho.run_one_job(mc, {**VIEC, 'loai': loai}, tho.CountStore(tmp_path / 'dem'), folder_temp=tam,
                          work=lambda *a, **kw: lam(*a, **kw, run=chay), pause_extend_lease=3600)
    return kq, mc.vet, len(da_chay), sorted(p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob('*'))


def _tu_choi(vet, ly_do):
    assert [x[0] for x in vet] == ['tai_ve', 'loi'] and '/goi' in vet[0][1], vet      # chỉ tải gói rồi báo lỗi: không kéo tệp nào
    assert vet[1][1:] == (f'Máy thợ từ chối việc này ({ly_do}) — cập nhật máy thợ cho khớp máy chủ; vẫn lỗi thì báo quản trị viên.',
                          None, False)


@pytest.mark.parametrize('khoa,gia_tri,ly_do', CA_BUOC)
def test_goi_doc_cua_viec_chay_script_bi_tu_choi(khoa, gia_tri, ly_do, tmp_path):
    kq, vet, so_lan_chay, con_lai = _lam(tmp_path, 'doc_ban_do', {**GOI_BUOC, khoa: gia_tri})
    assert (kq, so_lan_chay) == ('loi', 0)
    _tu_choi(vet, ly_do)
    assert con_lai == ['dem', 'tam']                    # vùng tạm đã dọn, không gì nằm ngoài nó


@pytest.mark.parametrize('khoa,gia_tri,ly_do', CA_OCR)
def test_goi_doc_cua_viec_ocr_bi_tu_choi(khoa, gia_tri, ly_do, tmp_path):
    kq, vet, so_lan_chay, con_lai = _lam(tmp_path, 'ocr', {**GOI_OCR, khoa: gia_tri})
    assert (kq, so_lan_chay) == ('loi', 0)
    _tu_choi(vet, ly_do)
    assert con_lai == ['dem', 'tam']


@pytest.mark.parametrize('ten', ['../../ngoai.txt', 'data/NUL', '.. /x.txt', 'data/a /b.txt'])
def test_goi_zip_co_ten_ra_ngoai_bi_tu_choi(ten, tmp_path):
    kq, vet, so_lan_chay, con_lai = _lam(tmp_path, 'doc_ban_do', GOI_BUOC, muc_zip=[ten])
    assert (kq, so_lan_chay, con_lai) == ('loi', 0, ['dem', 'tam'])
    _tu_choi(vet, DUONG + ten)


@pytest.mark.parametrize('duong', TEN_LANH)
def test_ten_hop_le_khong_bi_tu_choi_nham(duong, tmp_path):
    assert tho.in_area(tmp_path, duong) == tmp_path / duong
    tho.check_package(tmp_path, {**GOI_BUOC, 'thu_muc_dia_ban': duong, 'day': [duong], 'tep': [{'duong': duong, 'sha256': SHA, 'co': 1}]})


def test_goi_lanh_cua_ke_hoach_ban_do_van_chay(tmp_path):
    """Đúng thứ may_tho.ke_hoach gửi cho việc đọc bản đồ (mọi cờ của kế hoạch) → kéo tệp, chạy script, báo xong."""
    kq, vet, so_lan_chay, _ = _lam(tmp_path, 'doc_ban_do', GOI_BUOC)
    assert (kq, so_lan_chay) == ('xong', 1)
    assert [x[:2] for x in vet] == [('tai_ve', '/api/v1/tho/viec/41/goi?lan_nhan=1'), ('tai_ve', f'/api/v1/tho/tep/{SHA}'),
                                    ('POST', '/api/v1/tho/viec/41/tep-xong')]
    from trung_tam import may_tho as MT
    assert MT.LOCALITY_PLACEHOLDER == '{dia_ban}' and set(tho.SCRIPT_ALLOW) == {'xuat_ban_do.py'}


def test_kiem_goi_ocr_nhan_goi_lanh(tmp_path):
    tho.check_package(tmp_path, GOI_OCR, TS_OCR)
    tho.check_package(tmp_path, GOI_OCR, {'chi_tao_ra_soat': True, 'ma_phien': 'p1'})


def test_kho_dem_khong_nhan_sha256_la_duong_dan(tmp_path):
    """sha256 máy chủ gửi thành tên tệp trong bộ đệm: dạng khác 64 chữ số hex → không tải, không đụng tệp nào ngoài bộ đệm."""
    (tmp_path / 'bi_mat.txt').write_text('x', encoding='utf-8')
    mc = MayChuGia({})
    for sha in (str(tmp_path / 'bi_mat.txt'), '../bi_mat.txt', 'AB' * 32, SHA + '0'):
        with pytest.raises(tho.StrangePackage):
            tho.CountStore(tmp_path / 'dem').get(mc, sha, 1)
    assert mc.vet == []


@pytest.fixture
def dang_ky(monkeypatch, capsys):
    """Chạy `dang-ky` với máy chủ giả → (câu SystemExit hay None, chữ in ra, số lần xin máy chủ cấp khóa, mục Credential Manager đã ghi)."""
    da_cap, da_ghi = [], []

    class Mc:
        def call(self, *a, **kw):
            da_cap.append(a)
            return {'khoa': 'KHOA-BI-MAT-123', 'thiet_bi': {'id': 9}}

    def chay(*them, thu_ghi=True, ghi=True):
        monkeypatch.setenv(day_len.SESSION_BOUNDARY, 'phien-quan-tri')
        monkeypatch.setattr(tho, 'create_server', lambda *a: Mc())
        monkeypatch.setattr(tho, 'try_write_cred', lambda may_chu: thu_ghi)
        monkeypatch.setattr(day_len, 'write_cred', lambda dich, *a, **kw: da_ghi.append(dich) or ghi)
        loi = None
        try:
            assert tho.main(['dang-ky', '--may-chu', 'http://may-chu.thu', '--ten', 'Máy thợ thử', *them]) == 0
        except SystemExit as e:
            loi = str(e)
        ra = capsys.readouterr()
        return loi, ra.out + ra.err, len(da_cap), da_ghi
    return chay


def test_dang_ky_khong_ghi_duoc_credential_manager_thi_khong_xin_cap_khoa(dang_ky):
    """Thử ghi Credential Manager TRƯỚC khi gọi máy chủ: không ghi được thì dừng — không tạo thiết bị, câu lỗi nhắc --in-khoa."""
    loi, ra, so_lan_cap, da_ghi = dang_ky(thu_ghi=False)
    assert loi.startswith('✗ Tài khoản Windows này không ghi được Windows Credential Manager — chưa cấp khóa nào.')
    assert '--in-khoa' in loi and tho.BOUNDARY_KEY in loi and (so_lan_cap, da_ghi, ra) == (0, [], '')


def test_dang_ky_in_khoa_chi_khi_them_co(dang_ky):
    """--in-khoa: không đụng Credential Manager, khóa hiện đúng một lần kèm câu dặn; mặc định khóa không bao giờ ra màn hình."""
    loi, ra, so_lan_cap, da_ghi = dang_ky('--in-khoa', thu_ghi=False)
    assert (loi, so_lan_cap, da_ghi) == (None, 1, []) and ra.count('KHOA-BI-MAT-123') == 1
    assert tho.BOUNDARY_KEY in ra and 'xóa lịch sử màn hình' in ra
    loi, ra, so_lan_cap, da_ghi = dang_ky()
    assert (loi, so_lan_cap, da_ghi) == (None, 2, ['khoa tho http://may-chu.thu.BaNin']) and 'KHOA-BI-MAT' not in ra


def test_dang_ky_khong_in_khoa_khi_luu_hong_sau_khi_thu_duoc(dang_ky):
    """Thử ghi được mà lúc lưu khóa lại hỏng (hiếm): báo lỗi, chuỗi khóa vừa cấp không ra màn hình."""
    loi, ra, so_lan_cap, _ = dang_ky(ghi=False)
    assert 'Không lưu được khóa' in loi and 'Máy thợ thử' in loi and '--in-khoa' in loi and so_lan_cap == 1
    assert 'KHOA-BI-MAT' not in loi + ra


@pytest.mark.skipif(sys.platform != 'win32', reason='Windows Credential Manager')
def test_thu_ghi_cred_ghi_roi_xoa_muc_thu():
    assert tho.try_write_cred('http://may-chu.thu') is True
    assert day_len.read_cred('thu ghi http://may-chu.thu.BaNin') is None
