"""
Kế hoạch của từng bước khi chạy trên kho Drive (bộ chạy scripts/chay_tren_kho.py): giữ khóa nào, kéo gì về vùng tạm, đẩy phạm vi
nào lên. Đường dẫn logic tính từ gốc kho (như dưới data/). File đầu vào người dùng chọn đi qua đối số dạng kho:<đường dẫn trong
địa bàn> nên không nằm ở đây.

  khoa        tên khóa thuê (kho/khoa.py) — cùng phiên Bước 1/3 độc quyền; sổ theo dõi Bước 2 độc quyền theo địa bàn
              (người sửa cột vàng trên trình duyệt / trang Sổ theo dõi không cần khóa: Bước 2 chỉ thêm dòng và ghi cột của máy);
              phần OCR của phiên (Bước 4, 5) độc quyền theo phiên
  keo         bắt buộc có trên kho              keo_neu_co  có thì kéo (đầu ra cũ, sổ theo dõi lần đầu chưa có)
  keo_mau     (thư mục, mẫu tên) — chỉ kéo file khớp mẫu trong thư mục (JSON hồ sơ, không kéo PDF / ảnh trang hàng GB)
  goc_day     chỉ ghi bản gốc (ID, phiên bản), không tải — chạy lại thì ghi đè đúng file cũ thay vì tạo bản xung đột
  day         phạm vi đẩy lên sau khi chạy
  day_sheet   mẫu đường dẫn (fnmatch) của bảng loại B máy sinh: đẩy thành Google Sheet rồi chuẩn hóa (kho/chuyen_doi) — PHAN_LOAI_DAT,
              LY_DO_CHUA_TAO_<phiên>
  day_xem     mẫu của bảng loại C (báo cáo nộp): giữ file xlsx (công thức mẫu, đã kiểm tính lại) và thêm bản Google Sheet <tên>_xem để xem

Sổ theo dõi và bảng rà soát là Google Sheet: script ghi / đọc thẳng trên kho qua lớp bảng (kho/bang.py) — không kéo, không đẩy.

Bước 4–5 ở đây chạy trên MỘT máy cho một phiên (giữ khóa phiên OCR); chia hồ sơ cho nhiều máy cùng phiên là giai đoạn 4. Bước 4
--ghi-de (dời kết quả cũ vào _cu_<giờ>/ trên Drive) cũng để giai đoạn 4.
"""

from dataclasses import dataclass, field

from kho.loi import KhoLoi

HO_TRO = (0, 1, 2, 3, 4, 5)


@dataclass(frozen=True)
class KeHoach:
    buoc: int
    khoa: tuple = ()
    keo: tuple = ()
    keo_neu_co: tuple = ()
    keo_mau: tuple = ()
    goc_day: tuple = ()
    day: tuple = field(default=())
    day_sheet: tuple = ()
    day_xem: tuple = ()


def lap(buoc, dia_ban, ma_phien=None, tham_so=()):
    """tham_so: đối số của script bước (Bước 4 chọn kế hoạch theo chế độ: OCR mới / --phan-tich-lai / --chi-tao-ra-soat)."""
    buoc = int(buoc)
    db = dia_ban

    def can_phien():
        if not ma_phien:
            raise KhoLoi(f'Bước {buoc} trên kho cần mã phiên (--dot)')
        return f'{db}/dot/{ma_phien}'

    if buoc == 0:
        return KeHoach(0)                                     # chỉ đọc: đầu vào đi qua đối số kho:
    if buoc == 1:
        d = f'{can_phien()}/phan_loai'
        return KeHoach(1, khoa=(f'{db}:phien_{ma_phien}_excel',), goc_day=(d,), day=(d,), day_sheet=('*/phan_loai/PHAN_LOAI_DAT.xlsx',))
    if buoc == 2:
        return KeHoach(2, khoa=(f'{db}:theo_doi',))
    if buoc == 3:
        d = f'{can_phien()}/bieu_mau'
        return KeHoach(3, khoa=(f'{db}:phien_{ma_phien}_excel',), goc_day=(d,), day=(d,), day_sheet=('*/bieu_mau/LY_DO_CHUA_TAO_*.xlsx',))
    if buoc == 4:
        d, khoa = can_phien(), (f'{db}:phien_{ma_phien}_ocr',)
        if '--ghi-de' in tham_so:
            raise KhoLoi('Bước 4 --ghi-de trên kho chưa có (dời kết quả cũ trên Drive — giai đoạn 4): dùng mã phiên mới')
        if '--phan-tich-lai' in tham_so or '--chi-tao-ra-soat' in tham_so:   # từ JSON đã có: ghi lại JSON, tong_ket, bảng mới
            return KeHoach(4, khoa=khoa, keo=(f'{d}/manifest.json',), keo_neu_co=(f'{d}/tong_ket.json',),
                           keo_mau=((f'{d}/ho_so', '*.json'),), day=(f'{d}/ho_so', f'{d}/tong_ket.json', f'{d}/log'))
        # OCR mới: manifest đã có trên kho thì kéo về để script tự từ chối ("Đã có kết quả OCR cho phiên…")
        return KeHoach(4, khoa=khoa, keo_neu_co=(f'{d}/manifest.json',), day=(d,))
    if buoc == 5:
        d = can_phien()
        return KeHoach(5, khoa=(f'{db}:phien_{ma_phien}_ocr',), keo=(f'{d}/manifest.json', f'{d}/tong_ket.json'),
                       keo_mau=((f'{d}/ho_so', '*.json'),), day=(f'{d}/bao_cao', f'{d}/log'),
                       day_xem=('*/bao_cao/BaoCao_ThuThap_OCR_*.xlsx',))
    raise KhoLoi(f'Bước {buoc} không chạy được trên kho Drive')
