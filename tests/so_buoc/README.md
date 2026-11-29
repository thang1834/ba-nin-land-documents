# Bộ so Bước 1, 2, 5 và báo cáo ngày (Python ↔ Rust)

Bước "Ghi" và "So" của GĐ3 ([docs/ke-hoach-rust.md](../../docs/ke-hoach-rust.md)). Bản Python trong `scripts/` là chuẩn; bộ này chạy hai bản trên hai bản sao giống hệt của một cây dữ liệu rồi so **mã thoát, stdout / stderr từng dòng, cây file ra, xlsx từng ô, docx từng phần, JSON và file khác từng byte**.

| File | Việc |
|---|---|
| `du_lieu_gia.py` | Dựng cây dữ liệu giả (một địa bàn đủ, ba địa bàn phụ) ở thư mục tạm |
| `ca_buoc.py` | Danh sách ca |
| `ca_kiem_cheo_b12.py` | Ca thêm của lượt kiểm chéo Bước 1 / 2 (sheet ẩn, ô gộp, tiêu đề lệch, kiểu ô lạ, nguồn không phải xlsx, tham số viết tắt…), nạp ở cuối `ca_buoc.py` |
| `ca_kiem_cheo_b5.py` | Ca thêm của lượt kiểm chéo Bước 5 / báo cáo ngày: sổ theo dõi và báo cáo ngày đã qua Excel thật (COM, chỉ máy Windows cài Excel), xóa / thêm sheet thôn, bản Rust nhường sau khi đã ghi sổ / báo cáo (hoàn tác), nạp ở cuối `ca_buoc.py` |
| `ca_kiem_cheo_b4.py` | Ca thêm của lượt kiểm chéo Bước 4 `--chi-tao-ra-soat`: kiểu ô lạ trong JSON hồ sơ, `tong_ket.json` viết lại (số thực, số lớn, NaN, khóa trùng, surrogate lẻ, lồng quá sâu), manifest `don_vi` lạ, tham số viết tắt / sai kiểu, nạp ở cuối `ca_buoc.py` |
| `so_tep.py` | So hai kết quả: cây, xlsx (dùng phép so của `trung_tam/so_xlsx.py`, thêm vài thuộc tính), docx, JSON, log |
| `so_hai_lenh.py` | Chạy hai lệnh rồi so (dòng lệnh + `BoSo` cho pytest) |
| `chay_py.py` | Chạy script Python như máy không có LibreOffice / kèm đo độ phủ |
| `do_phu.py` | Độ phủ dòng và nhánh của bản Python trên các ca |
| `du_lieu_that.py` | So trên bản sao của một địa bàn thật, không in giá trị |
| `test_so_buoc.py` | Kiểm chính bộ so (vào bộ test chung); so Rust khi có nhị phân |

## Cách chạy

```text
python -X utf8 tests/so_buoc/so_hai_lenh.py --liet-ke [--buoc 1 2 5 ngay] [--ca chữ…]
python -X utf8 tests/so_buoc/so_hai_lenh.py --buoc 2 --nhanh                 # A = Python, B = Rust
python -X utf8 tests/so_buoc/so_hai_lenh.py --b python --ca b2_cap_nhat      # Python so Python: phải 0 lệch
python -X utf8 tests/so_buoc/do_phu.py                                       # độ phủ
python -X utf8 -m pytest tests/so_buoc -q -p no:cacheprovider                # kiểm bộ so; thêm SO_BUOC_DAI=1: mọi ca
```

Bản Rust: đặt `BANIN_LENH_RUST_TEP` = đường dẫn nhị phân. Bộ so gọi `<nhị phân> buoc-1 | buoc-2 | buoc-5 | bao-cao-ngay <cùng tham số với script>`. Mới xong vài bước: `BANIN_SO_BUOC=2` (pytest) hay `--buoc 2`. Nhị phân thoát mã 75 (nhường bản Python) thì bộ so làm như lớp bọc của `scripts/lenh_rust.py`: chạy bản Python cho lệnh đó và đếm "nhường Python" ở dòng kết quả của ca; `BANIN_LENH_NHUONG=<file>` ghi lý do.

