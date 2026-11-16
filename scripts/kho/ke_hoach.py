"""
Kế hoạch của từng bước khi chạy trên kho Drive (bộ chạy scripts/chay_tren_kho.py): giữ khóa nào, kéo gì về vùng tạm, đẩy phạm vi
nào lên. Đường dẫn logic tính từ gốc kho (như dưới data/). File đầu vào người dùng chọn đi qua đối số dạng kho:<đường dẫn trong
địa bàn> nên không nằm ở đây.

  khoa        tên khóa thuê (kho/khoa.py) — cùng phiên Bước 1/3 độc quyền; sổ theo dõi Bước 2 độc quyền theo địa bàn
              (người sửa cột vàng trên trình duyệt / trang Sổ theo dõi không cần khóa: Bước 2 chỉ thêm dòng và ghi cột của máy);
              phần OCR của phiên (Bước 4, 5, chấm điểm) độc quyền theo phiên
  keo         bắt buộc có trên kho              keo_neu_co  có thì kéo (đầu ra cũ, sổ theo dõi lần đầu chưa có)
  keo_mau     (thư mục, mẫu tên[, de_quy]) — chỉ kéo file khớp mẫu trong thư mục (JSON hồ sơ, không kéo PDF / ảnh trang hàng GB);
              de_quy=False: không vào thư mục con
  goc_day     chỉ ghi bản gốc (ID, phiên bản), không tải — chạy lại thì ghi đè đúng file cũ thay vì tạo bản xung đột
  day         phạm vi đẩy lên sau khi chạy
  day_sheet   mẫu đường dẫn (fnmatch) của bảng loại B máy sinh: đẩy thành Google Sheet rồi chuẩn hóa (kho/chuyen_doi) — PHAN_LOAI_DAT,
              LY_DO_CHUA_TAO_<phiên>
  day_xem     mẫu của bảng loại C (báo cáo nộp): giữ file xlsx (công thức mẫu, đã kiểm tính lại) và thêm bản Google Sheet <tên>_xem để xem
  day_thuoc_tinh  hàm (đường dẫn logic, file) → thuộc tính thêm khi đẩy file đó, hoặc None (tờ bản đồ: kho/to_ban_do)
  doc_quyen   phạm vi chỉ bước này tạo thư mục, dưới khóa của bước (29/10/2026): khi đẩy, thư mục con của thư mục lượt đẩy vừa tạo
              trong phạm vi được tạo thẳng, không chờ chỉ mục (kho.LuotDo.tao_thang); gốc phạm vi vẫn tạo-đua (bước khác cùng tạo
              dot/<phiên>). Bước 4 không có: máy --tham-gia (chỉ giữ khóa từng hồ sơ) cũng tạo ho_so/<Mã>/, _tam/, _xung_dot/

Sổ theo dõi và bảng rà soát là Google Sheet: script ghi / đọc thẳng trên kho qua lớp bảng (kho/bang.py) — không kéo, không đẩy.

Bước 4 theo đơn vị (--don-vi, 29/10/2026 — giao diện luôn chạy kiểu này): giữ khóa phiên OCR ocr_<đơn vị>, kéo manifest.json +
tong_ket.json nếu có (script gộp rồi bộ chạy ghi đè đúng file cũ; tong_ket 'ho_so_chua_xong' cho script biết hồ sơ nào còn trang lỗi
cần OCR lại mà không kéo JSON), không kéo ho_so/ cũ hay nguồn (script liệt kê và chỉ kéo PDF của hồ sơ chưa OCR / chưa OCR xong, đọc
JSON cũ của hồ sơ OCR lại, nối dòng thẳng vào Google Sheet rà soát), đẩy cả dot/<mã> — file đã có trên kho mà không kéo thì không
đụng; thư mục ho_so/<Mã>/ của hồ sơ sắp OCR lại (lỗi lần trước, hoặc chưa OCR xong — RV-4) thì script dời vào
dot/<mã>/_cu_<giờ>/ho_so/ trước khi OCR (4_ocr_processor.doi_ho_so_do_dang_tren_kho), nếu không bản đẩy lên đụng file cũ cùng tên
thành xung_dot.
Bước 4 theo --che-do của script: tat-ca (một máy một phiên) và tiep-nhan giữ khóa phiên OCR, đẩy cả dot/<mã>; ocr / --tham-gia
(nhiều máy cùng phiên) không khóa, không kéo, không đẩy — script tự giữ khóa từng hồ sơ, kéo PDF và đẩy kết quả của hồ sơ
(kho/dieu_phoi); tong-hop chỉ giữ khóa phiên OCR, đọc / ghi thẳng trên kho. JSON hồ sơ kéo theo mẫu '[!_]*.json': bỏ _xong.json,
_tk.json của phiên nhiều máy. Bước 4 --ghi-de và việc sắp nguồn (Bước 0 --sap-xep, Bước 4) làm ngay trên Drive trong script
(kho/dieu_phoi.chuyen_ket_qua_cu, kho/sap_xep.py) — kế hoạch không khác. Bước 3 cũng vậy: đơn cũ không tạo lại (bieu_mau/ chỉ ghi bản
gốc, không kéo về) được script dời thẳng trên Drive vào bieu_mau/_cu_<giờ>/.

Đọc bản đồ (BAN_DO, xuat_ban_do.py --bo <bộ>) khóa theo bộ; .dgn đi qua --dgn kho:… (không có --dgn: kéo mọi .dgn của bộ); không
--ghi-de thì kéo tờ đã có (chỉ <tờ>.json, không raw/) để file tổng không đè tờ đọc từ file riêng. Không kéo raw/ nên MicroStation
luôn đọc lại. Đẩy cả ban_do/<bộ>/ (tờ + raw), tờ mang thuộc tính nguồn / số thửa / lỗi / lúc đọc (kho/to_ban_do).

Chấm điểm OCR (DANH_GIA, danh_gia_ocr.py --dot) như Bước 5: giữ khóa phiên OCR, kéo JSON hồ sơ (không kéo ảnh trang) và bộ chuẩn
chuan/bo_chuan.json (dùng chung cả kho; config.BO_CHUAN_JSON theo gốc dữ liệu nên script đọc đúng bản kéo về), đẩy dot/<mã>/danh_gia/
(goc_day: chấm lại thì ghi đè đúng file cũ). Có --chuan (bộ chuẩn riêng, ví dụ --chuan kho:dot/<mã>/bo_chuan_thu.json — bộ chạy kéo
theo đối số kho:) thì không kéo bộ chuẩn chung. Tạo bộ chuẩn (--tao-chuan-tu-…) chưa chạy trên kho: chuan/ dùng chung cả kho mà người
làm chỉ có quyền xem (kho/chia_se.GOI_NGUOI_LAM).
"""

