"""`banin doi-ten-gcn doc|doi` (Đổi tên theo mã GCN ở máy thợ bằng Rust, chỉ Windows) so với `python -m trung_tam.tho_doi_ten` trên
thư mục PDF giả: trang vẽ chữ to bằng Pillow (bìa "GIẤY CHỨNG NHẬN" + số phát hành, trang mặt trong có các mục II / III, giấy tờ khác)
nên RapidOCR thật của cả hai bản đọc ra mã. Hai bản chạy lần lượt ở CÙNG đường dẫn (khóa bộ nhớ đọc mã theo đường dẫn) với
GTDD_DATA_ROOT riêng, rồi so mã thoát, chữ in, file JSON kết quả, bộ nhớ đọc mã, file nhật ký đọc mã Excel. Bỏ so: thời gian đo
('giay', 'giay_thuc', 'luc', 'Giây', 'Đọc lúc', tổng / trung bình trong tóm tắt), RAM đang trống và số luồng gợi ý (đổi theo máy lúc
chạy), giờ trong tên file nhật ký; ảnh JPEG cắt dòng mã chỉ so cỡ (bản Rust mã hóa bằng crate `image`, byte khác Pillow). Ca: lượt
đầu đọc lần lượt (file một GCN, file gộp nhiều GCN, file dài chia đoạn, trùng mã → _trung, đã đúng tên, PDF hỏng, không thấy bìa,
nhật ký đổi tên cũ trong thư mục), lượt hai không phải đọc gì, lượt ba --doc-lai --song-song 2 --gcn (thứ tự file xong tùy luồng),
rồi Đổi tên (sửa tay, bỏ tick, tách GCN của file gộp, file gộp tách đủ → _goc, trùng mã → _trung) và Đổi tên lần nữa khi không còn gì để
đổi (mã 2); so thêm cây thư mục, PDF tách ra (số trang, ảnh trang), file nhật ký đổi tên. Nhường bản Python trước khi ghi gì (--llm, thư
mục chưa resolve(), tham số lạ, file sửa hỏng).

Cần nhị phân banin (cargo build --release -p banin trong rust/, hay BANIN_LENH_RUST_TEP), pypdfium2, rapidocr + onnxruntime."""

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import openpyxl
import pytest
from PIL import Image, ImageDraw, ImageFont

from test_banin_lenh import nhi_phan

GOC = Path(__file__).resolve().parents[1]
def _phong():
    win = Path(os.environ.get('WINDIR', r'C:\Windows')) / 'Fonts' / 'arial.ttf'
    if win.exists():
        return win
    for du_phong in (Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
                     Path('/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf')):
        if du_phong.exists():
            return du_phong
    return win


PHONG = _phong()

try:
    import onnxruntime  # noqa: F401
    import pypdfium2_raw  # noqa: F401
    import rapidocr  # noqa: F401
    CO_OCR = True
except ImportError:
    CO_OCR = False

pytestmark = [
    pytest.mark.skipif(os.name != 'nt', reason='Đổi tên bản Rust chỉ có trên Windows (máy thợ)'),
    pytest.mark.skipif(nhi_phan() is None, reason='chưa dựng nhị phân banin (cargo build --release -p banin trong rust/)'),
    pytest.mark.skipif(not CO_OCR, reason='thiếu pypdfium2 / rapidocr / onnxruntime'),
    pytest.mark.skipif(not PHONG.is_file(), reason='thiếu phông Arial để vẽ trang giả'),
]


def trang(*dong, ma=None):
    """Trang A4 150 dpi: các dòng (chữ, cỡ) từ trên xuống; ma: số phát hành ở góc dưới phải (như bìa GCN mẫu 2009)."""
    im = Image.new('RGB', (1240, 1754), 'white')
    v = ImageDraw.Draw(im)
    y = 160
    for chu, co in dong:
        v.text((110, y), chu, fill='black', font=ImageFont.truetype(str(PHONG), co))
        y += co * 2
    if ma:
        v.text((640, 1400), ma, fill='black', font=ImageFont.truetype(str(PHONG), 66))
    return im


def bia(ma):
    return trang(('GIẤY CHỨNG NHẬN', 80), ('QUYỀN SỬ DỤNG ĐẤT', 52), ma=ma)


TRONG = trang(('II. Thửa đất', 46), ('a) Thửa đất số: 12', 46), ('i) Nguồn gốc sử dụng: Công nhận', 46), ('Ghi chú: không', 46))
KHAC = trang(('ĐƠN ĐĂNG KÝ ĐẤT ĐAI', 64), ('Kính gửi: Ủy ban nhân dân xã', 44))


def pdf(f, *cac):
    cac[0].save(f, save_all=True, append_images=list(cac[1:]), resolution=150)