Bản Rust được chạy với:

- thư mục làm việc = gốc dự án (mẫu ở `data/templates/`), `GTDD_DATA_ROOT` = gốc cây `data/` của lượt chạy;
- `GTDD_MAY`, `GTDD_NGUOI` cố định; `KHO_BACKEND=local`; không có `GTDD_DIA_BAN` (địa bàn theo `--dia-ban` hoặc `data/cau_hinh.json`);
- **`BANIN_KHONG_LIBREOFFICE=1`** ở ca không cần LibreOffice: nhị phân phải coi như máy không cài soffice (chỉ để thử). Không nhận biến này thì chỉ ca `lo` khớp.

## So thế nào

- Hai lượt chạy ở cùng một đường dẫn (đổi tên thư mục giữa hai lượt) nên đường dẫn không phải che. Giờ chạy trong tên file, ô, JSON, log được che — chỉ mốc giờ nằm trong khoảng chạy của chính lượt đó, giờ của dữ liệu vẫn so.
- Lượt B chạy với hạt giống băm khác lượt A nên chỗ phụ thuộc thứ tự `set` của Python lộ ra.
- stderr: argparse chỉ so câu sau `error:`; cảnh báo thư viện bỏ; Python chết bằng traceback thì bản kia chỉ cần cùng mã thoát và cùng cây file. Câu có chi tiết lỗi của thư viện Python (`(JSONDecodeError: …)`) so nguyên văn; `--noi-loi` / `BANIN_SO_NOI_LOI=1` bỏ phần chi tiết.
- Không so: `data/_he_thong/libreoffice/`, `docProps` của xlsx, các phần của gói xlsx mà openpyxl không đọc.
- `--kin`: chỉ in loại lệch, vị trí, số lượng.

## Thêm ca

Một dòng `them('tên', 'buoc|tham số|…')` trong `ca_buoc.py`; nhiều lệnh thì nhiều chuỗi, chạy lần lượt. `{db}` / `{goc}` ở đầu tham số là thư mục địa bàn / gốc dữ liệu của lượt chạy. `chuan_bi=xa(hàm(db))` sửa cây trước khi chạy (sửa phải tất định); `lo=True` khi cần LibreOffice thật; `khoa='…'` giữ mở một file như Excel (chỉ Windows); `giua=hàm(data)` sửa cây giữa hai lệnh liền nhau, cả hai bản như nhau — ca Bước 5 hai lượt dùng `cat_kiem` vì `<tên báo cáo>_kiem.json` đặt tên theo phút: hai lượt cùng phút thì đè nhau, khác phút thì hai file, tùy máy nhanh chậm. Ca phải 0 lệch ở `--b python` trước khi dùng. Chỉ dữ liệu giả.

## Dữ liệu thật (cổng GĐ3)

```text
python -X utf8 tests/so_buoc/du_lieu_that.py --data "<…>/data" --dia-ban bac_ninh/cam_ly --tam C:/tam/so --cong-gd3
```

`--cong-buoc-1-2` (thay hoặc kèm `--cong-gd3`): Bước 1 phân loại từ file TDP của phiên đã có + file đã xử lý của địa bàn (áp quy chủ, `--roi-buoc-2` trên sổ thật), gộp hai file, tách theo thôn / thôn cũ (kèm lọc chủ), Bước 2 của mỗi phiên có `PHAN_LOAI_DAT.xlsx`.

Chép phần cần ra `--tam` (nguồn chỉ đọc, không PDF), chạy Bước 5 của 11 phiên Cẩm Lý (`PHIEN_CAM_LY`, `--tach-chua-dat --khong-cap-nhat-so --ke-ca-da-ban-giao`), chỉ in loại lệch và số lượng, xóa bản chép. `--phien <mã>`: một phiên; `--lenh "1|--tach-theo-thon|--dot|…"`: lệnh khác; `--khong-lo`: bỏ LibreOffice. Thư mục `--tam` nên ngắn (hồ sơ LibreOffice dài quá 140 ký tự thì soffice dừng).