from dataclasses import dataclass, field

from kho import to_ban_do
from kho.loi import KhoLoi

BAN_DO = 'ban_do'
DANH_GIA = 'danh_gia'               # chấm điểm OCR theo bộ chuẩn (danh_gia_ocr.py)
HO_TRO = (0, 1, 2, 4, 5, BAN_DO, DANH_GIA)        # Bước 3 (đơn Word hàng loạt) gỡ 16/11/2026
MAU_JSON_HO_SO = '[!_]*.json'       # <Mã>.json, không lấy _xong.json / _tk.json (kho/dieu_phoi)
BO_CHUAN = 'chuan/bo_chuan.json'    # bộ chuẩn chấm OCR, dùng chung cả kho


@dataclass(frozen=True)
class KeHoach:
    buoc: object                    # số bước 0–5, BAN_DO hoặc DANH_GIA
    khoa: tuple = ()
    keo: tuple = ()
    keo_neu_co: tuple = ()
    keo_mau: tuple = ()
    goc_day: tuple = ()
    day: tuple = field(default=())
    day_sheet: tuple = ()
    day_xem: tuple = ()
    day_thuoc_tinh: object = None
    doc_quyen: tuple = ()


def gia_tri(tham_so, ten):
    """Giá trị của tham số ten trong tham_so ('--che-do ocr' hoặc '--che-do=ocr'), không có → None."""
    tham_so = list(tham_so)
    for i, a in enumerate(tham_so):
        if a == ten and i + 1 < len(tham_so):
            return tham_so[i + 1]
        if a.startswith(ten + '='):
            return a.split('=', 1)[1]
    return None