def dung_mau(goc):
    """Cây mẫu: <goc>/du_lieu (GTDD_DATA_ROOT, chưa có bộ nhớ) + <goc>/quet (thư mục đổi tên)."""
    (goc / 'du_lieu' / 'data').mkdir(parents=True)
    q = goc / 'quet'
    (q / '_trung').mkdir(parents=True)
    pdf(q / '1.pdf', bia('CI 540241'), TRONG)
    pdf(q / '2.pdf', KHAC)
    pdf(q / '3.pdf', bia('CI 540242'), TRONG, KHAC, bia('CI 540243'), TRONG)
    pdf(q / '10.pdf', bia('CI 540241'), TRONG)
    pdf(q / 'CI540244.pdf', bia('CI 540244'), TRONG)
    trang_gop = []
    for i in range(7):                                      # 14 trang > PAGES_PER_SEGMENT: đọc song song thì chia đoạn
        trang_gop += [bia(f'CI 54025{i}'), TRONG]
    pdf(q / 'gop.pdf', *trang_gop)
    (q / 'hong.pdf').write_bytes(b'khong phai pdf')
    (q / 'ghi chu.txt').write_text('x', encoding='utf-8')
    (q / '_trung' / 'CI540241 (2).pdf').write_bytes(b'x')
    wb = openpyxl.Workbook()                                # nhật ký đổi tên của một lần trước (read_journal)
    ws = wb.active
    ws.title = 'NHAT KY'
    ws.append(['Thời điểm', 'Máy', 'Tên cũ', 'Trang', 'Tên mới', 'Mã GCN', 'Nguồn mã', 'Máy đọc', 'Kết quả'])
    ws.append(['2026-11-01 10:00:00', 'MAY', '7.pdf', None, 'CI540200.pdf', 'CI 540200', 'Máy đọc', 'RapidOCR', 'Đã đổi'])
    ws.append([None, None, None, None, None, None, None, None, None])
    ws.append(['2026-11-01 10:00:01', 'MAY', '8.pdf', '', 'CI540201.pdf', 'CI 540201', 'Sửa tay', 12, 'Đã đổi'])
    wb.save(q / 'nhat_ky_doi_ten_20261101_100000.xlsx')


def moi_truong(du_lieu, **them):
    bo = ('GTDD_', 'BANIN_LENH', 'BANIN_MA_RUST', 'BANIN_OCR_RUST', 'BANIN_LOI_RUST', 'PYTHON')
    env = {k: v for k, v in os.environ.items() if not k.startswith(bo)}
    env.update({'GTDD_DATA_ROOT': str(du_lieu), 'PYTHONIOENCODING': 'utf-8', 'GTDD_MAY': 'MAY-THU', 'OMP_NUM_THREADS': '2', **them})
    return env


def chay(lam, ben, argv, nhuong_f, sua=None):
    """`python -m trung_tam.tho_doi_ten <argv>` ở bản Python hay qua lệnh Rust (BANIN_LENH_RUST) → (mã, dòng in, kết quả JSON)."""
    ra = lam / 'ra.json'
    them = {'BANIN_LENH_RUST': 'doi-ten-gcn', 'BANIN_LENH_RUST_TEP': nhi_phan(), 'BANIN_LENH_NHUONG': str(nhuong_f)} if ben == 'rs' else {}
    thu_muc = str((lam / 'quet').resolve())
    if sua is not None:
        f = lam.parent / 'sua.json'
        f.write_text(json.dumps(sua, ensure_ascii=False), encoding='utf-8')
        argv = [*argv, '--sua', str(f)]
    r = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'trung_tam.tho_doi_ten', argv[0], '--thu-muc', thu_muc, '--ra', str(ra), *argv[1:]],
                       env=moi_truong(lam / 'du_lieu', **them), cwd=GOC, capture_output=True, timeout=900)
    dong = r.stdout.decode('utf-8', 'replace').replace('\r\n', '\n').splitlines()
    kq = json.loads(ra.read_text(encoding='utf-8')) if ra.is_file() else None
    if ra.is_file():
        ra.unlink()
    return r.returncode, dong, kq, r.stderr.decode('utf-8', 'replace')


def co_anh(b64):
    """Ảnh JPEG base64 → cỡ (bản Rust mã hóa khác byte Pillow)."""
    return Image.open(io.BytesIO(base64.b64decode(b64))).size if b64 else ''


def bo_gio(j):
    if isinstance(j, dict):
        return {k: '<giờ>' if k in ('giay', 'giay_thuc', 'luc', 'Giây', 'Đọc lúc', 'Thời điểm', 'dau') else co_anh(v) if k == 'anh'
                else GIO_TEN.sub('<giờ>', v) if k == 'File nhật ký' else bo_gio(v) for k, v in j.items()}
    return [bo_gio(x) for x in j] if isinstance(j, list) else j


