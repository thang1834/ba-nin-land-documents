"""
Kế hoạch của từng bước khi chạy trên kho Drive (bộ chạy scripts/chay_tren_kho.py): giữ khóa nào, kéo gì về vùng tạm, đẩy phạm vi
nào lên. Đường dẫn logic tính từ gốc kho (như dưới data/). File đầu vào người dùng chọn đi qua đối số dạng kho:<đường dẫn trong
địa bàn> nên không nằm ở đây.

  khoa        tên khóa thuê (kho/khoa.py) — cùng phiên Bước 1/3 độc quyền; sổ theo dõi Bước 2 độc quyền theo địa bàn
              (người sửa cột vàng trên trình duyệt / trang Sổ theo dõi không cần khóa: Bước 2 chỉ thêm dòng và ghi cột của máy)
  keo         bắt buộc có trên kho              keo_neu_co  có thì kéo (đầu ra cũ, sổ theo dõi lần đầu chưa có)
  goc_day     chỉ ghi bản gốc (ID, phiên bản), không tải — chạy lại thì ghi đè đúng file cũ thay vì tạo bản xung đột
  day         phạm vi đẩy lên sau khi chạy

Sổ theo dõi là Google Sheet: Bước 2 ghi và Bước 3 đọc thẳng trên kho qua lớp bảng (kho/bang.py) — không kéo, không đẩy sổ.

Bước 4–5 (OCR, báo cáo) chia hồ sơ cho nhiều máy cùng phiên — giai đoạn 4, chưa có ở đây.
"""

from dataclasses import dataclass, field

from kho.loi import KhoLoi

HO_TRO = (0, 1, 2, 3)


@dataclass(frozen=True)
class KeHoach:
    buoc: int
    khoa: tuple = ()
    keo: tuple = ()
    keo_neu_co: tuple = ()
    goc_day: tuple = ()
    day: tuple = field(default=())


def lap(buoc, dia_ban, ma_phien=None):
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
        return KeHoach(1, khoa=(f'{db}:phien_{ma_phien}_excel',), goc_day=(d,), day=(d,))
    if buoc == 2:
        return KeHoach(2, khoa=(f'{db}:theo_doi',))
    if buoc == 3:
        d = f'{can_phien()}/bieu_mau'
        return KeHoach(3, khoa=(f'{db}:phien_{ma_phien}_excel',), goc_day=(d,), day=(d,))
    raise KhoLoi(f'Bước {buoc} chưa chạy được trên kho Drive — Bước 4–5 chia hồ sơ cho nhiều máy cùng phiên (giai đoạn 4)')