def lap(buoc, dia_ban, ma_phien=None, tham_so=()):
    """tham_so: đối số của script bước (Bước 4 chọn kế hoạch theo chế độ: OCR mới / --phan-tich-lai / --chi-tao-ra-soat / --che-do;
    Đọc bản đồ theo --bo, --dgn, --ghi-de; chấm điểm từ chối --tao-chuan-tu-…)."""
    db = dia_ban
    if buoc == DANH_GIA:
        if any(a.startswith('--tao-chuan-tu-') for a in tham_so):
            raise KhoLoi('Tạo bộ chuẩn (--tao-chuan-tu-…) chưa chạy được trên kho: chuan/ dùng chung cả kho, người làm chỉ có quyền '
                         'xem — trên kho chỉ chấm điểm (--dot <mã phiên>)')
        if not ma_phien:
            raise KhoLoi('Chấm điểm OCR trên kho cần mã phiên (--dot)')
        d = f'{db}/dot/{ma_phien}'
        keo = () if gia_tri(tham_so, '--chuan') else (BO_CHUAN,)      # --chuan kho:… (bộ chuẩn riêng): bộ chạy kéo theo đối số kho:
        return KeHoach(DANH_GIA, khoa=(f'{db}:phien_{ma_phien}_ocr',), keo=keo, keo_mau=((f'{d}/ho_so', MAU_JSON_HO_SO),),
                       goc_day=(f'{d}/danh_gia',), day=(f'{d}/danh_gia',), doc_quyen=(f'{d}/danh_gia',))
    if buoc == BAN_DO:
        bo = gia_tri(tham_so, '--bo')
        if not bo:
            raise KhoLoi('Đọc bản đồ trên kho cần --bo <bộ>')
        d = f'{db}/ban_do/{bo}'
        keo_mau = () if '--dgn' in tham_so else ((f'{db}/dau_vao/ban_do/{bo}', '*.dgn', False),)
        if '--ghi-de' not in tham_so:
            keo_mau += ((d, '*.json', False),)
        return KeHoach(BAN_DO, khoa=(f'{db}:ban_do_{bo}',), keo_mau=keo_mau, goc_day=(d,), day=(d,),
                       day_thuoc_tinh=to_ban_do.thuoc_tinh, doc_quyen=(d,))
    buoc = int(buoc)

    def can_phien():
        if not ma_phien:
            raise KhoLoi(f'Bước {buoc} trên kho cần mã phiên (--dot)')
        return f'{db}/dot/{ma_phien}'

    if buoc == 0:
        return KeHoach(0)                                     # chỉ đọc: đầu vào đi qua đối số kho:
    if buoc == 1:
        d = f'{can_phien()}/phan_loai'
        # khóa sổ theo dõi kèm theo: --roi-buoc-2 (trang luôn bật, 16/11/2026) chạy Bước 2 trong cùng lượt, ghi thẳng sổ Google Sheet
        khoa = (f'{db}:phien_{ma_phien}_excel',) + ((f'{db}:theo_doi',) if '--roi-buoc-2' in tham_so else ())
        return KeHoach(1, khoa=khoa, goc_day=(d,), day=(d,), day_sheet=('*/phan_loai/PHAN_LOAI_DAT.xlsx',), doc_quyen=(d,))
    if buoc == 2:
        return KeHoach(2, khoa=(f'{db}:theo_doi',))
    if buoc == 4:
        d, khoa = can_phien(), (f'{db}:phien_{ma_phien}_ocr',)
        che_do = 'ocr' if '--tham-gia' in tham_so else gia_tri(tham_so, '--che-do') or 'tat-ca'
        if che_do == 'ocr':                                   # mỗi hồ sơ một khóa, script tự kéo / đẩy từng hồ sơ (kho/dieu_phoi)
            return KeHoach(4)
        if che_do == 'tong-hop':                              # đọc / ghi thẳng trên kho
            return KeHoach(4, khoa=khoa)
        if '--phan-tich-lai' in tham_so or '--chi-tao-ra-soat' in tham_so:   # từ JSON đã có: ghi lại JSON, tong_ket, bảng mới
            return KeHoach(4, khoa=khoa, keo=(f'{d}/manifest.json',), keo_neu_co=(f'{d}/tong_ket.json',),
                           keo_mau=((f'{d}/ho_so', MAU_JSON_HO_SO),), day=(f'{d}/ho_so', f'{d}/tong_ket.json', f'{d}/log'))
        if gia_tri(tham_so, '--don-vi') is not None:
            # OCR theo đơn vị (bổ sung): kéo manifest + tong_ket của phiên (gộp rồi ghi đè đúng file cũ, kiểm phiên bản ba bên); KHÔNG kéo
            # ho_so/ cũ hay nguồn — script liệt kê hồ sơ đã OCR, sắp nguồn ngay trên Drive và chỉ kéo PDF của hồ sơ chưa OCR / chưa OCR
            # xong, nối dòng thẳng vào Google Sheet rà soát; đẩy cả dot/<mã> (chỉ file mới / đã sửa: ho_so/<Mã mới>/, manifest, tong_ket)
            return KeHoach(4, khoa=khoa, keo_neu_co=(f'{d}/manifest.json', f'{d}/tong_ket.json'), day=(d,))
        # OCR mới / tiếp nhận: manifest đã có trên kho thì kéo về để script tự từ chối ("Đã có kết quả OCR cho phiên…"), hoặc với
        # --ghi-de dời kết quả cũ ngay trên Drive vào _cu_<giờ>/ (kho/dieu_phoi.chuyen_ket_qua_cu) trong lúc bộ chạy giữ khóa phiên
        return KeHoach(4, khoa=khoa, keo_neu_co=(f'{d}/manifest.json',), day=(d,))
    if buoc == 5:
        d = can_phien()
        # sổ bàn giao (14/11/2026, ban_giao.py): kéo về nếu có — script bỏ hồ sơ đã bàn giao như chế độ máy; chỉ đọc, không đẩy lại
        return KeHoach(5, khoa=(f'{db}:phien_{ma_phien}_ocr',), keo=(f'{d}/manifest.json', f'{d}/tong_ket.json'),
                       keo_neu_co=(f'{db}/ban_giao/so_ban_giao.xlsx',),
                       keo_mau=((f'{d}/ho_so', MAU_JSON_HO_SO),), day=(f'{d}/bao_cao', f'{d}/log'),
                       day_xem=('*/bao_cao/BaoCao_ThuThap_OCR_*.xlsx',), doc_quyen=(f'{d}/bao_cao', f'{d}/log'))
    raise KhoLoi(f'Bước {buoc} không chạy được trên kho Drive')