GIO_TEN = re.compile(r'\d{8}_\d{6}')
SO_GIO = re.compile(r'tổng \*\*[^*]+\*\*, trung bình [\d,.]+ giây/(?:trang|file)(?: \([\d.]+ trang\))?')


def gon_ket_qua(kq):
    kq = bo_gio(kq)
    if 'cau_may' in kq:
        kq['cau_may'] = re.sub(r'đang trống [\d,]+ GB|\*\*\d+\*\*', '<số>', kq['cau_may'])
        kq['so_luong'] = '<số>'
    for k in ('nhat_ky', 'thanh_cong'):
        if kq.get(k):
            kq[k] = GIO_TEN.sub('<giờ>', kq[k])
    if 'tom_tat_doc' in kq:
        kq['tom_tat_doc'] = SO_GIO.sub('<giờ>', kq['tom_tat_doc'])
    return kq


def bo_nho(lam):
    f = list((lam / 'du_lieu' / 'data' / '_he_thong' / 'doi_ten').glob('*.json'))
    return {x.name: bo_gio(json.loads(x.read_text(encoding='utf-8'))) for x in f if not x.name.startswith('toc_do')}


def cay(lam):
    """Cây thư mục quét: tên → PDF: (số trang, ảnh trang 1 thu nhỏ); file khác: byte (file nhật ký xlsx so riêng)."""
    import pypdfium2 as pdfium
    ra = {}
    for f in sorted((lam / 'quet').rglob('*')):
        if not f.is_file() or f.suffix == '.xlsx':
            continue
        b = f.read_bytes()
        if b.startswith(b'%PDF'):
            doc = pdfium.PdfDocument(b)
            ra[f.relative_to(lam / 'quet').as_posix()] = (len(doc), doc[0].render(scale=0.1).to_pil().tobytes())
            doc.close()
        else:
            ra[f.relative_to(lam / 'quet').as_posix()] = b
    return ra


def nhat_ky_doi(lam):
    """File nhat_ky_doi_ten_*.xlsx đã ghi (trừ file cũ của mẫu), tên bỏ giờ → dòng (bỏ Thời điểm)."""
    ra = {}
    for f in sorted((lam / 'quet').glob('nhat_ky_doi_ten_*.xlsx')):
        if f.name != 'nhat_ky_doi_ten_20261101_100000.xlsx':
            ws = openpyxl.load_workbook(f)['NHAT KY']
            ra[GIO_TEN.sub('<giờ>', f.name)] = [[None, *r[1:]] for r in ws.iter_rows(values_only=True)]
    return ra


def nhat_ky_doc(lam):
    """File nhat_ky_doc_ma_*.xlsx trong thư mục (tên bỏ giờ) → dòng (bỏ Thời điểm, Giây); xóa sau khi đọc để lượt sau đếm riêng."""
    ra = {}
    for f in sorted((lam / 'quet').glob('nhat_ky_doc_ma_*.xlsx')):
        ws = openpyxl.load_workbook(f)['NHAT KY']
        hang = [list(r) for r in ws.iter_rows(values_only=True)]
        ra[re.sub(r'\d{8}_\d{6}', '<giờ>', f.name)] = [hang[0]] + sorted(([None, *r[1:9], None] for r in hang[1:]), key=str)
        assert ws.freeze_panes == 'A2' and ws['A1'].font.b
        f.unlink()
    return ra


def test_doc_ma_trung_ban_python(tmp_path):
    mau, lam = tmp_path / 'mau', tmp_path / 'lam'
    dung_mau(mau)
    # Đổi tên: 2.pdf (không thấy bìa) gõ tay, file gộp 3.pdf bỏ tick GCN thứ hai, gop.pdf tick mọi GCN, khóa của file không có bị bỏ
    sua = {'2.pdf': {'ma': 'ci 540299'}, '3.pdf|1': {'doi': False}, 'khong_co.pdf': {'ma': 'CI 540000'},
           **{f'gop.pdf|{k}': {'doi': True} for k in range(7)}}             # GCN của file gộp (Chắc / Cần kiểm) tick hết → tách đủ → _goc
    luot = [(['doc', '--song-song', '1'], None, 0), (['doc'], None, 0), (['doc', '--doc-lai', '--song-song', '2', '--gcn'], None, 0),
            (['doi', '--gcn'], sua, 0), (['doi', '--gcn'], {'3.pdf|1': {'doi': False}}, 2)]
    kq = {}
    for ben in ('py', 'rs'):
        shutil.copytree(mau, lam)
        nhuong_f = tmp_path / f'nhuong_{ben}.txt'
        kq[ben] = []
        for argv, s, ma_cho in luot:
            ma, dong, ra, loi = chay(lam, ben, argv, nhuong_f, s)
            assert ma == ma_cho, loi
            kq[ben].append((dong, ra, bo_nho(lam), nhat_ky_doc(lam), cay(lam), nhat_ky_doi(lam)))
        assert not nhuong_f.exists(), nhuong_f.read_text(encoding='utf-8')         # bản Rust làm mọi lượt, không nhường
        lam.rename(tmp_path / ben)
    for i, ((dp, rp, bp, xp, cp, np_), (dr, rr, br, xr, cr, nr)) in enumerate(zip(kq['py'], kq['rs'])):
        if i == 2:                                           # hai luồng đọc: file xong theo thứ tự tùy lượt
            dp, dr = sorted(re.sub(r'\[\d+/', '[', x) for x in dp), sorted(re.sub(r'\[\d+/', '[', x) for x in dr)
        assert dr == dp, f'lượt {i}: chữ in'
        assert (rr is None) == (rp is None), f'lượt {i}: file kết quả'
        if rp is not None:
            assert gon_ket_qua(rr) == gon_ket_qua(rp), f'lượt {i}: kết quả JSON'
            if i != 2:
                assert list(gon_ket_qua(rr)) == list(gon_ket_qua(rp))
        assert br == bp, f'lượt {i}: bộ nhớ đọc mã'
        assert xr == xp, f'lượt {i}: nhật ký đọc mã'
        assert cr == cp, f'lượt {i}: cây thư mục / PDF'
        assert nr == np_, f'lượt {i}: nhật ký đổi tên'
    # lượt đầu ra đủ các nhánh
    tinh_trang = {d['khoa']: d['tinh_trang'] for d in kq['rs'][0][1]['ke_hoach']}
    assert tinh_trang['CI540244.pdf'] == 'da_dung' and tinh_trang['hong.pdf'] == 'khong_ma' and tinh_trang['2.pdf'] == 'khong_ma'
    assert tinh_trang['10.pdf'] == 'trung_chuyen' and tinh_trang['3.pdf|1'] in ('chac', 'can_kiem')
    assert sum(k.startswith('gop.pdf|') for k in tinh_trang) == 7
    assert kq['rs'][0][1]['nhat_ky_doi_ten']['so_dong'] == 2 and kq['rs'][1][3] == {}       # lượt hai không đọc gì: không nhật ký đọc mã
    doi = kq['rs'][3]
    assert {'CI540241-GCN.pdf', '_trung/CI540241-GCN (2).pdf', 'CI540299-GCN.pdf', '_goc/gop.pdf', 'CI540242-GCN.pdf'} <= set(doi[4]), doi[4].keys()
    assert '3.pdf' in doi[4] and 'CI540243-GCN.pdf' not in doi[4] and doi[4]['CI540242-GCN.pdf'][0] == 2
    assert doi[1]['loi'] == [] and 'tách' in doi[1]['thanh_cong'] and doi[1]['nhat_ky_doi_ten']['so_lan'] == 2


def test_nhuong_truoc_khi_ghi(tmp_path):
    """--llm, thư mục chưa resolve(), tham số lạ, file sửa hỏng: mã 75, không ghi bộ nhớ / nhật ký / kết quả."""
    dung_mau(tmp_path)
    q = tmp_path / 'quet'
    truoc = sorted(p.name for p in q.rglob('*'))
    nk = tmp_path / 'nhuong.txt'
    env = moi_truong(tmp_path / 'du_lieu', BANIN_GOC=str(GOC), BANIN_LENH_NHUONG=str(nk), BANIN_PYTHON=sys.executable)
    ra = tmp_path / 'ra.json'
    (tmp_path / 'hong.json').write_text('{', encoding='utf-8')
    for argv in (['doi', '--thu-muc', str(q.resolve()), '--ra', str(ra), '--sua', str(tmp_path / 'hong.json')], ['doc', '--llm', '--thu-muc', str(q.resolve()), '--ra', str(ra)],
                 ['doc', '--thu-muc', str(q.resolve()) + '\\', '--ra', str(ra)], ['doc', '--thu-muc', str(q.resolve())],
                 ['xoa', '--thu-muc', str(q.resolve()), '--ra', str(ra)]):
        r = subprocess.run([nhi_phan(), 'doi-ten-gcn', *argv], env=env, cwd=GOC, capture_output=True, timeout=120)
        assert r.returncode == 75 and not r.stdout, (argv, r.stdout, r.stderr)
    assert not ra.exists() and sorted(p.name for p in q.rglob('*')) == truoc
    assert not (tmp_path / 'du_lieu' / 'data' / '_he_thong').exists()
    assert [x.split('\t')[0] for x in nk.read_text(encoding='utf-8').splitlines()] == ['doi-ten-gcn'] * 5
