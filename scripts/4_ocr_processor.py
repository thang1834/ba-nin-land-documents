"""
Bước 4: Tiếp nhận batch PDF (ZIP hoặc thư mục), OCR và đối chiếu GT ↔ GCN thành dòng người–thửa.

Đầu vào : --source (thư mục PDF rời và/hoặc ZIP; PDF rời xử lý trước, rồi từng ZIP), tên file theo ocr/ingest.py.
          PDF có thể nằm trong thư mục con theo hồ sơ (Bước 0 --sap-xep: <Mã>/<Mã>-GCN.pdf); mã hồ sơ lấy theo tên file.
Đầu ra  : data/<tinh>/<phuong>/dot/<mã phiên>/ (mã phiên phải mới; --ghi-de thì kết quả OCR cũ được chuyển vào _cu_<thời gian>/, không xóa):
          ho_so/<Mã>/ (bản sao PDF + <Mã>.json),
          manifest.json, tong_ket.json, ra_soat.xlsx
  manifest.json            từng file: hash, mã hồ sơ, loại, số trang, trạng thái, lý do bỏ qua
  ho_so/<Mã>/<Mã>.json     dữ liệu trung gian có nguồn (documents + text OCR, people, certificate, rows, issues)
  Ảnh trang chỉ dựng tạm (thư mục tạm của hệ thống) để OCR rồi xóa — không lưu PNG (07/11/2026: PNG 300 dpi ~8 MB/trang chỉ là bản
  phóng to của ảnh JPEG nhúng trong PDF quét, 54 GB cho 4 phiên Cẩm Lý); trang Rà soát OCR dựng ảnh thẳng từ bản sao PDF khi xem.
  Phiên cũ còn PNG: scripts/don_anh_trang.py xóa. Thư mục tạm gtdd_anh_* sót của lần bị Dừng giữa chừng (tiến trình con dừng cứng
  trước khi dọn) được xóa khi bắt đầu lần chạy sau (config.don_thu_muc_tam_sot — cũ hơn 1 giờ, 12/11/2026).
  ra_soat.xlsx             bảng rà soát cho người kiểm (ocr/review.py)
  tong_ket.json            thống kê: số trang theo engine, số dòng đủ C/D/I/J, môi trường

OCR theo đơn vị (--don-vi "<tổ dân phố / xóm | phường/xã>", người dùng chốt 29/10/2026 — giao diện luôn chạy kiểu này):
  phiên = dot/ocr_<tên đơn vị dạng mã> (config.phien_ocr_cua), nguồn = dau_vao/ho_so_quet/<tên đơn vị>/ (config.thu_muc_nguon_ocr)
  khi không truyền --dot / --source. Hồ sơ tải thêm bao nhiêu lần cũng vào nguồn đó; mỗi lần chạy CHỈ OCR hồ sơ chưa có kết quả
  (JSON hồ sơ) ở phiên này hay bất kỳ phiên cũ nào của địa bàn (config.ho_so_da_ocr, đối chiếu theo Mã) — hồ sơ đã OCR in rõ "đã OCR ở
  phiên …" rồi bỏ qua; hồ sơ đã OCR mà nguồn có PDF khác bản đã OCR → bỏ qua + cảnh báo. Dòng của hồ sơ mới NỐI vào mọi bảng rà soát
  của phiên (ra_soat.xlsx / ra_soat_moi_*; trên kho là Google Sheet), giữ nguyên dòng cũ và mọi chỉnh sửa; manifest.json + tong_ket.json
  gộp (ghi nguyên tử) để Bước 5 xuất đủ. Hồ sơ lỗi khi OCR (không có JSON) được OCR lại ở lần sau, dòng chờ "<Mã>#0" cũ tự đặt Loại bỏ
  (mọi hồ sơ đã có JSON mà bảng còn dòng chờ). Hồ sơ có JSON ở CHÍNH phiên này mà còn trang chưa OCR được (hết hạn mức, hết giờ chờ, lỗi
  nhà cung cấp, thiếu engine — tong_ket.json 'ho_so_chua_xong', rà soát RV-4, 30/10/2026) là CHƯA OCR XONG: lần chạy sau OCR lại cả hồ
  sơ (PDF hiện có trong nguồn) vào cùng phiên — ho_so/<Mã>/ cũ dời vào _cu_<giờ>/ho_so/, dòng máy đọc mới đánh số tiếp (<Mã>#3… sau
  #1, #2; JSON ghi 'id_dau'), dòng cũ còn "Chưa kiểm" mà mọi ô vẫn bằng giá trị máy đọc cũ tự đặt Loại bỏ, dòng cũ đã rà soát hoặc không
  còn giá trị máy đọc cũ để so giữ nguyên + ⚠; tong_ket.json 'ocr_lai' đếm số lần OCR lại (trang luôn lỗi thì mỗi lần bấm đều thử lại).
  Mọi hồ sơ được OCR ở phiên này (mới hay OCR lại) đánh số dòng sau số lớn nhất đã dùng cho mã đó trong các bảng rà soát của phiên /
  tong_ket 'ocr_lai' (rà soát R4-2): Dừng giữa chừng không sinh ID trùng. Hồ sơ đã OCR ở phiên cũ theo ngày vẫn bỏ qua.
  --ocr-lai <mã…> (14/11/2026, giao diện "OCR lại hồ sơ chọn"): các hồ sơ đã OCR ở CHÍNH phiên này đi cùng đường OCR lại như hồ sơ chưa
  OCR xong (kể cả PDF bổ sung sau mà lần thường bỏ qua) — thay cho --ghi-de cả đơn vị khi chỉ vài hồ sơ cần đọc lại.
  Hồ sơ có JSON mà thiếu dòng trong bảng / thiếu trong manifest (lần trước ngắt giữa chừng) được bù từ JSON; dòng của lần OCR lại đã nối
  xong (tong_ket 'ocr_lai'.da_noi) mà người kiểm xóa hết thì không bù. --ghi-de (Ép chạy lại):
  dời kết quả cũ của phiên ocr_<…> vào _cu_<giờ>/ rồi OCR lại MỌI hồ sơ của đơn vị (kể cả hồ sơ đã OCR ở phiên cũ — phiên cũ để nguyên).
  Danh sách đã làm (Biểu 1 — da_lam.py, 07/11/2026; dia_ban.json "da_lam"): hồ sơ của nguồn có mã trong đó KHÔNG OCR (kể cả --ghi-de),
  log "• N hồ sơ đã có trong <file> (đã làm) — không OCR", tong_ket 'da_lam_bo_qua'; --ke-ca-da-lam để OCR cả chúng.
  Phiên đã là của đơn vị KHÁC cùng mã (manifest "don_vi"; tên chỉ khác dấu / ký tự, "Xuân Đông" / "Xuân Động") → dừng trước mọi việc
  ghi (config.don_vi_khac_cua_phien). ZIP nằm trong thư mục đơn vị không được đọc (tải ZIP qua giao diện: tự giải nén vào thư mục
  đơn vị). Trên kho: nguồn sắp và liệt kê ngay trên Drive, chỉ kéo PDF của hồ sơ chưa OCR / chưa OCR xong về vùng tạm; thư mục
  ho_so/<Mã>/ trên Drive của hồ sơ sắp OCR lại (lỗi lần trước, chưa OCR xong) được dời vào dot/<mã>/_cu_<giờ>/ho_so/ trước khi OCR
  (doi_ho_so_do_dang_tren_kho).

OCR đơn đăng ký đất đai chưa có GCN (--don-vi <thôn> --loai ddk, người dùng chốt 05/11/2026 — ocr/don_dkdd.py, chỉ trên máy):
  nguồn = dau_vao/bieu_mau_da_ky/<thôn>/ (config.thu_muc_nguon_ddk), mỗi hồ sơ MỘT THƯ MỤC CON tên tùy ý chứa đơn ĐKĐĐ đã ký + CCCD
  (PDF hoặc ảnh, tên file tùy ý); phiên riêng dot/ddk_<thôn> (config.phien_ddk_cua). Máy OCR mọi trang, nhận trang nào là đơn / là
  CCCD theo nội dung (don_dkdd.loai_trang), đọc tờ / thửa trên đơn rồi đặt mã hồ sơ CHUACOGIAY_<mã xã>_<tờ>_<thửa> (mã xã của địa bàn:
  data/<tỉnh>/<xã>/dia_ban.json — thiếu thì dừng), tách thành "<Mã> - GCN.pdf" (trang đơn) + "<Mã> - GT.pdf" (trang CCCD) ngay trong
  thư mục nguồn (file gốc dời vào <Mã>/_goc/), đổi tên thư mục thành <Mã>; không đọc được tờ/thửa → mã tạm DDK_CHUA_RO_<tên thư mục>
  (thư mục cũng đổi theo mã tạm để lần sau không OCR lại; C trống — người kiểm điền T/U ở trang Rà soát, C tự tính); trùng tờ-thửa
  với hồ sơ đã có → mã thêm " (2)". Dòng rà
  soát theo cột BIEU 01 (don_dkdd.build_rows_don: H/I/J/K/L theo CCCD, T/U tờ thửa trên đơn, V/W trống, AY Loại 5, mỗi thửa của đơn
  nhiều thửa một dòng), đối chiếu sổ theo dõi Bước 2 (cảnh báo). Thư mục đã mang mã và đã có JSON ở phiên nào của địa bàn thì bỏ qua
  (--ghi-de OCR lại hết); hồ sơ lỗi khi OCR giữ tên thư mục cũ, lần sau làm lại. Chế độ kho chưa hỗ trợ.
  Lệnh cũ --dot X --source Y (không --don-vi) giữ hành vi cũ: phiên đã có kết quả thì từ chối trừ khi --ghi-de.

Chạy trên kho Drive (bộ chạy chay_tren_kho.py): bảng rà soát là Google Sheet dot/<mã phiên>/ra_soat (đã có thì ra_soat_moi_<giờ>)
dựng thẳng trên kho bằng lớp bảng (ocr/review.tao_ra_soat_sheets), không ghi ra_soat.xlsx; ho_so/, manifest, tong_ket do bộ chạy
đẩy lên; nguồn được sắp ngay trên kho (kho/sap_xep.py); --ghi-de dời kết quả cũ ngay trên Drive vào dot/<mã>/_cu_<giờ>/
(kho/dieu_phoi.chuyen_ket_qua_cu — từ chối khi máy khác còn đang OCR hồ sơ của phiên). Nhiều máy cùng một phiên (--che-do, điều phối ở
kho/dieu_phoi.py):
  tiep-nhan  một máy: tiếp nhận PDF lên kho (ho_so/<Mã>/, manifest.json) + khung bảng rà soát chưa có dòng, không OCR
  ocr        mọi máy: nhận từng hồ sơ chưa máy nào xong, OCR trên máy này, đẩy kết quả lên ho_so/<Mã>/ và thêm dòng vào bảng rà
             soát ngay (người rà soát bắt đầu được luôn); --tham-gia = ocr + chờ tới khi mọi hồ sơ xong (nhận lại hồ sơ của máy treo)
             + máy xong cuối tự tổng hợp
  tong-hop   bảng rà soát đủ dòng, tong_ket.json cộng từ thống kê từng hồ sơ; còn hồ sơ chưa xong thì từ chối (--cho-phep-thieu)
  tat-ca     (mặc định) một máy làm hết như trên

Engine OCR (--engine, mặc định config.OCR_ENGINE):
  llm        Gemini/OpenAI qua config.LLM_PROVIDERS (9router cục bộ chuyển tiếp) — ảnh rời máy, người dùng đã
             xác nhận 22/10/2026; hết hạn mức/lỗi thì chuyển nhà cung cấp kế tiếp trong LLM_PROVIDERS (hiện một combo
             9router); hết nhà cung cấp thì trang ghi "chưa OCR" — Tesseract đang tắt, không dự phòng.
             Chỉ chạy ở máy có 9router (28/10/2026): trước khi nhận hồ sơ nào, chon_engine gọi GET <base_url>/models
             (llm_ocr.kiem_ket_noi, 3 s, không gửi ảnh); không có khóa hoặc không gọi được → dừng ✗ (Tesseract tắt).
             Rồi MỘT yêu cầu thử chỉ chữ (llm_ocr.thu_model, 31/10/2026 — /models đạt cả khi tài khoản phía sau combo mất đăng
             nhập): tài khoản 9router mất đăng nhập / khóa sai / hết hạn mức → dừng ✗ trước khi tiếp nhận; lỗi khác chỉ ⚠, vẫn chạy.
             --skip-ocr và --che-do tiep-nhan / tong-hop không kiểm.
  tesseract  chỉ cục bộ, không gửi gì ra ngoài.
Tọa độ ô trên ảnh (08/11/2026, ocr/toa_do.py — RapidOCR, PP-OCR của Paddle chạy onnxruntime, phụ thuộc TÙY CHỌN): có thư viện thì mỗi
  hồ sơ vừa OCR xong được tính khung dòng ở MỘT luồng nền của tiến trình chính (_tinh_khung, không làm chậm LLM) → JSON ghi
  documents[].pages[].khung và rows[]._fields_src[cột].bbox (0–1); trang Rà soát vẽ khung đỏ đúng ô khi bấm ô form, thiếu thì dải ước
  lượng. Một RapidOCR cho cả lượt (10/11/2026; trước đó mỗi tiến trình con một bản, --workers 16 = 16 model × 8 luồng onnxruntime, CPU
  95 %): GPU khi cài onnxruntime-directml (card bất kỳ, gói phát hành có sẵn) hay onnxruntime-gpu (NVIDIA), không thì CPU tối đa toa_do.luong_toi_da() luồng (nửa số luồng CPU). --toa-do: chỉ tính tọa
  độ cho mọi hồ sơ đã OCR của phiên (song song min(--workers, toa_do.tien_trinh_toi_da()) tiến trình, chia nhau luong_toi_da() luồng
  onnxruntime; không gọi LLM, không cần 9router); hồ sơ đã có khung bỏ qua. --toa-do-llm: như trên nhưng hỏi model OCR (combo 9router) hộp của từng ô theo giá trị
  đã có, một yêu cầu mỗi trang, --workers × config.LLM_PAGE_WORKERS yêu cầu cùng lúc (chờ mạng, nhanh hơn RapidOCR trên máy yếu; tốn hạn
  mức, ảnh rời máy như OCR; đúng trên GCN mẫu mới + thẻ, GCN mẫu cũ hay sai — toa_do.gan_khung_llm).
Mỗi hồ sơ là một việc độc lập → --workers N chạy song song (process_ho_so). Không sửa PDF nguồn. Một hồ sơ ném lỗi không dừng cả phiên
(tat-ca, 29/10/2026): dòng ✗, một dòng rà soát "Chưa OCR xong", tong_ket.json ghi 'ho_so_loi'; hồ sơ khác vẫn có bảng + tổng kết, thoát mã 1.
Tiến trình con bị ngắt (pool vỡ, mọi hồ sơ còn lại cùng rơi) ghi POOL_VO và khuyên giảm --workers thay vì sửa file PDF.
Log gọn (31/10/2026): cảnh báo sắp xếp / tiếp nhận gom theo loại (gom_canh_bao — số lượng, tối đa 5 ví dụ, cách xử lý; bản đầy đủ ở tab
"File bỏ qua - cảnh báo" của bảng rà soát, cảnh báo sắp xếp ở dot/<phiên>/log/canh_bao_tiep_nhan_<giờ>.txt), trang chưa OCR gom một
dòng ✗ mỗi hồ sơ kèm nguyên nhân (dong_loi_ho_so), lỗi dồn dập (≥ 80 % của 30 trang gần nhất) in một dòng ✗ chung (CanhBaoDonDap):
quá tải chỉ cảnh báo; tài khoản trong 9router mất đăng nhập thì ngừng nhận hồ sơ mới (DUNG_SOM: dòng chờ như hồ sơ lỗi, mã thoát 1).

Cách chạy:
  python -X utf8 scripts/4_ocr_processor.py --don-vi "Bích Động" --engine llm --workers 4   # OCR theo đơn vị: chỉ hồ sơ chưa OCR
  python -X utf8 scripts/4_ocr_processor.py --don-vi "Bích Động" --ghi-de                   # Ép chạy lại cả đơn vị
  python -X utf8 scripts/4_ocr_processor.py --don-vi "An Đức" --loai ddk                    # đơn ĐKĐĐ chưa có GCN + CCCD: phiên ddk_an_duc
  python -X utf8 scripts/chay_tren_kho.py --buoc 4 -- 4_ocr_processor.py --don-vi "Bích Động" --engine llm   # trên kho (--dot tự suy)
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --source "data/bac_ninh/viet_yen/dau_vao/ho_so_quet/<bộ>" --engine llm --workers 4
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --phan-tich-lai      # phân tích lại từ text đã OCR, không OCR lại
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --chi-tao-ra-soat    # tạo lại bảng rà soát từ JSON; dựng tong_ket.json nếu thiếu và đủ JSON mọi hồ sơ
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --source ... --ghi-de # phiên đã OCR: dọn kết quả cũ sang _cu_<thời gian>/ rồi OCR lại
  python -X utf8 scripts/chay_tren_kho.py --buoc 4 --dot dot01 -- 4_ocr_processor.py --dot dot01 --che-do tiep-nhan --source kho:dau_vao/ho_so_quet/<bộ>
  python -X utf8 scripts/chay_tren_kho.py --buoc 4 --dot dot01 -- 4_ocr_processor.py --dot dot01 --tham-gia --engine llm --workers 4   # mỗi máy
  python -X utf8 scripts/chay_tren_kho.py --buoc 4 --dot dot01 -- 4_ocr_processor.py --dot dot01 --che-do tong-hop
  (--dia-ban <tinh>/<phuong> khi không dùng địa bàn mặc định trong data/cau_hinh.json; PDF rời trong nguồn được tự xếp
   vào <Mã>/ trước khi sao chép, tắt bằng --khong-sap-xep. Với --don-vi trên máy (không phải kho): ảnh chụp .jpg/.png/.tif
   trong <Mã>/ được ghép thành <Mã> - GCN.pdf / <Mã> - GT.pdf trước khi liệt kê, ảnh gốc dời vào <Mã>/_anh_da_ghep/ —
   ingest.ghep_anh_cay, 02/11/2026; trên kho ảnh chưa được ghép)
"""

import argparse
import ast
import functools
import json
import os
import re
import shutil
import sys
import tempfile
import time
import unicodedata
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ocr import don_dkdd, extract, ingest, llm_ocr, review, toa_do, validate  # noqa: E402


safe_stem = ingest.safe_stem      # giữ tên cũ cho chỗ gọi trong script này


def ghi_json(path, obj):
    """Ghi manifest.json / tong_ket.json / ho_so/<Mã>/<Mã>.json qua <tên>.tmp rồi os.replace: ngắt giữa lúc ghi (đĩa đầy, mất điện,
    Dừng) không để lại file cụt — tong_ket.json cụt vẫn được coi là phiên đã xong, Bước 5 / --chi-tao-ra-soat vỡ JSONDecodeError (rà
    soát T8-202, 29/10/2026); JSON hồ sơ cụt mất văn bản OCR đã trả tiền LLM (RV-6). Tên tạm kèm pid + luồng (config.ghi_json,
    11/11/2026): hai Bước 4 cùng phiên (bấm OCR mới hai lần nhanh, dòng lệnh + giao diện) không tráo file tạm của nhau."""
    path = Path(path)
    tam = path.with_name(f'{path.name}.{os.getpid()}_{time.monotonic_ns()}.tmp')
    try:
        with open(tam, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        os.replace(tam, path)
    finally:
        tam.unlink(missing_ok=True)


def write_ra_soat(out_dir, all_rows, entries, groups, path=None, dung_lai=False):
    """Bảng rà soát sửa được cho người kiểm (ocr/review.py). → nơi ghi (đường dẫn file, hoặc mô tả Google Sheet trên kho).
    dung_lai: chỉ trên kho (ra_soat_tren_kho)."""
    skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                'canh_bao': ' | '.join(e.canh_bao)} for e in entries if e.trang_thai != 'ok' or e.canh_bao]
    counts = {ma: (len(d['GCN']), len(d['GT'])) for ma, d in groups.items()}
    import kho
    if kho.tren_kho():
        return ra_soat_tren_kho(out_dir, all_rows, skipped, counts, dung_lai)
    path = path or config.bang_ra_soat(out_dir)
    review.write_review(path, all_rows, skipped, counts)
    return path


def ra_soat_tren_kho(out_dir, rows, skipped, counts, dung_lai=False):
    """Bảng rà soát là Google Sheet dot/<mã phiên>/ra_soat trên kho (đã có thì ra_soat_moi_<giờ>, không ghi đè bảng đang rà soát).
    dung_lai (tiếp nhận phiên nhiều máy, chưa có manifest trên kho): bảng ra_soat đã có là khung của lần tiếp nhận trước bị ngắt
    trước khi đẩy → dùng lại, chỉ dựng lại tab file bỏ qua / hồ sơ — các máy OCR thêm dòng vào đúng bảng ra_soat."""
    import kho
    from kho.loi import KhoLoi
    try:
        k, b = kho.mo_kho_bang()
        goc = f'{config.DIA_BAN}/dot/{Path(out_dir).name}'
        p = f'{goc}/ra_soat.xlsx'
        t = k.thong_tin(p)
        if t is not None and dung_lai:
            review.thay_tab_phu(b, t.id, skipped, counts)
            return f'Google Sheet {p} trên kho (dùng lại khung đã có, https://docs.google.com/spreadsheets/d/{t.id}/edit)'
        if t is not None:
            p = f'{goc}/ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
        t = k.tao_sheet(p)
        review.tao_ra_soat_sheets(b, t.id, rows, skipped, counts)
    except KhoLoi as e:
        raise SystemExit(f'✗ Không tạo được bảng rà soát trên kho: {e}') from None
    return f'Google Sheet {p} trên kho (https://docs.google.com/spreadsheets/d/{t.id}/edit)'


def reparse_batch(batch_dir):
    """Phân tích lại từ văn bản đã OCR (không OCR lại, không gọi dịch vụ ngoài): ghi lại ho_so/*.json và tạo bảng
    rà soát mới (không ghi đè bảng cũ). Dùng khi parser đổi quy tắc. Bản phụ Tesseract (text_alt) dùng nếu đã lưu. Text đã lưu từ
    trước 28/10/2026 có thể còn dấu rời (NFD) → về NFC như Bước 4 hiện ghi. Hồ sơ OCR lại (JSON có 'id_dau') giữ số dòng đã đánh tiếp."""
    all_rows = []
    theo_don_vi = bool((_doc_json(batch_dir / 'manifest.json') or {}).get('don_vi'))     # lời khuyên của _loi_note

    def nfc(s):
        return unicodedata.normalize('NFC', s or '')
    for p in ingest.tim_json_ho_so(batch_dir):
        with open(p, encoding='utf-8') as f:
            hs = json.load(f)
        ma = hs['ma_ho_so']
        gt_cards, gt_pages_n, cert = [], 0, None
        for doc in hs['documents']:
            pages = []
            for pg in doc['pages']:
                pr = extract.PageRead(file=doc['file'], page=pg['page'], image=pg.get('image', ''), rotation=pg.get('rotation', 0),
                                      engine=pg.get('engine', ''), status=pg.get('status', ''), error=pg.get('error', ''),
                                      text=nfc(pg.get('text')), mean_conf=pg.get('mean_conf') or 0.0)
                if pg.get('text_alt'):
                    pr.alt = extract.PageRead(file=doc['file'], page=pg['page'], image=pr.image, text=nfc(pg['text_alt']), status='ok')
                pr.text_focus = nfc(pg.get('text_focus'))
                pages.append(pr)
            if doc['loai'] == 'GT':
                gt_pages_n += len(pages)
                for pr in pages:
                    gt_cards += extract.parse_gt_page(pr)
            else:
                c = extract.parse_gcn_pages(pages, ma)
                if cert is None:
                    cert = c
                else:
                    for k in ('so_phat_hanh', 'so_vao_so', 'ngay_cap', 'chu', 'thua', 'dia_chi_thua', 'muc_dich',
                              'thoi_han', 'nguon_goc', 'bien_dong', 'trang', 'issues'):
                        cert[k] += c[k]
        persons, orphans = extract.merge_cards(gt_cards)
        files = {'GCN': [d['file'] for d in hs['documents'] if d['loai'] == 'GCN'],
                 'GT': [d['file'] for d in hs['documents'] if d['loai'] == 'GT'], '_gt_pages': gt_pages_n}
        rows, issues = validate.build_rows(ma, persons, orphans, cert, files)
        for n, r in enumerate(rows, hs.get('id_dau') or 1):
            r['_id'] = f'{ma}#{n}'
            r['_phan_loai'] = validate.classify(r)
            r['_so_trang'] = f"{len(cert['trang']) if cert else 0} / {gt_pages_n}"
        _loi_note(hs['documents'], rows, issues, theo_don_vi)
        hs.update(people=persons, gt_orphans=orphans, certificate=cert, rows=rows, issues=issues)
        if not toa_do.thieu_khung(hs):                # khung dòng đã có (Bước 4 / --toa-do): tính lại hộp ô cho dòng mới, không cần model
            toa_do.gan_khung(hs, _khong_co_anh)
        ghi_json(p, extract.to_jsonable(hs))          # ngắt giữa lúc ghi: bản cũ (văn bản OCR) còn nguyên (RV-6)
        all_rows += rows
        print(f'   • {ma}: {len(rows)} dòng người–thửa; vấn đề: {len(issues)}')
    with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
        files = json.load(f)['files']
    entries = [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]
    groups = ingest.group_by_ho_so(entries)
    target = config.bang_ra_soat(batch_dir)
    if target.exists():
        target = batch_dir / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_ra_soat(batch_dir, all_rows, entries, groups, target)
    return target, len(all_rows)


def tong_ket(dot, entries, groups, rows, stats, env=None, t0=None, t1=None, ghi_chu='', ho_so_loi=None):
    """Nội dung tong_ket.json — một chỗ duy nhất cho cả chạy OCR và dựng lại (--chi-tao-ra-soat) để Bước 5 / tinh_trang đọc đủ khóa.
    ho_so_loi {mã: lỗi}: hồ sơ ném lỗi khi OCR (chế độ tat-ca) — ghi khóa 'ho_so_loi' để dựng lại bảng giữ dòng "Chưa OCR xong"."""
    tt = [e.trang_thai for e in entries]
    d = {'batch_id': dot, 'dot': dot, 'dia_ban': config.DIA_BAN, 'thoi_gian': datetime.now().isoformat(timespec='seconds'),
         'moi_truong': env or {}, 'pdf_hop_le': tt.count('ok'), 'pdf_bo_qua': tt.count('bo_qua'), 'pdf_loi': tt.count('loi'),
         'ho_so': len(groups), **{k: stats.get(k, 0) for k in TRANG_KEYS},
         'ho_so_du_gcn_gt': sum(1 for g in groups.values() if g['GCN'] and g['GT']),
         'ho_so_chi_gcn': sum(1 for g in groups.values() if g['GCN'] and not g['GT']),
         'ho_so_chi_gt': sum(1 for g in groups.values() if g['GT'] and not g['GCN']),
         'ocr_bat_dau': t0.isoformat(timespec='seconds') if t0 else '', 'ocr_ket_thuc': t1.isoformat(timespec='seconds') if t1 else '',
         'ocr_tong_giay': round((t1 - t0).total_seconds()) if t0 and t1 else 0,
         'dong_sau_tach': len(rows),
         'du_CDIJ': sum(1 for r in rows if str(r.get('_phan_loai') or '').startswith('Đủ')),
         'can_bo_sung': sum(1 for r in rows if not str(r.get('_phan_loai') or '').startswith('Đủ')),
         'dong_co_van_de': sum(1 for r in rows if r.get('_issues'))}
    if ghi_chu:
        d['ghi_chu'] = ghi_chu
    if ho_so_loi:
        d['ho_so_loi'] = dict(ho_so_loi)
    return d


POOL_VO = 'BrokenProcessPool: tiến trình con bị ngắt (thiếu RAM / lỗi bản địa) — thường không phải lỗi file của hồ sơ này'
DUNG_SOM = 'chưa OCR: Bước 4 ngừng nhận hồ sơ mới vì tài khoản trong 9router mất đăng nhập'     # CanhBaoDonDap.dung (31/10/2026)
CACH_DUNG_SOM = 'đăng nhập lại tài khoản đó trong dashboard 9router (http://localhost:20128/dashboard)'


def _dong_ho_so_loi(ma, docs, loi, theo_don_vi=False):
    """Hồ sơ ném lỗi khi OCR (không có JSON): một dòng rà soát phân loại "Chưa OCR xong" (như trang chưa OCR, _loi_note) để người kiểm
    thấy hồ sơ trong bảng và Bước 5 không lặng lẽ bỏ nó. docs: {'GCN': [ManifestEntry], 'GT': [...]} của hồ sơ. loi = POOL_VO (pool
    vỡ: mọi hồ sơ còn chờ / đang chạy cùng rơi) thì khuyên giảm số hồ sơ song song thay vì sửa file. ID dòng '<Mã>#1' như trước.
    theo_don_vi: phiên ocr_<đơn vị> — cách xử lý là bấm OCR mới lần nữa (hồ sơ chưa có kết quả được OCR lại), không phải mã phiên mới;
    ID dòng '<Mã>#0' (review.id_cho_loi) vì hồ sơ được OCR lại vào CÙNG phiên, dòng máy đọc mới '<Mã>#1…' không trùng dòng chờ."""
    files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': 0}
    rows, _ = validate.build_rows(ma, [], [], None, files)
    if theo_don_vi:
        cach = ('giảm "Hồ sơ xử lý song song" (--workers) rồi bấm OCR mới lần nữa' if loi == POOL_VO
                else f'{CACH_DUNG_SOM} rồi bấm OCR mới lần nữa' if loi == DUNG_SOM
                else 'sửa / xin lại file PDF (thay trong thư mục hồ sơ của đơn vị) rồi bấm OCR mới lần nữa')
        cach += ' — hồ sơ chưa có kết quả được OCR lại, dòng này tự đặt Loại bỏ'
    else:
        cach = ('giảm "Hồ sơ xử lý song song" (--workers) rồi chạy lại hồ sơ này với mã phiên mới' if loi == POOL_VO
                else f'{CACH_DUNG_SOM} rồi chạy lại hồ sơ này với mã phiên mới' if loi == DUNG_SOM
                else 'sửa / xin lại file PDF rồi chạy lại hồ sơ này với mã phiên mới')
    rows = rows[:1]
    for r in rows:
        r.update({'_id': review.id_cho_loi(ma) if theo_don_vi else f'{ma}#1', '_phan_loai': 'Chưa OCR xong', '_so_trang': '0 / 0',
                  '_issues': [f'CHƯA OCR XONG: lỗi khi xử lý hồ sơ ({loi[:160]}); {cach}']})
    return rows


TRANG_KEYS = ('trang_ok', 'trang_loi', 'trang_thieu_engine', 'trang_text_layer', 'trang_llm', 'trang_tesseract', 'trang_het_han_muc', 'trang_chua_ocr')


def trang_chua_xong(hs):
    """Số trang chưa OCR được (status != 'ok': hết hạn mức, hết giờ chờ, lỗi nhà cung cấp, thiếu engine) của một JSON hồ sơ — > 0 là
    hồ sơ "chưa OCR xong" (OCR theo đơn vị OCR lại ở lần sau, tong_ket.json 'ho_so_chua_xong')."""
    return sum(1 for d in hs.get('documents') or [] for p in d.get('pages') or [] if p.get('status') != 'ok')


def _so_id(i):
    """Số n của ID dòng máy đọc '<Mã>#<n>' (0 với dòng chờ '#0', ID khác / dòng thêm tay '#tay<n>')."""
    x = str(i or '').rsplit('#', 1)[-1]
    return int(x) if '#' in str(i or '') and x.isdigit() else 0


def dem_trang_json(hs_list):
    """Thống kê trang (như lúc OCR) từ JSON hồ sơ đã có — cho tong_ket.json dựng lại."""
    st = {k: 0 for k in TRANG_KEYS}
    for hs in hs_list:
        for doc in hs.get('documents', []):
            for pg in doc.get('pages', []):
                status, engine, err = pg.get('status'), pg.get('engine') or '', pg.get('error') or ''
                st['trang_ok' if status == 'ok' else 'trang_thieu_engine' if status == 'thieu_engine' else 'trang_loi'] += 1
                if status == 'ok' and engine != 'text-layer':
                    st['trang_tesseract' if engine.startswith('tesseract') else 'trang_llm'] += 1
                if engine == 'text-layer':
                    st['trang_text_layer'] += 1
                if llm_ocr.is_quota_error(err):
                    st['trang_het_han_muc'] += 1
                if status == 'loi':
                    st['trang_chua_ocr'] += 1
    return st


def chuyen_ket_qua_cu(td, cu):
    """--ghi-de: KHÔNG xóa — chuyển kết quả OCR cũ (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, danh_gia/, log/ kể cả sao lưu rà soát)
    vào dot/<mã>/_cu_<thời gian>/ bằng os.replace (cùng ổ, tức thì). Chuyển dở (file đang mở trong Excel…) thì trả lại hết và ném OSError."""
    cu_dir = td['DOT'] / f'_cu_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
    cu_dir.mkdir(parents=True, exist_ok=True)
    da = []
    try:
        for x in cu:
            os.replace(x, cu_dir / x.name)
            da.append(x)
    except OSError as e:
        for x in da:
            os.replace(cu_dir / x.name, x)
        try:
            cu_dir.rmdir()
        except OSError:
            pass
        raise OSError(f'không chuyển được {x.name}: {e} — đóng file đang mở (Excel?) rồi chạy lại; chưa đụng gì') from e
    return cu_dir


def chuyen_ket_qua_cu_tren_kho(dot, cu):
    """--ghi-de trong bộ chạy kho: kết quả cũ nằm trên Drive (bộ chạy chỉ kéo manifest về để biết phiên đã OCR) → dời ngay trên Drive
    (kho/dieu_phoi.chuyen_ket_qua_cu), bỏ các bản vừa kéo về trên máy để lần đẩy sau tạo file mới. → (thư mục _cu_ trên kho, [tên đã dời])."""
    import kho
    from kho import dieu_phoi
    from kho.loi import KhoLoi
    try:
        k, _ = kho.mo_kho_bang()
        kq = dieu_phoi.chuyen_ket_qua_cu(k, dieu_phoi.Phien(config.DIA_BAN, dot))
    except KhoLoi as e:
        raise SystemExit(f'✗ --ghi-de trên kho: {e}') from None
    for x in cu:
        shutil.rmtree(x) if x.is_dir() else x.unlink()
    return kq


def rebuild_ra_soat(batch_dir):
    """Tạo lại bảng rà soát từ JSON đã có (không OCR lại); không ghi đè bảng đang có. Dựng tong_ket.json nếu thiếu và MỌI hồ sơ
    trong manifest đã có JSON (OCR ngắt trước khi ghi tổng kết); còn thiếu hồ sơ thì không dựng — đợt vẫn là "dở dang"."""
    rows, hs_list = [], []
    for p in ingest.tim_json_ho_so(batch_dir):
        with open(p, encoding='utf-8') as f:
            hs = json.load(f)
        hs_list.append(hs)
        for n, r in enumerate(hs['rows'], 1):
            r.setdefault('_id', f"{hs['ma_ho_so']}#{n}")
            rows.append(r)
    review.khoi_phuc_ngay(rows)
    with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
        mf = json.load(f)
    files = mf['files']
    entries = [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]
    groups = ingest.group_by_ho_so(entries)
    tk = batch_dir / 'tong_ket.json'
    try:                                      # hồ sơ lỗi khi OCR (không có JSON) ghi trong tổng kết: giữ dòng "Chưa OCR xong" của chúng
        ho_so_loi = (json.loads(tk.read_text(encoding='utf-8')).get('ho_so_loi') or {}) if tk.exists() else {}
    except (OSError, ValueError):
        ho_so_loi = {}
    co_json = {hs.get('ma_ho_so') for hs in hs_list}
    for ma, loi in ho_so_loi.items():
        if ma in groups and ma not in co_json:
            rows += _dong_ho_so_loi(ma, groups[ma], loi, theo_don_vi=bool(mf.get('don_vi')))
    target = config.bang_ra_soat(batch_dir)
    if target.exists():
        target = batch_dir / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_ra_soat(batch_dir, rows, entries, groups, target)
    # phiên theo đơn vị: hồ sơ chưa OCR xong (còn trang lỗi) tính lại từ JSON — OCR mới lần sau OCR lại chúng (RV-4)
    cx = {hs.get('ma_ho_so'): n for hs in hs_list if (n := trang_chua_xong(hs))} if mf.get('don_vi') else None
    if not tk.exists():
        thieu = [ma for ma in groups if ma not in {hs.get('ma_ho_so') for hs in hs_list}]
        if thieu:
            print(f'   ⚠ Chưa có tong_ket.json và còn {len(thieu)} hồ sơ chưa OCR ({", ".join(thieu[:5])}{"…" if len(thieu) > 5 else ""}) '
                  '→ không dựng tổng kết: phiên vẫn "dở dang", chạy lại Bước 4 (Ép chạy lại) để OCR nốt')
        else:
            d = tong_ket(batch_dir.name, entries, groups, rows, dem_trang_json(hs_list),
                         ghi_chu='Dựng lại từ JSON hồ sơ (--chi-tao-ra-soat): không có thời gian OCR')
            if cx:
                d['ho_so_chua_xong'] = cx
            ghi_json(tk, d)
            print(f'   ⚠ Chưa có tong_ket.json (OCR ngắt trước khi ghi) → đã dựng lại từ JSON của {len(groups)} hồ sơ: {tk}')
    elif cx is not None:
        d = _doc_json(tk)
        if d is not None and (d.get('ho_so_chua_xong') or {}) != cx:
            d.pop('ho_so_chua_xong', None)
            d.update({'ho_so_chua_xong': cx} if cx else {})
            ghi_json(tk, d)
            print(f'   Hồ sơ chưa OCR xong (còn trang chưa OCR được) tính lại từ JSON: {len(cx)}'
                  + (f' ({", ".join(list(cx)[:10])}{"…" if len(cx) > 10 else ""}) — OCR mới lần sau OCR lại chúng' if cx else ''))
    return target, len(rows)


# ------------------------------------------------------------------------------------------- log Bước 4 gọn (31/10/2026)
# Một lần chạy thật (366 hồ sơ, 16 tiến trình) in ~400 dòng cảnh báo tiếp nhận (mỗi cặp file hai lần), một dòng ✗ cho mỗi trang lỗi
# (cắt ngang chữ) và không câu chung nào khi gần mọi trang lỗi HTTP 503. Các hàm dưới đây chỉ đổi cách in — trừ CanhBaoDonDap.dung:
# tài khoản phía sau combo 9router mất đăng nhập thì ocr_cac_ho_so ngừng nhận hồ sơ mới (thử lại không bao giờ được).
VI_DU_TOI_DA = 5


def _vi_du(ds, toi_da=VI_DU_TOI_DA):
    """'a, b, c, d, e (+N)' — tối đa toi_da ví dụ."""
    ds = list(ds)
    return ', '.join(ds[:toi_da]) + (f' (+{len(ds) - toi_da})' if len(ds) > toi_da else '')


def chuoi_nguyen_nhan(dem, loi=None):
    """{khóa nguyên nhân: số trang} → '9router lỗi máy chủ (HTTP 5xx) 497, hết giờ chờ / lỗi mạng 3' (nhiều trang trước). loi
    {khóa: [chuỗi lỗi]} (tùy chọn) cho nhãn chi tiết (mã HTTP, tài khoản — llm_ocr.mo_ta_nguyen_nhan)."""
    return ', '.join(f'{llm_ocr.mo_ta_nguyen_nhan(k, (loi or {}).get(k, ()))} {n}'
                     for k, n in sorted(dem.items(), key=lambda x: -x[1]) if n)


def dong_loi_ho_so(ma, loi, so_trang):
    """Dòng ✗ duy nhất của một hồ sơ còn trang chưa OCR: '✗ <Mã>: K/N trang chưa OCR — <nguyên nhân>' (một nguyên nhân: nhãn chi
    tiết; nhiều: 'nhãn k, nhãn k'). loi: lỗi của từng trang chưa OCR. ui/core/logview.py (ERR_RE) gom dòng này vào khối của hồ sơ."""
    theo = {}
    for x in loi:
        theo.setdefault(llm_ocr.nguyen_nhan(x), []).append(x)
    if len(theo) == 1:
        (k, ds), = theo.items()
        ly_do = llm_ocr.mo_ta_nguyen_nhan(k, ds)
    else:
        ly_do = chuoi_nguyen_nhan({k: len(v) for k, v in theo.items()}, theo)
    return f'   ✗ {ma}: {len(loi)}/{so_trang} trang chưa OCR — {ly_do}'


class CanhBaoDonDap:
    """Cảnh báo chung khi lỗi trang dồn dập (31/10/2026: từ hồ sơ ~19 gần mọi trang lỗi HTTP 503 mà log không nói gì chung). Mỗi hồ
    sơ xong: them(i, số trang đọc được, {nguyên nhân: số trang lỗi}) → dòng ✗ cần in hoặc None. Trong CUA_SO trang gần nhất mà ≥ NGUONG
    là cùng một họ lỗi — quá tải (máy chủ 5xx / hết giờ chờ, llm_ocr.QUA_TAI) hay tài khoản 9router mất đăng nhập — thì in MỘT lần,
    nhắc lại khi đã qua NHAC_LAI hồ sơ. Quá tải: chỉ cảnh báo, Bước 4 chạy tiếp (không tự dừng). Tài khoản 9router: thử lại không
    bao giờ được → dung = True, ocr_cac_ho_so ngừng nhận hồ sơ mới (hồ sơ đang chạy làm nốt)."""
    CUA_SO, NGUONG, NHAC_LAI = 30, 0.8, 50

    def __init__(self, theo_don_vi=False):
        self.trang = deque(maxlen=self.CUA_SO)
        self.lan_cuoi = {}
        self.dung = False
        self.theo_don_vi = theo_don_vi

    def them(self, i, trang_ok, nguyen_nhan):
        self.trang.extend(['ok'] * trang_ok)
        for k, n in nguyen_nhan.items():
            self.trang.extend(['qua_tai' if k in llm_ocr.QUA_TAI else k] * n)
        if len(self.trang) < self.CUA_SO:
            return None
        dem = Counter(self.trang)
        for ho in ('tai_khoan_9router', 'qua_tai'):
            if dem[ho] < self.NGUONG * len(self.trang) or (ho in self.lan_cuoi and i - self.lan_cuoi[ho] < self.NHAC_LAI):
                continue
            self.lan_cuoi[ho] = i
            lai = ('bấm OCR mới lần nữa: hồ sơ chưa OCR / chưa OCR xong sẽ được OCR lại' if self.theo_don_vi
                   else 'chạy lại các hồ sơ bị ảnh hưởng với mã phiên mới')
            if ho == 'tai_khoan_9router':
                self.dung = True
                return (f'   ✗ Tài khoản trong 9router mất đăng nhập: {dem[ho]}/{len(self.trang)} trang gần nhất bị từ chối xác thực — '
                        'ngừng nhận hồ sơ mới (hồ sơ đang chạy làm nốt). Mở dashboard 9router (http://localhost:20128/dashboard) đăng nhập '
                        f'lại tài khoản đó (tên ở dòng ✗ của hồ sơ), rồi {lai}')
            return (f'   ✗ 9router đang lỗi / quá tải: {dem[ho]}/{len(self.trang)} trang gần nhất lỗi máy chủ (HTTP 5xx) / hết giờ chờ — '
                    'bấm ⏹ Dừng, giảm "Hồ sơ xử lý song song" (ví dụ 4), kiểm dashboard 9router (http://localhost:20128/dashboard), '
                    f'rồi {lai}. Không dừng thì Bước 4 vẫn chạy tiếp')
        return None


# Cảnh báo sắp xếp ([0]) và tiếp nhận (manifest, [2]) gom theo loại: (khóa, mẫu, biểu tượng, mô tả, cách xử lý) — thứ tự in
LOAI_CANH_BAO = (
    ('khac_nd_sx', re.compile(r'thư mục hồ sơ đã có file cùng tên KHÁC nội dung'), '⚠',
     'file trùng tên nhưng KHÁC nội dung với file đã có trong thư mục hồ sơ — không ghi đè, file nằm nguyên chỗ',
     'kiểm tra tay: giữ bản đúng, bản kia đổi tên (hậu tố ghi chú, ví dụ "_2") hoặc bỏ'),
    ('cung_nd_sx', re.compile(r'đã có file cùng nội dung trong thư mục hồ sơ'), '⚠',
     'file đã có bản cùng nội dung trong thư mục hồ sơ — để nguyên bản ở ngoài', 'bỏ bản ở ngoài được'),
    ('khong_pdf', re.compile(r'Không phải PDF'), '⚠', 'file không phải PDF — bỏ qua',
     'chỉ PDF (và ảnh JPG/PNG/TIF — tự ghép thành PDF) được OCR'),
    ('anh_khong_ma', re.compile(r'^Ảnh không rõ mã hồ sơ'), '⚠', 'ảnh chụp không rõ mã hồ sơ — không ghép, bỏ qua',
     'đặt ảnh vào thư mục <Mã>/ hoặc đặt tên "<Mã> - GCN 1.jpg"'),
    ('anh_kho', re.compile(r'^Ảnh chụp trên kho chưa được ghép'), '⚠', 'ảnh chụp trên kho — chưa ghép thành PDF, bỏ qua',
     'ghép trên máy rồi tải PDF lên kho'),
    ('zip', re.compile(r'ZIP trong thư mục đơn vị'), '⚠', 'ZIP trong thư mục đơn vị — không đọc',
     'tải ZIP qua giao diện (tự giải nén vào thư mục đơn vị) hoặc giải nén vào đây'),
    ('khac_nd_luu', re.compile(r'trùng tên nhưng KHÁC nội dung với file đã có'), '⚠',
     'file trùng tên nhưng KHÁC nội dung với file đã có trong thư mục hồ sơ — lưu thêm thành "… (2).pdf"',
     'kiểm tra tay bản nào đúng, đặt "Loại bỏ" cho dòng của bản sai'),
    ('bo_trung', re.compile(r'trùng nội dung với file đã có trong'), '⚠', 'file trùng nội dung với file đã có — chỉ giữ một bản', ''),
    ('cung_ma', re.compile(r'^Có \d+ file cùng mã (?P<ma>.+) loại (?P<loai>\w+):'), '⚠',
     'hồ sơ có nhiều file cùng loại — giữ đủ, OCR cả', 'kiểm file nào đúng, bản thừa thì bỏ khỏi thư mục hồ sơ'),
    ('hau_to', re.compile(r'^Tên file có hậu tố ghi chú'), '⚠', 'file có hậu tố ghi chú sau tên loại — mã hồ sơ lấy phần trước',
     'kiểm mã hồ sơ đúng'),
    ('nham_tm', re.compile(r'nhưng nằm trong thư mục hồ sơ'), '⚠', 'file nằm trong thư mục của hồ sơ khác (mã lấy theo tên file)',
     'chuyển file về đúng thư mục hồ sơ'),
    ('trung_khac_ma', re.compile(r'^Nội dung trùng \(sha256\) với (?P<ds>\[.*\]); khác mã hồ sơ'), 'ℹ',
     'nhóm file trùng nội dung ở các mã hồ sơ khác nhau — không loại (thường một người có nhiều GCN, bình thường)', ''),
    ('trung_nd', re.compile(r'^Nội dung trùng \(sha256\) với (?P<ds>\[.*\])'), '⚠', 'nhóm file trùng nội dung trong cùng hồ sơ — OCR cả',
     'bản thừa thì bỏ khỏi thư mục hồ sơ'),
)
TRANG_THAI_FILE = {'bo_qua': 'bỏ qua', 'loi': 'lỗi'}


def gom_canh_bao(muc, toi_da=VI_DU_TOI_DA):
    """Cảnh báo từng file → dòng log gom theo loại (LOAI_CANH_BAO): '<biểu tượng> <số> <mô tả>: <tối đa toi_da ví dụ> (+N) — <cách xử
    lý>'. muc: [(tên file, câu)] hoặc [(tên file, câu, trạng thái 'bo_qua' | 'loi')] (mục manifest không hợp lệ: câu là lý do). Cùng
    một cặp / nhóm file (cảnh báo gắn vào mỗi file của nhóm) chỉ đếm một lần. Câu không thuộc loại nào: gom theo đúng câu đó."""
    nhom = {}                                       # khóa loại → {khóa mục: ví dụ}
    khac = {}                                       # câu lạ → [tên file]
    for m in muc:
        ten, cau, tt = (*m, '')[:3]
        for khoa, mau, *_ in LOAI_CANH_BAO:
            g = mau.search(cau)
            if not g:
                continue
            if khoa == 'cung_ma':
                k, vd = (g['ma'], g['loai']), f'{g["ma"]} ({g["loai"]})'
            elif khoa in ('trung_khac_ma', 'trung_nd'):
                try:
                    ds = sorted({ten, *ast.literal_eval(g['ds'])})
                except (ValueError, SyntaxError):
                    ds = [ten]
                k, vd = tuple(ds), ' = '.join(ds)
            else:
                k, vd = ten, ten
            nhom.setdefault(khoa, {}).setdefault(k, vd)
            break
        else:
            nhan = f'file {TRANG_THAI_FILE[tt]} — {cau}' if tt in TRANG_THAI_FILE else f'file — {cau}'
            khac.setdefault(nhan, {})[ten] = ten
    out = []
    for khoa, _, bt, mo_ta, cach in LOAI_CANH_BAO:
        if khoa in nhom:
            vd = list(nhom[khoa].values())
            out.append(f'   {bt} {len(vd)} {mo_ta}: {_vi_du(vd, toi_da)}' + (f' — {cach}' if cach else ''))
    for nhan, ds in khac.items():
        out.append(f'   ⚠ {len(ds)} {nhan}: {_vi_du(ds, toi_da)}')
    return out


def muc_tiep_nhan(entries):
    """Mục manifest không hợp lệ hay có cảnh báo → [(tên, câu, trạng thái)] cho gom_canh_bao (bản đầy đủ: sheet "File bỏ qua - cảnh báo"
    của bảng rà soát, dựng từ manifest)."""
    return ([(e.ten_file, e.ly_do, e.trang_thai) for e in entries if e.trang_thai != 'ok']
            + [(e.ten_file, w) for e in entries for w in e.canh_bao])


def ghi_canh_bao_chi_tiet(td, muc, tieu_de):
    """Bản đầy đủ của cảnh báo không có trong manifest (sắp xếp nguồn, file bỏ qua ở [0]) → dot/<phiên>/log/canh_bao_tiep_nhan_<giờ>.txt
    (UTF-8 có BOM — mở bằng Notepad; bộ chạy kho đẩy cùng phiên). → đường dẫn hiển thị 'dot/<phiên>/log/<tên>'."""
    p = td['LOG'] / f'canh_bao_tiep_nhan_{datetime.now():%Y%m%d_%H%M%S}.txt'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f'{tieu_de} — {datetime.now():%d/%m/%Y %H:%M}\n' + ''.join(f'{m[0]}: {m[1]}\n' for m in muc), encoding='utf-8-sig')
    return f'dot/{td["DOT"].name}/log/{p.name}'


def process_ho_so(ma, docs, ho_so_dir, out_dir, skip_ocr, engine='tesseract', id_dau=1, theo_don_vi=False):
    """OCR và đối chiếu một hồ sơ; <Mã>.json ghi vào ho_so/<Mã>/ (cạnh bản sao PDF), ảnh trang dựng ở thư mục tạm rồi xóa (JSON
    'image' chỉ còn tên file ảnh). Trả về (rows, số vấn đề, thống kê trang). Hàm độc lập để chạy được trong tiến trình con (--workers);
    không chạy RapidOCR — tọa độ ô tính sau ở tiến trình chính (_tinh_khung).
    id_dau: số của ID dòng đầu ('<Mã>#<id_dau>') — hồ sơ OCR lại vào cùng phiên theo đơn vị đánh số tiếp sau dòng của lần trước (JSON
    ghi 'id_dau' khi khác 1); theo_don_vi: lời khuyên của _loi_note."""
    ho_so = {'ma_ho_so': ma, 'documents': [], 'people': [], 'certificate': None, 'rows': [], 'issues': []}
    if id_dau != 1:
        ho_so['id_dau'] = id_dau
    stats = {'trang_ok': 0, 'trang_loi': 0, 'trang_thieu_engine': 0, 'trang_text_layer': 0, 'trang_llm': 0, 'trang_tesseract': 0,
             'trang_het_han_muc': 0, 'trang_chua_ocr': 0, 'giay': 0.0}
    t_start = time.time()
    gt_cards, gt_pages_n = [], 0
    cert = None
    pages_dir = ingest.thu_muc_ho_so_ket_qua(out_dir, ma)
    pages_dir.mkdir(parents=True, exist_ok=True)
    loi_trang = []                            # lỗi của trang chưa OCR (status 'loi') → một dòng ✗ cho cả hồ sơ (dong_loi_ho_so)
    if not skip_ocr:                          # tổng số trang cho dòng "đang đọc… x/y trang" của khung log (ui/core/logview.py)
        print(f'   · {ma}: {sum(e.so_trang or 0 for e in docs["GCN"] + docs["GT"])} trang cần đọc '
              f'({len(docs["GCN"])} file GCN, {len(docs["GT"])} file GT)', flush=True)
    # ảnh trang chỉ để OCR, xóa khi xong hồ sơ; ignore_cleanup_errors: Windows (diệt virus, lập chỉ mục) giữ một PNG đúng lúc dọn thì
    # không được ném PermissionError làm hồ sơ bị ghi "lỗi khi OCR" và mất văn bản LLM đã trả tiền (11/11/2026; như excel_io.load_values)
    with tempfile.TemporaryDirectory(prefix='gtdd_anh_', ignore_cleanup_errors=True) as tam:
        for loai, e in [(loai, e) for loai in ('GCN', 'GT') for e in docs[loai]]:
            pdf = ho_so_dir / e.duong_dan
            if skip_ocr:
                rendered = extract.render_pdf(pdf, tam)
                pages = [extract.PageRead(file=e.ten_file, page=p, image=img, width=w, height=h,
                                          status='thieu_engine', engine='none', error='bỏ qua OCR theo tham số')
                         for p, img, w, h in rendered]
            elif loai == 'GCN':
                pages = extract.read_pdf(pdf, tam, lang=config.TESSERACT_LANG_GCN, alt_lang=config.TESSERACT_LANG_GCN_ALT, engine=engine)
            else:
                pages = extract.read_pdf(pdf, tam, lang=config.TESSERACT_LANG_GT, engine=engine)
            for pr in pages:
                stats['trang_ok' if pr.status == 'ok' else 'trang_thieu_engine' if pr.status == 'thieu_engine' else 'trang_loi'] += 1
                if pr.status == 'ok' and pr.engine != 'text-layer':
                    stats['trang_tesseract' if pr.engine.startswith('tesseract') else 'trang_llm'] += 1
                if pr.engine == 'text-layer':
                    stats['trang_text_layer'] += 1
                if llm_ocr.is_quota_error(pr.error):
                    stats['trang_het_han_muc'] += 1
                if pr.status == 'loi':
                    stats['trang_chua_ocr'] += 1
                    loi_trang.append(pr.error or '')
            ho_so['documents'].append({
                'file': e.ten_file, 'loai': loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten,
                'pages': [{'page': p.page, 'image': Path(p.image).name if p.image else '', 'engine': p.engine, 'status': p.status,
                           'rotation': p.rotation, 'mean_conf': p.mean_conf, 'error': p.error, 'text': p.text,
                           'text_alt': p.alt.text if getattr(p, 'alt', None) else None,
                           'text_focus': getattr(p, 'text_focus', '') or None}
                          for p in pages],
            })
            if loai == 'GT':
                gt_pages_n += len(pages)
                for pr in pages:
                    gt_cards += extract.parse_gt_page(pr)
            else:
                c = extract.parse_gcn_pages(pages, ma)
                if cert is None:
                    cert = c
                else:   # nhiều file GCN cùng mã: gộp ứng viên, cảnh báo
                    for k in ('so_phat_hanh', 'so_vao_so', 'ngay_cap', 'chu', 'thua', 'dia_chi_thua', 'muc_dich',
                              'thoi_han', 'nguon_goc', 'bien_dong', 'trang', 'issues'):
                        cert[k] += c[k]
                    cert['issues'].append(f'Nhiều file GCN cùng mã ({e.ten_file}): đã gộp ứng viên, kiểm tra lại')
    if loi_trang:                             # cha (ocr_cac_ho_so) lấy ra trước khi cộng thống kê: cảnh báo dồn dập, câu tổng kết
        print(dong_loi_ho_so(ma, loi_trang, sum(len(d['pages']) for d in ho_so['documents'])), flush=True)
        stats['nguyen_nhan'] = dict(Counter(llm_ocr.nguyen_nhan(x) for x in loi_trang))
    persons, orphans = extract.merge_cards(gt_cards)
    ho_so['people'] = persons
    ho_so['gt_orphans'] = orphans
    ho_so['certificate'] = cert
    files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': gt_pages_n}
    rows, issues = validate.build_rows(ma, persons, orphans, cert, files)
    for n, r in enumerate(rows, id_dau):
        r['_id'] = f'{ma}#{n}'
        r['_phan_loai'] = validate.classify(r)
        r['_so_trang'] = f"{len(cert['trang']) if cert else 0} / {gt_pages_n}"
    _loi_note(ho_so['documents'], rows, issues, theo_don_vi)
    stats['giay'] = round(time.time() - t_start, 1)
    ho_so['rows'] = rows
    ho_so['issues'] = issues
    ghi_json(pages_dir / f'{safe_stem(ma)}.json', review.sach_sau(extract.to_jsonable(ho_so)))   # bỏ ký tự điều khiển ngay từ nguồn
    return rows, len(issues), stats


def _tinh_khung(ma, docs, ho_so_dir, out_dir):
    """Tọa độ ô (toa_do.tinh_json: khung dòng RapidOCR + hộp từng ô) cho JSON hồ sơ process_ho_so vừa ghi, ảnh dựng lại từ đúng các PDF
    vừa OCR. Chạy ở tiến trình CHÍNH — một RapidOCR cho cả lượt (GPU nếu có), không phải mỗi tiến trình con một bản (10/11/2026:
    --workers 16 = 16 model × 8 luồng onnxruntime, CPU 95 %). → số trang đã tính; lỗi → 0, hồ sơ giữ dải ước lượng."""
    try:
        pdf = {e.ten_file: Path(ho_so_dir) / e.duong_dan for loai in ('GCN', 'GT') for e in docs[loai]}
        return toa_do.tinh_json(ingest.thu_muc_ho_so_ket_qua(out_dir, ma) / f'{safe_stem(ma)}.json', pdf_cua=pdf)
    except Exception as e:  # noqa: BLE001 — tọa độ chỉ là tiện ích xem ảnh, không làm hồ sơ lỗi
        print(f'   · {ma}: không tính được tọa độ ô ({type(e).__name__})', flush=True)
        return 0


def _khong_co_anh(*_):
    raise FileNotFoundError('ảnh trang tạm đã xóa')


def toa_do_phien(batch_dir, workers=1, llm=False):
    """--toa-do: tính khung dòng + hộp ô (toa_do.tinh_json) cho mọi JSON hồ sơ của phiên còn thiếu, song song min(workers,
    toa_do.tien_trinh_toi_da()) tiến trình (mỗi tiến trình một model; GPU: config.RAPIDOCR_GPU_TIEN_TRINH; CPU: các tiến trình chia nhau
    toa_do.luong_toi_da() luồng onnxruntime — 8 tiến trình × 1 luồng đo 08/11/2026 không nhanh hơn 1 tiến trình đủ luồng), không gọi
    LLM. llm=True (--toa-do-llm): hỏi model OCR hộp từng ô (toa_do.tinh_json_llm), `workers` hồ sơ cùng lúc × LLM_PAGE_WORKERS
    trang mỗi hồ sơ (luồng, chờ mạng). → (số hồ sơ đã tính, số bỏ qua vì đủ, {mã: lỗi})."""
    if llm:
        if not llm_ocr.available_providers():
            raise SystemExit('✗ --toa-do-llm cần khóa model OCR (NINE_ROUTER_API_KEY / .secrets/khoa_api.env) — như OCR Bước 4')
    elif not toa_do.co_rapidocr():
        raise SystemExit('✗ --toa-do cần thư viện rapidocr + onnxruntime (pip install rapidocr onnxruntime) — chưa cài trên máy này')
    js = ingest.tim_json_ho_so(batch_dir)
    trang_ss = max(1, int(getattr(config, 'LLM_PAGE_WORKERS', 4)))
    k = workers if llm else max(1, min(workers, toa_do.tien_trinh_toi_da()))   # GPU: ít tiến trình (~1 GB bộ nhớ GPU mỗi tiến trình)
    may = f'GPU ({toa_do.loai_gpu()})' if toa_do.co_gpu() else f'CPU tối đa {toa_do.luong_toi_da()} luồng'
    print(f'\n[1] Tính tọa độ ô trên ảnh cho {len(js)} hồ sơ đã OCR của {batch_dir}'
          + (f' — hỏi model OCR, {workers} hồ sơ × {trang_ss} trang cùng lúc (ảnh gửi ra ngoài máy như OCR)' if llm else
             f' (RapidOCR trên {may}' + (f', {k} tiến trình song song' if k > 1 else '') + ') — không gọi LLM'))
    t0, da, bo, loi = time.time(), 0, 0, {}

    def _xong(p, n):
        nonlocal da, bo
        if da + bo == 0 and toa_do.may_doc():
            print(f'   · RapidOCR đang chạy {toa_do.may_doc()}', flush=True)        # máy đọc THẬT sau trang đầu (lùi CPU thì có ⚠ phía trên)
        if n:
            da += 1
            print(f'   • [{da + bo + len(loi)}/{len(js)}] {p.parent.name}: {n} trang  ({(time.time() - t0) / 60:.1f} phút)', flush=True)
        else:
            bo += 1
    if llm:                                   # chờ mạng: luồng, mỗi hồ sơ một luồng, trong đó trang_ss trang cùng lúc
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futs = {pool.submit(toa_do.tinh_json_llm, p, None, trang_ss): p for p in js}
            for f in as_completed(futs):
                try:
                    _xong(futs[f], f.result())
                except Exception as e:  # noqa: BLE001
                    loi[futs[f].parent.name] = f'{type(e).__name__}: {e}'
    elif k <= 1:
        for p in js:
            try:
                _xong(p, toa_do.tinh_json(p))
            except Exception as e:  # noqa: BLE001
                loi[p.parent.name] = f'{type(e).__name__}: {e}'
    else:
        luong = max(1, toa_do.luong_toi_da() // k)     # k tiến trình chia nhau luong_toi_da() luồng onnxruntime (1 luồng/tiến trình chậm gấp 5)
        with ProcessPoolExecutor(max_workers=k) as pool:
            futs = {pool.submit(toa_do.tinh_json, p, luong): p for p in js}
            for f in as_completed(futs):
                try:
                    _xong(futs[f], f.result())
                except Exception as e:  # noqa: BLE001
                    loi[futs[f].parent.name] = f'{type(e).__name__}: {e}'
    for ma, e in loi.items():
        print(f'   ✗ {ma}: {e}', flush=True)
    print(f'✅ Tọa độ ô: {da} hồ sơ đã tính, {bo} hồ sơ đã có sẵn, {len(loi)} lỗi — {(time.time() - t0) / 60:.1f} phút')
    return da, bo, loi


def _loi_note(documents, rows, issues, theo_don_vi=False):
    """Trang không OCR được (hết hạn mức, hết giờ, lỗi nhà cung cấp) → ghi vào vấn đề hồ sơ và mọi dòng rà soát, phân loại
    "Chưa OCR xong" để người kiểm thấy ngay (Tesseract đang tắt, không có dự phòng). Cách làm lại: phiên theo ngày — chạy lại hồ sơ với
    mã phiên mới; theo_don_vi (phiên ocr_<đơn vị>) — bấm OCR mới lần nữa, hồ sơ chưa OCR xong được OCR lại vào cùng phiên (RV-4)."""
    bad = [(d['file'], p['page'], p.get('error') or '') for d in documents for p in d['pages'] if p.get('status') != 'ok']
    if not bad:
        return
    quota = [f'{f} trang {n}' for f, n, e in bad if llm_ocr.is_quota_error(e)]
    other = [f'{f} trang {n} ({e[:60]})' for f, n, e in bad if not llm_ocr.is_quota_error(e)]
    cach = ('bấm OCR mới lần nữa' + (' khi hạn mức mở lại' if quota else '') + ' — cả hồ sơ được OCR lại vào phiên này, dòng này (còn '
            'Chưa kiểm) tự đặt Loại bỏ' if theo_don_vi else 'chạy lại hồ sơ này với mã phiên mới')
    msg = 'CHƯA OCR XONG: ' + ('9router hết hạn mức ở ' + ', '.join(quota) + '; ' if quota else '') \
          + ('không đọc được ' + ', '.join(other) + '; ' if other else '') + cach
    issues.append(msg)
    for r in rows:
        r['_issues'].append(msg)
        r['_phan_loai'] = 'Chưa OCR xong'


def process_ho_so_star(job):
    return process_ho_so(*job)


CHE_DO = ('tat-ca', 'tiep-nhan', 'ocr', 'tong-hop')
LOAI_HO_SO = ('gcn', 'ddk')                      # --loai: hồ sơ GCN + GT (mặc định) / đơn ĐKĐĐ chưa có GCN + CCCD (ocr_don_dkdd)


def chon_engine(engine, env, kiem_mang=True):
    """Kiểm engine OCR của máy này (--engine) và in tình trạng; llm mà không có khóa hoặc (kiem_mang) không gọi được model
    (llm_ocr.kiem_ket_noi — máy không chạy 9router) thì lùi về Tesseract nếu đang bật, không thì dừng TRƯỚC khi nhận hồ sơ nào.
    Kết nối được thì gửi một yêu cầu thử chỉ chữ (llm_ocr.thu_model): bị từ chối vì tài khoản 9router / khóa / hạn mức → dừng như trên
    với cách xử lý đúng nguyên nhân; quá tải / mạng lúc thử chỉ ⚠. → engine dùng (cũng ghi vào env['ocr_engine'])."""
    tess_on = getattr(config, 'TESSERACT_ENABLED', False)
    print('   Tesseract: ' + (f'{env["tesseract"] or "CHƯA CÀI"}; tessdata vie: {"có" if env["tessdata"] else "THIẾU"}' if tess_on
                             else 'đang tắt (config.TESSERACT_ENABLED = False) — không dự phòng, trang lỗi ghi "chưa OCR"'))
    if engine == 'tesseract' and not tess_on:
        raise SystemExit('✗ --engine tesseract: Tesseract đang tắt (config.TESSERACT_ENABLED = False); dùng --engine llm')
    if engine == 'llm':
        provs = llm_ocr.available_providers()
        loi = None if provs else 'không có khóa NINE_ROUTER_API_KEY (setx hoặc .secrets/khoa_api.env)'
        if provs and kiem_mang:
            ok, ly_do = llm_ocr.kiem_ket_noi(provs)
            loi = None if ok else f'máy này không gọi được model OCR ({ly_do})'
        thu = ''
        if loi is None and kiem_mang:             # GET /models đạt cả khi tài khoản phía sau combo mất đăng nhập: thử một yêu cầu nhỏ
            ok, loai, ly_do = llm_ocr.thu_model(provs)
            if not ok and loai in llm_ocr.LOI_DUNG_SOM and not tess_on:
                cach = {'tai_khoan_9router': 'Đăng nhập lại tài khoản đó trong dashboard 9router (http://localhost:20128/dashboard)',
                        'khong_duoc_phep': 'Kiểm khóa NINE_ROUTER_API_KEY (setx hoặc .secrets/khoa_api.env) khớp khóa trong dashboard 9router',
                        'het_han_muc': 'Kiểm Quota Tracker trong dashboard 9router (http://localhost:20128/dashboard), đợi hạn mức mở lại '
                                       'hoặc thêm model vào combo'}[loai]
                raise SystemExit(f'✗ Model OCR chưa dùng được — yêu cầu thử (chỉ chữ, không gửi ảnh) bị từ chối: {ly_do}. {cach}, rồi bấm '
                                 'OCR mới lần nữa. Chưa tiếp nhận / OCR hồ sơ nào, phiên giữ nguyên')
            if not ok and loai in llm_ocr.LOI_DUNG_SOM:
                loi = f'yêu cầu thử tới model OCR bị từ chối ({ly_do})'
            elif not ok:                          # quá tải / mạng chập chờn lúc thử: vẫn chạy, trang lỗi ghi "Chưa OCR xong"
                print(f'   ⚠ Yêu cầu thử tới model OCR chưa được trả lời ({ly_do}) — vẫn chạy; nếu trang lỗi dồn dập log sẽ báo')
            else:
                thu = '; yêu cầu thử: đạt'
        if loi is None and not kiem_mang:         # --skip-ocr: không trang nào được gửi đi, cũng chưa kiểm 9router
            print('   OCR bằng LLM: ' + ', '.join(f"{p['name']} ({p['model']} @ {p['base_url']})" for p in provs)
                  + ' — --skip-ocr: không OCR, không gửi ảnh ra ngoài (chỉ lập manifest + ảnh trang), chưa kiểm kết nối 9router')
        elif loi is None:
            print('   OCR bằng LLM: ' + ', '.join(f"{p['name']} ({p['model']} @ {p['base_url']})" for p in provs)
                  + f' — ảnh giấy tờ được gửi ra ngoài máy; chờ tối đa {config.LLM_TIMEOUT:g} s/yêu cầu, dò hướng trang: {config.ROTATE_DETECT}'
                  + (', đọc lại dòng viết tay' if config.LLM_DOC_LAI_VIET_TAY else '') + thu)
        elif tess_on:
            print(f'   ⚠ --engine llm nhưng {loi} → dùng Tesseract cục bộ')
            engine = 'tesseract'
        else:
            raise SystemExit(f'✗ --engine llm nhưng {loi}; Tesseract đang tắt. OCR chỉ chạy ở máy có 9router — chạy "OCR mới" / '
                             '"Tham gia" ở máy đó; máy này vẫn chạy được Tiếp nhận, Tổng hợp, Chỉ tạo lại bảng rà soát và rà soát')
    env['ocr_engine'] = engine
    if engine == 'tesseract' and (not env['tesseract'] or not env['tessdata']):
        print('   ⚠ Thiếu engine OCR: trang scan sẽ được ghi trạng thái "thieu_engine", không coi là đã đọc')
    return engine


def _in_tong_hop(kq):
    """Dòng tổng kết sau khi tổng hợp phiên nhiều máy (kq của kho/dieu_phoi.tong_hop)."""
    tk, thieu = kq['tong_ket'], kq['thieu']
    print('\n' + '=' * 80)
    print('✅ ĐÃ TỔNG HỢP PHIÊN NHIỀU MÁY' + (f' — CÒN {len(thieu)} HỒ SƠ CHƯA OCR' if thieu else '')
          + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'   Hồ sơ xong {kq["xong"]}/{kq["ho_so"]}: ' + ', '.join(f'{m} {n}' for m, n in kq['theo_may'].items())
          + f'; thêm {kq["dong_them"]} dòng còn thiếu vào bảng rà soát')
    if thieu:
        print(f'   ⚠ Chưa OCR: {", ".join(thieu[:10])}{"…" if len(thieu) > 10 else ""}')
    if kq['mo_coi']:
        print(f'   ⚠ {len(kq["mo_coi"])} kết quả dở không máy nào nhận (máy treo trước khi ghi dấu) đã dời vào _xung_dot/')
    if kq['trung_id']:
        print(f'   ⚠ Bảng rà soát có ID dòng trùng ({", ".join(kq["trung_id"][:5])}) — xóa bớt dòng trùng trên Sheet')
    print(f'   Trang OK {tk["trang_ok"]} (LLM {tk["trang_llm"]}, Tesseract {tk["trang_tesseract"]}, text layer {tk["trang_text_layer"]}), '
          f'lỗi {tk["trang_loi"]}, thiếu engine {tk["trang_thieu_engine"]}' + (f'; CHƯA OCR {tk["trang_chua_ocr"]} trang' if tk['trang_chua_ocr'] else ''))
    print(f'   Dòng người–thửa: {tk["dong_sau_tach"]}; đủ C/D/I/J: {tk["du_CDIJ"]}; cần bổ sung: {tk["can_bo_sung"]}; '
          f'có vấn đề phải kiểm: {tk["dong_co_van_de"]}')
    print('=' * 80)


def tong_hop_tren_kho(dot, cho_phep_thieu=False):
    """--che-do tong-hop (bộ chạy giữ khóa phiên OCR): bảng rà soát đủ dòng, tong_ket.json — kho/dieu_phoi.tong_hop."""
    import kho
    from kho import dieu_phoi
    from kho.loi import KhoLoi
    print(f'\n[3] Tổng hợp phiên {dot} trên kho', flush=True)
    try:
        k, b = kho.mo_kho_bang()
        kq = dieu_phoi.tong_hop(k, b, dieu_phoi.Phien(config.DIA_BAN, dot), functools.partial(tong_ket, dot), cho_phep_thieu)
    except KhoLoi as e:
        raise SystemExit(f'✗ {e}') from None
    _in_tong_hop(kq)


def nhan_viec_tren_kho(dot, out_dir, engine, skip_ocr, workers, tham_gia):
    """--che-do ocr / --tham-gia: nhận từng hồ sơ chưa có dấu hoàn tất trên kho, OCR trên máy này (workers hồ sơ cùng lúc, mỗi hồ sơ
    một tiến trình như --workers của tat-ca), đẩy kết quả + thêm dòng bảng rà soát (kho/dieu_phoi). --tham-gia: chờ tới khi mọi hồ
    sơ xong rồi tổng hợp nếu chưa máy nào tổng hợp. → số hồ sơ lỗi trên máy này."""
    import kho
    from kho import dieu_phoi, khoa
    from kho.loi import KhoDangGiu, KhoLoi
    ph = dieu_phoi.Phien(config.DIA_BAN, dot)
    try:
        k, b = kho.mo_kho_bang()
        _, _, groups = dieu_phoi.doc_manifest(k, ph)
        print(f'\n[2] Nhận việc OCR phiên {dot} trên kho: {len(groups)} hồ sơ, đã xong {len(dieu_phoi.cac_dau(k, ph, groups))}; '
              f'máy {k.ai.may} ({k.ai.email})' + (f', {workers} hồ sơ cùng lúc' if workers > 1 else ''), flush=True)
        ket_noi = [(k, b)] + [kho.mo_kho_bang() for _ in range(workers - 1)]     # mỗi luồng một phiên HTTP
        out_dir.mkdir(parents=True, exist_ok=True)
        t0 = datetime.now()
        co_khung = not skip_ocr and toa_do.co_rapidocr()
        with (ProcessPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()) as pool:
            def ocr(ma):
                job = (ma, groups[ma], out_dir / 'ho_so', out_dir, skip_ocr, engine)
                kq = pool.submit(process_ho_so_star, job).result() if pool else process_ho_so(*job)
                if co_khung:                  # tọa độ ô ở tiến trình chính (một RapidOCR, các luồng nhận việc lần lượt dùng) trước khi đẩy lên kho
                    _tinh_khung(ma, groups[ma], out_dir / 'ho_so', out_dir)
                return kq
            dem = dieu_phoi.vong_nhan_viec(ket_noi, ph, groups, ocr, out_dir, cho_xong=tham_gia, them_tk={'engine': engine})
        con = sorted(set(groups) - set(dieu_phoi.cac_dau(k, ph, groups)))
        print(f'   ⏱ Máy này xong {dem["xong"]} hồ sơ trong {(datetime.now() - t0).total_seconds() / 60:.1f} phút'
              + (f'; {dem["thua"]} hồ sơ máy khác xong trước' if dem['thua'] else '')
              + (f'; ✗ {dem["loi"]} hồ sơ lỗi (dòng ✗ ở trên — máy khác hoặc lần chạy sau làm lại)' if dem['loi'] else ''), flush=True)
        if con:
            print(f'   Còn {len(con)}/{len(groups)} hồ sơ chưa xong (máy khác đang làm hoặc lỗi): {", ".join(con[:8])}'
                  + ('…' if len(con) > 8 else '') + '\n   Bước tiếp: khi mọi hồ sơ xong, Bước 4 --che-do tong-hop '
                  '(hoặc máy --tham-gia xong cuối tự tổng hợp)')
        elif not tham_gia:
            print('   Mọi hồ sơ đã OCR xong — bước tiếp: Bước 4 --che-do tong-hop')
        else:
            p = f'{ph.goc}/tong_ket.json'
            cu = json.loads(k.doc_bytes(p)) if k.thong_tin(p) is not None else {}
            if 'nhieu_may' in cu and not cu['nhieu_may'].get('thieu'):
                print('   Mọi hồ sơ đã OCR xong; phiên đã được tổng hợp (tong_ket.json trên kho)')
            else:
                try:
                    with khoa.GiuKhoa(k, ph.khoa_phien):
                        print(f'\n[3] Mọi hồ sơ đã OCR xong — máy {k.ai.may} tổng hợp phiên', flush=True)
                        _in_tong_hop(dieu_phoi.tong_hop(k, b, ph, functools.partial(tong_ket, dot)))
                except KhoDangGiu:
                    print('   Mọi hồ sơ đã OCR xong; máy khác đang tổng hợp phiên')
    except KhoLoi as e:
        raise SystemExit(f'✗ {e}') from None
    return dem['loi']


def main():
    parser = argparse.ArgumentParser(description='Bước 4: tiếp nhận ZIP/thư mục, OCR, đối chiếu')
    parser.add_argument('--source', default=None,
                        help='File .zip hoặc thư mục chứa PDF (bắt buộc trừ khi --chi-tao-ra-soat / --don-vi; với --don-vi mặc định là '
                             'dau_vao/ho_so_quet/<tên đơn vị>/)')
    parser.add_argument('--dot', '--phien', '--batch-id', '--run-id', dest='dot', default=None,
                        help='Mã phiên, ví dụ phien01_2026-10-21 (dùng chung Bước 1–5); bắt buộc trừ khi có --don-vi (mặc định ocr_<tên đơn vị>)')
    parser.add_argument('--don-vi', default=None, metavar='TÊN',
                        help='OCR theo đơn vị (tổ dân phố / xóm, hoặc tên phường/xã khi làm cả xã): phiên dot/ocr_<tên dạng mã>, nguồn '
                             'dau_vao/ho_so_quet/<tên>/; CHỈ OCR hồ sơ chưa có kết quả ở phiên này hay phiên cũ nào của địa bàn, và OCR lại '
                             'hồ sơ chưa OCR xong (còn trang lỗi — hết hạn mức…) ở phiên này; nối dòng vào bảng rà soát đang có (giữ chỉnh '
                             'sửa); --ghi-de = OCR lại mọi hồ sơ của đơn vị. Phiên đã là của đơn vị khác cùng mã (tên chỉ khác dấu / ký tự) '
                             'thì dừng, không OCR')
    parser.add_argument('--loai', choices=LOAI_HO_SO, default='gcn',
                        help='gcn = hồ sơ GCN + GT (mặc định). ddk = đơn đăng ký đất đai chưa có GCN + CCCD (cần --don-vi; nguồn '
                             'dau_vao/bieu_mau_da_ky/<đơn vị>/, mỗi hồ sơ một thư mục con; phiên ddk_<đơn vị>; mã hồ sơ CHUACOGIAY_'
                             '<mã xã>_<tờ>_<thửa> đặt theo tờ / thửa đọc trên đơn; chỉ trên máy)')
    parser.add_argument('--ghi-de', action='store_true',
                        help='Chuyển kết quả OCR cũ của phiên (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, danh_gia/, log/) vào '
                             'dot/<mã>/_cu_<thời gian>/ rồi chạy lại; không xóa gì, không đụng phan_loai/ (Bước 1) và bieu_mau/ (Bước 3). '
                             'Với --don-vi: "Ép chạy lại" — OCR lại mọi hồ sơ của đơn vị')
    parser.add_argument('--khong-sap-xep', action='store_true',
                        help='Không di chuyển PDF rời trong thư mục nguồn vào <Mã>/ trước khi sao chép (mặc định có sắp xếp; '
                             'ảnh chụp trong <Mã>/ vẫn được ghép thành PDF khi chạy --don-vi trên máy)')
    parser.add_argument('--ke-ca-da-lam', action='store_true',
                        help='Với --don-vi: OCR cả hồ sơ có mã trong danh sách đã làm của địa bàn (Biểu 1 khai ở dia_ban.json "da_lam" — '
                             'mặc định những hồ sơ này không OCR, log "• N hồ sơ đã có trong <file> (đã làm) — không OCR")')
    parser.add_argument('--ocr-lai', nargs='+', metavar='MÃ', default=None,
                        help='Với --don-vi (hồ sơ GCN): OCR lại các hồ sơ này (đã OCR ở chính phiên ocr_<đơn vị>) như hồ sơ chưa OCR xong — '
                             'kết quả cũ của chúng dời vào _cu_<giờ>/, dòng cũ chưa ai rà soát đặt Loại bỏ, dòng đã rà soát giữ nguyên; '
                             'các hồ sơ khác không đụng (thay cho Ép chạy lại cả đơn vị khi chỉ vài hồ sơ đọc sai / có PDF mới)')
    config.them_tham_so_dia_ban(parser)
    parser.add_argument('--skip-ocr', action='store_true', help='Chỉ lập manifest và render trang')
    parser.add_argument('--engine', choices=['llm', 'tesseract'], default=config.OCR_ENGINE,
                        help='llm = qua 9router (config.LLM_PROVIDERS; Tesseract đang tắt, không có đường lùi); '
                             'tesseract = chỉ cục bộ, chỉ khi bật config.TESSERACT_ENABLED')
    parser.add_argument('--workers', type=int, default=1,
                        help='Số hồ sơ OCR song song (mỗi hồ sơ một việc; mặc định 1 khi chạy tay, giao diện mặc định = số nhân CPU); '
                             '9router báo 429 thì giảm')
    parser.add_argument('--chi-tao-ra-soat', action='store_true',
                        help='Không OCR lại; tạo lại ra_soat.xlsx từ JSON của batch đã có (không ghi đè bảng cũ)')
    parser.add_argument('--phan-tich-lai', action='store_true',
                        help='Không OCR lại; phân tích lại từ văn bản đã OCR trong JSON (sau khi sửa quy tắc), ghi lại ho_so/*.json và bảng rà soát mới')
    parser.add_argument('--toa-do', action='store_true',
                        help='Không OCR lại; tính tọa độ ô trên ảnh (khung dòng RapidOCR, ocr/toa_do.py) cho mọi hồ sơ đã OCR của phiên còn thiếu, '
                             'ghi vào ho_so/<Mã>/<Mã>.json — song song tối đa --workers tiến trình (GPU: config.RAPIDOCR_GPU_TIEN_TRINH; CPU: '
                             'chung nửa số luồng CPU), không gọi LLM; cần pip install rapidocr onnxruntime (GPU: onnxruntime-directml)')
    parser.add_argument('--toa-do-llm', action='store_true',
                        help='Như --toa-do nhưng hỏi model OCR (combo 9router) hộp của từng ô theo giá trị đã có — một yêu cầu mỗi trang, --workers hồ sơ '
                             'cùng lúc, tốn hạn mức, ảnh rời máy như OCR; nhanh hơn RapidOCR trên máy yếu, đúng trên GCN mẫu mới + thẻ')
    parser.add_argument('--che-do', choices=CHE_DO, default='tat-ca',
                        help='tat-ca = một máy làm hết (mặc định). Nhiều máy cùng phiên trên kho Drive (qua chay_tren_kho.py): '
                             'tiep-nhan = một máy tiếp nhận PDF lên kho + khung bảng rà soát; ocr = mỗi máy nhận từng hồ sơ chưa máy nào '
                             'xong; tong-hop = bảng rà soát đủ dòng + tong_ket.json')
    parser.add_argument('--tham-gia', action='store_true',
                        help='= --che-do ocr, chờ tới khi mọi hồ sơ xong (nhận lại hồ sơ của máy treo), máy xong cuối tự tổng hợp')
    parser.add_argument('--cho-phep-thieu', action='store_true',
                        help='Với --che-do tong-hop: tổng hợp cả khi còn hồ sơ chưa OCR (tong_ket.json ghi rõ phần thiếu)')
    args = parser.parse_args()
    if args.don_vi is not None:
        if config.loi_don_vi(args.don_vi):
            raise SystemExit(f'✗ --don-vi: {config.loi_don_vi(args.don_vi)}')
        args.don_vi = config.ten_don_vi(args.don_vi)
        args.dot = args.dot or (config.phien_ddk_cua(args.don_vi) if args.loai == 'ddk' else config.phien_ocr_cua(args.don_vi))
    elif args.loai == 'ddk':
        parser.error('--loai ddk cần --don-vi <tên thôn> (nguồn dau_vao/bieu_mau_da_ky/<thôn>/)')
    elif not args.dot:
        parser.error('cần --dot <mã phiên> hoặc --don-vi <tên đơn vị>')
    if args.ocr_lai and (args.don_vi is None or args.loai == 'ddk' or args.ghi_de):
        parser.error('--ocr-lai chỉ đi với --don-vi (hồ sơ GCN), không cùng --ghi-de (Ép chạy lại đã OCR lại mọi hồ sơ)')
    config.ap_dung_dia_ban(args)
    td = config.thu_muc_dot(args.dot)
    # quy đổi tờ GCN → BĐĐC theo xã cũ mặc định của thôn (06/11/2026): --don-vi, hoặc đơn vị ghi trong manifest của phiên
    validate.dat_don_vi(args.don_vi or (_doc_json(td['DOT'] / 'manifest.json') or {}).get('don_vi'))
    che_do = 'ocr' if args.tham_gia else args.che_do

    print('=' * 80)
    print(('BƯỚC 4: OCR ĐƠN ĐĂNG KÝ ĐẤT ĐAI CHƯA CÓ GCN + CCCD' if args.loai == 'ddk' else 'BƯỚC 4: TIẾP NHẬN VÀ OCR HỒ SƠ QUÉT')
          + ('' if che_do == 'tat-ca' else f' — NHIỀU MÁY, CHẾ ĐỘ {che_do.upper()}')
          + (f' — ĐƠN VỊ {args.don_vi.upper()}' if args.don_vi else ''))
    print('=' * 80)
    print(f'   Địa bàn: {config.DIA_BAN} — phiên: {args.dot} → {td["DOT"]}')
    config.don_thu_muc_tam_sot()      # ảnh trang / đơn sót trong thư mục tạm của lần bị Dừng giữa chừng (cũ hơn 1 giờ) — 12/11/2026
    if args.don_vi and che_do != 'tat-ca':
        raise SystemExit('✗ --don-vi (OCR theo đơn vị) chỉ chạy một máy: không đi cùng --che-do / --tham-gia')
    if args.tham_gia and args.che_do not in ('tat-ca', 'ocr'):
        raise SystemExit(f'✗ --tham-gia là --che-do ocr, không đi cùng --che-do {args.che_do}')
    if args.cho_phep_thieu and che_do != 'tong-hop':
        raise SystemExit('✗ --cho-phep-thieu chỉ dùng với --che-do tong-hop')
    if che_do != 'tat-ca':
        import kho
        if not kho.tren_kho():
            raise SystemExit(f'✗ --che-do {che_do}: phiên nhiều máy chỉ chạy trên kho Drive (qua scripts/chay_tren_kho.py)')
        if (args.ghi_de and che_do != 'tiep-nhan') or args.chi_tao_ra_soat or args.phan_tich_lai or args.toa_do or args.toa_do_llm:
            raise SystemExit(f'✗ --che-do {che_do} không đi cùng --chi-tao-ra-soat / --phan-tich-lai / --toa-do / --toa-do-llm'
                             + ('' if che_do == 'tiep-nhan' else ' / --ghi-de (chỉ tiep-nhan dọn được kết quả cũ)'))
    if args.toa_do or args.toa_do_llm:
        toa_do_phien(td['DOT'], max(1, args.workers), llm=args.toa_do_llm)
        return
    if args.chi_tao_ra_soat:
        target, n = rebuild_ra_soat(td['DOT'])
        print(f'✅ Đã tạo lại bảng rà soát {n} dòng: {target}')
        return
    if args.phan_tich_lai:
        if (_doc_json(td['DOT'] / 'manifest.json') or {}).get('loai') == don_dkdd.LOAI_HO_SO:   # phiên đơn ĐKĐĐ (06/11/2026)
            target, n, kq = reparse_ddk(td)
            print(f'✅ Đã phân tích lại phiên đơn ĐKĐĐ từ văn bản đã OCR: {n} dòng; bảng rà soát mới: {target}')
            if kq['doi']:
                print(f'   ✓ {len(kq["doi"])} hồ sơ đổi mã (tách lại PDF, đổi tên thư mục nguồn; kết quả cũ ở _cu_phan_tich_lai_<giờ>/): '
                      + _vi_du([f'{a} → {b}' for a, b in kq['doi']], 10))
            if kq['tam']:
                print(f'   ⚠ {len(kq["tam"])} hồ sơ vẫn chưa đọc được tờ / thửa (mã tạm): {_vi_du(kq["tam"], 20)} — ở trang Rà soát điền T/U rồi Lưu')
            if kq['loi']:
                print(f'   ✗ {len(kq["loi"])} hồ sơ không phân tích lại được: ' + '; '.join(f'{k}: {v}' for k, v in kq['loi'].items()))
        else:
            target, n = reparse_batch(td['DOT'])
            print(f'✅ Đã phân tích lại từ văn bản đã OCR: {n} dòng; bảng rà soát mới: {target}')
        m = re.search(r'ra_soat_moi_\d{8}_\d{6}\.xlsx', str(target))
        if m:                                        # rà soát T8-903: bảng cũ không đổi, Bước 5 mặc định vẫn đọc bảng chính
            print(f'   ⚠ Bảng rà soát cũ giữ giá trị máy đọc cũ: Bước 5 chọn bảng {m.group(0)} (giao diện: ô Bảng rà soát; dòng lệnh: '
                  '--ra-soat ' + (f'"{target}"' if isinstance(target, Path) else m.group(0)) + ') — xuất trên bảng cũ thì ô máy đọc '
                  'mới khác bảng bị ghi "Người kiểm sửa" trong DoiChieu')
        return
    if che_do == 'tong-hop':
        tong_hop_tren_kho(args.dot, args.cho_phep_thieu)
        return
    env = ingest.quick_env_check()
    if args.don_vi and args.loai == 'ddk':            # đơn ĐKĐĐ chưa có GCN (05/11/2026)
        ocr_don_dkdd(args, td, env)
        return
    if args.don_vi:                                   # kiểm engine bên trong, chỉ khi có hồ sơ cần OCR
        ocr_theo_don_vi(args, td, env)
        return
    engine = args.engine if che_do == 'tiep-nhan' else chon_engine(args.engine, env, kiem_mang=not args.skip_ocr)   # tiếp nhận không OCR
    if che_do == 'ocr':
        if nhan_viec_tren_kho(args.dot, td['DOT'], engine, args.skip_ocr, max(1, args.workers), args.tham_gia):
            raise SystemExit(1)
        return

    if not args.source:
        raise SystemExit('✗ Thiếu --source')
    out_dir = td['DOT']
    source = Path(args.source)
    if not source.exists():
        raise SystemExit(f'✗ Không thấy nguồn {source}')
    cu = config.ket_qua_ocr_cu(td)                    # phan_loai/ (Bước 1), bieu_mau/ (Bước 3) cùng thư mục đợt → không tính
    import kho
    tren_kho = kho.tren_kho()                         # kết quả cũ nằm trên Drive, vùng tạm chỉ có manifest bộ chạy kéo về
    if cu and not args.ghi_de:
        raise SystemExit(f'✗ Đã có kết quả OCR cho phiên {args.dot} tại {td["DOT"]} ({", ".join(x.name for x in cu)}); '
                         'thêm --ghi-de (giao diện: "Ép chạy lại") để dọn sang _cu_<thời gian>/ và OCR lại, hoặc dùng mã phiên khác')
    if args.ghi_de and (cu or tren_kho):
        if source.is_file():                          # kiểm tra nguồn TRƯỚC khi đụng kết quả cũ
            loi_zip = ingest.check_zip(source)
            if loi_zip:
                raise SystemExit('✗ ZIP bị từ chối:\n  - ' + '\n  - '.join(loi_zip))
        if tren_kho:
            cu_dir, da = chuyen_ket_qua_cu_tren_kho(args.dot, cu)
            if da:
                print(f'   ⚠ --ghi-de: kết quả OCR cũ trên kho ({", ".join(da)}) đã dời vào {cu_dir}/ — bỏ tay khi chắc không cần')
        else:
            try:
                cu_dir = chuyen_ket_qua_cu(td, cu)
            except OSError as e:
                raise SystemExit(f'✗ --ghi-de: {e}')
            print(f'   ⚠ --ghi-de: kết quả OCR cũ ({", ".join(x.name for x in cu)}) đã chuyển vào {cu_dir.name}/ — xóa tay khi chắc không cần')

    canh0 = []
    if source.is_dir() and not args.khong_sap_xep:
        print(f'\n[0] Sắp xếp PDF rời trong {source} vào thư mục từng hồ sơ')
        from kho import sap_xep as kho_sap_xep
        from kho.loi import KhoLoi
        try:
            res, tren_kho = kho_sap_xep.sap_xep(source)       # trong bộ chạy kho: dời ngay trên kho Drive
        except KhoLoi as e:
            raise SystemExit(f'✗ Sắp xếp nguồn trên kho Drive: {e}') from None
        moved = [r for r in res if r[1] and not r[2]]
        canh0 = [(name, note) for name, sub, note in res if note]
        for name, sub, note in res:
            if not note:
                print(f'   ✓ {name}' + (f' → {sub}/' if sub else ''))
        for ln in gom_canh_bao(canh0):                # gom theo loại (31/10/2026); bản đầy đủ: ghi_canh_bao_chi_tiet
            print(ln)
        print(f'   Đã chuyển {len(moved)} file vào {len({r[1] for r in moved})} thư mục hồ sơ' if moved
              else '   Không có PDF rời cần sắp xếp (hồ sơ đã nằm trong thư mục riêng)')
        if tren_kho and moved:
            print(f'   (dời ngay trên kho Drive: {tren_kho})')
    out_dir.mkdir(parents=True, exist_ok=True)
    if canh0:
        print(f'   Danh sách đầy đủ cảnh báo ở [0]: {ghi_canh_bao_chi_tiet(td, canh0, f"Bước 4 — cảnh báo sắp xếp nguồn {source}")}')

    print(f'\n[1] Tiếp nhận {args.source} → {td["HO_SO"]} (mỗi hồ sơ một thư mục)')
    batch_dir, entries = ingest.ingest(source, td['HO_SO'])
    ghi_json(out_dir / 'manifest.json', {'batch_id': args.dot, 'dot': args.dot, 'dia_ban': config.DIA_BAN, 'nguon': str(args.source),
                                         'thu_muc': str(batch_dir), 'thoi_gian': datetime.now().isoformat(timespec='seconds'),
                                         'moi_truong': env, 'files': ingest.manifest_to_dicts(entries)})
    n_ok = sum(1 for e in entries if e.trang_thai == 'ok')
    n_skip = sum(1 for e in entries if e.trang_thai == 'bo_qua')
    n_err = sum(1 for e in entries if e.trang_thai == 'loi')
    groups = ingest.group_by_ho_so(entries)
    n_du = sum(1 for d in groups.values() if d['GCN'] and d['GT'])
    n_chi_gcn = sum(1 for d in groups.values() if d['GCN'] and not d['GT'])
    n_chi_gt = len(groups) - n_du - n_chi_gcn
    print(f'   PDF hợp lệ: {n_ok} → {len(groups)} hồ sơ ({n_du} đủ GCN+GT'
          + (f', {n_chi_gcn} chỉ có GCN' if n_chi_gcn else '') + (f', {n_chi_gt} chỉ có GT' if n_chi_gt else '')
          + f'); bỏ qua: {n_skip}; lỗi: {n_err}')
    for ln in gom_canh_bao(muc_tiep_nhan(entries)):      # gom theo loại; bản đầy đủ ở manifest → tab của bảng rà soát
        print(ln)
    if muc_tiep_nhan(entries):
        print('   (danh sách đầy đủ: sheet "File bỏ qua - cảnh báo" của bảng rà soát)')
    if che_do == 'tiep-nhan':
        bang_ra_soat = write_ra_soat(out_dir, [], entries, groups, dung_lai=True)
        print('\n' + '=' * 80)
        print(f'✅ ĐÃ TIẾP NHẬN {len(groups)} hồ sơ — bộ chạy đẩy ho_so/<Mã>/*.pdf + manifest.json lên kho; bảng rà soát (chưa có dòng): '
              f'{bang_ra_soat}')
        print(f'   Bước tiếp: trên mỗi máy chạy Bước 4 --tham-gia --dot {args.dot} (mỗi máy nhận hồ sơ chưa ai làm, máy xong cuối tự '
              'tổng hợp); người rà soát bắt đầu được ngay khi từng hồ sơ xong')
        print('=' * 80)
        return

    workers = max(1, args.workers)
    all_rows, stats, ho_so_loi, t0, t1 = ocr_cac_ho_so(groups, batch_dir, out_dir, args.skip_ocr, engine, workers)
    tong_giay = (t1 - t0).total_seconds()

    # Bảng rà soát sửa được + file bỏ qua
    bang_ra_soat = write_ra_soat(out_dir, all_rows, entries, groups)

    summary = tong_ket(args.dot, entries, groups, all_rows, stats, env, t0, t1, ho_so_loi=ho_so_loi)
    ghi_json(out_dir / 'tong_ket.json', summary)

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH OCR' + (f' — {len(ho_so_loi)} HỒ SƠ LỖI, CHƯA OCR' if ho_so_loi else '')
          + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'📁 {out_dir}')
    print(f'   Bước tiếp: mở {bang_ra_soat} (hoặc trang Rà soát OCR), đối chiếu với ảnh trong ho_so/<Mã>/, sửa giá trị và đặt "Đã kiểm" cho từng dòng')
    print(f'⏱ Tổng thời gian OCR: {tong_giay / 60:.1f} phút ({t0:%H:%M:%S} → {t1:%H:%M:%S}, {len(groups)} hồ sơ, {workers} hồ sơ chạy cùng lúc)')
    print(f'   PDF hợp lệ {n_ok} / bỏ qua {n_skip} / lỗi {n_err}; hồ sơ {len(groups)} ({n_du} đủ GCN+GT, {n_chi_gcn} chỉ GCN, {n_chi_gt} chỉ GT); '
          f'trang OK {stats["trang_ok"]} (LLM {stats["trang_llm"]}, Tesseract {stats["trang_tesseract"]}, text layer {stats["trang_text_layer"]}), lỗi {stats["trang_loi"]}, thiếu engine {stats["trang_thieu_engine"]}'
          + (f'; HẾT HẠN MỨC {stats["trang_het_han_muc"]} trang' if stats['trang_het_han_muc'] else '')
          + (f'; CHƯA OCR {stats["trang_chua_ocr"]} trang' + (f' ({chuoi_nguyen_nhan(stats["nguyen_nhan"])})' if stats.get('nguyen_nhan') else '')
             if stats['trang_chua_ocr'] else ''))
    print(f'   Dòng người–thửa: {len(all_rows)}; đủ C/D/I/J: {summary["du_CDIJ"]}; cần bổ sung: {summary["can_bo_sung"]}; '
          f'có vấn đề phải kiểm: {summary["dong_co_van_de"]}')
    print('=' * 80)
    if ho_so_loi:                             # mã thoát 1 như --tham-gia khi có hồ sơ lỗi; kết quả các hồ sơ khác đã ghi đủ
        ds = list(ho_so_loi)
        roi = [m for m in ds if ho_so_loi[m] == POOL_VO]
        cach = 'Sửa / xin lại file PDF rồi chạy' if not roi else (
            f'{len(roi)} hồ sơ ({", ".join(roi[:8])}{"…" if len(roi) > 8 else ""}) rơi vì tiến trình con bị ngắt (thiếu RAM / lỗi bản địa, thường '
            'không phải lỗi file): giảm "Hồ sơ xử lý song song" (--workers)'
            + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(roi) < len(ds) else '') + '; rồi chạy')
        dung = [m for m in ds if ho_so_loi[m] == DUNG_SOM]
        if dung:
            cach = (f'{len(dung)} hồ sơ chưa OCR vì Bước 4 ngừng sớm (tài khoản trong 9router mất đăng nhập): {CACH_DUNG_SOM}'
                    + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(dung) < len(ds) else '') + '; rồi chạy')
        raise SystemExit(f'✗ {len(ds)} hồ sơ lỗi khi OCR ({", ".join(ds[:8])}{"…" if len(ds) > 8 else ""}) — xem dòng ✗ ở trên; bảng rà soát '
                         f'có một dòng "Chưa OCR xong" cho mỗi hồ sơ này, các hồ sơ khác rà soát được ngay. {cach} '
                         'Bước 4 riêng các hồ sơ đó với mã phiên mới (đặt "Loại bỏ" cho dòng "Chưa OCR xong" ở phiên này)')


def ocr_cac_ho_so(groups, batch_dir, out_dir, skip_ocr, engine, workers, theo_don_vi=False, muc='2', id_dau=None, chua_xong=None):
    """[2] của Bước 4 (một máy): OCR từng hồ sơ của groups (mỗi hồ sơ một việc, workers > 1 thì song song — hồ sơ nào xong in trước),
    một hồ sơ lỗi không dừng cả lượt (dòng ✗ + một dòng chờ "Chưa OCR xong"). → (dòng xếp theo (Mã, n), thống kê trang, {mã: lỗi},
    lúc bắt đầu, lúc xong). theo_don_vi: lời khuyên theo luồng OCR theo đơn vị (process_ho_so nhận thêm id_dau, theo_don_vi); id_dau
    {mã: số ID dòng đầu} (thiếu mã = 1); chua_xong (dict, tùy chọn) nhận {mã: số trang chưa OCR được} của hồ sơ còn trang lỗi; muc:
    số mục in ra. Có RapidOCR: hồ sơ nào xong thì tọa độ ô của nó được tính ở MỘT luồng nền của tiến trình này (_tinh_khung — một model
    cho cả lượt, GPU nếu có); hết hồ sơ thì chờ luồng nền tính nốt."""
    print(f'\n[{muc}] Đọc và OCR {len(groups)} hồ sơ' + (f' ({workers} tiến trình song song)' if workers > 1 else '') + '...')
    all_rows = []
    stats = {'ho_so': len(groups), 'trang_ok': 0, 'trang_loi': 0, 'trang_thieu_engine': 0, 'trang_text_layer': 0, 'trang_llm': 0,
             'trang_tesseract': 0, 'trang_het_han_muc': 0, 'trang_chua_ocr': 0}
    jobs = {ma: (ma, docs, batch_dir, out_dir, skip_ocr, engine) + (((id_dau or {}).get(ma, 1), True) if theo_don_vi else ())
            for ma, docs in groups.items()}
    ho_so_loi = {}                            # mã → lỗi: một hồ sơ lỗi không dừng cả phiên (như vong_nhan_viec của phiên nhiều máy)
    t0 = datetime.now()
    bao, nn_tong, bo = CanhBaoDonDap(theo_don_vi), Counter(), []     # cảnh báo lỗi dồn dập, trang lỗi theo nguyên nhân, hồ sơ ngừng sớm
    khung = ThreadPoolExecutor(max_workers=1) if not skip_ocr and toa_do.co_rapidocr() else None    # tọa độ ô, một RapidOCR cho cả lượt
    khung_viec = []

    def _done(i, ma, rows, n_issues, st):
        giay = st.pop('giay', 0.0)
        nn = st.pop('nguyen_nhan', None) or {}
        if chua_xong is not None and st.get('trang_loi', 0) + st.get('trang_thieu_engine', 0):
            chua_xong[ma] = st.get('trang_loi', 0) + st.get('trang_thieu_engine', 0)
        for k, v in st.items():
            stats[k] += v
        all_rows.extend(rows)
        docs = groups[ma]
        print(f'   • [{i}/{len(groups)}] {ma}: GCN {len(docs["GCN"])} file, GT {len(docs["GT"])} file '
              f'→ {len(rows)} dòng người–thửa; vấn đề: {n_issues}  ({giay:.0f} s, tổng {(datetime.now() - t0).total_seconds() / 60:.1f} phút)', flush=True)
        nn_tong.update(nn)
        canh = bao.them(i, st.get('trang_ok', 0), nn)
        if canh:
            print(canh, flush=True)
        if khung:
            khung_viec.append(khung.submit(_tinh_khung, ma, docs, batch_dir, out_dir))

    def _loi(i, ma, e):
        ho_so_loi[ma] = POOL_VO if isinstance(e, BrokenProcessPool) else f'{type(e).__name__}: {e}'
        all_rows.extend(_dong_ho_so_loi(ma, groups[ma], ho_so_loi[ma], theo_don_vi))
        print(f'   ✗ [{i}/{len(groups)}] {ma}: lỗi khi OCR — {ho_so_loi[ma]}', flush=True)

    try:
        if workers == 1:
            for i, (ma, job) in enumerate(jobs.items(), 1):
                if bao.dung:                      # tài khoản 9router mất đăng nhập: không nhận hồ sơ mới
                    bo.append(ma)
                    continue
                try:
                    kq = process_ho_so(*job)
                except Exception as e:  # noqa: BLE001 — một hồ sơ lỗi không dừng cả phiên
                    _loi(i, ma, e)
                    continue
                _done(i, ma, *kq)
        else:                                     # hồ sơ nào xong in trước (as_completed), không chờ hồ sơ chậm nhất
            with ProcessPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(process_ho_so_star, job): ma for ma, job in jobs.items()}
                for i, fut in enumerate(as_completed(futs), 1):
                    if fut.cancelled():
                        bo.append(futs[fut])
                        continue
                    try:
                        kq = fut.result()
                    except Exception as e:  # noqa: BLE001 — như trên; tiến trình con bị ngắt → BrokenProcessPool cho mọi hồ sơ còn lại (_loi ghi POOL_VO)
                        _loi(i, futs[fut], e)
                        continue
                    _done(i, futs[fut], *kq)
                    if bao.dung:                  # hủy hồ sơ chưa bắt đầu; hồ sơ đang chạy làm nốt
                        for f in futs:
                            f.cancel()
    finally:
        if khung and sys.exc_info()[0]:     # vòng OCR vỡ (BrokenProcessPool lúc submit, Ctrl+C): không để luồng tọa độ ô giữ tiến trình (11/11/2026)
            khung.shutdown(wait=False, cancel_futures=True)
    if khung:                                 # tọa độ ô của các hồ sơ xong sau cùng: chờ luồng nền rồi mới tổng kết
        con = sum(not f.done() for f in khung_viec)
        if con:
            print(f'   · Đang tính nốt tọa độ ô cho {con} hồ sơ…', flush=True)
        khung.shutdown(wait=True)
        trang = sum(f.result() for f in khung_viec)
        if trang:
            print(f'   · Tọa độ ô: {trang} trang, RapidOCR chạy {toa_do.may_doc() or "trên máy này"}', flush=True)
    for ma in bo:                             # như hồ sơ lỗi: dòng chờ "Chưa OCR xong", chưa có JSON nên lần OCR mới sau làm
        ho_so_loi[ma] = DUNG_SOM
        all_rows.extend(_dong_ho_so_loi(ma, groups[ma], DUNG_SOM, theo_don_vi))
    if bo:
        print(f'   ✗ Ngừng nhận hồ sơ mới: {len(bo)} hồ sơ chưa OCR ({_vi_du(sorted(bo))}) — '
              + ('lần OCR mới sau sẽ làm' if theo_don_vi else 'chạy lại với mã phiên mới'), flush=True)
    stats['nguyen_nhan'] = dict(nn_tong)      # câu tổng kết: trang lỗi theo nguyên nhân (tong_ket.json chỉ lấy TRANG_KEYS)
    all_rows.sort(key=lambda r: (r['_ma_ho_so'], int(r['_id'].rsplit('#', 1)[1])))
    t1 = datetime.now()
    tong_giay = (t1 - t0).total_seconds()
    if groups:
        print(f'   ⏱ {len(groups)} hồ sơ trong {tong_giay / 60:.1f} phút — trung bình {tong_giay / len(groups):.0f} giây/hồ sơ '
              f'({workers} hồ sơ chạy cùng lúc)', flush=True)
    giu = 'chỉ hồ sơ chưa OCR xong được OCR lại, hồ sơ đã OCR tốt và bảng đã rà soát giữ nguyên'
    theo_nn = f' — theo nguyên nhân: {chuoi_nguyen_nhan(nn_tong)}' if len(nn_tong) > 1 else ''
    if stats['trang_het_han_muc']:
        print(f'\n✗ HẾT HẠN MỨC 9router: {stats["trang_het_han_muc"]} trang chưa OCR được{theo_nn}.\n'
              '   Kiểm Quota Tracker trong dashboard 9router (http://localhost:20128/dashboard), đợi hạn mức mở lại hoặc thêm model vào combo,\n'
              + (f'   rồi bấm OCR mới lần nữa (bảng rà soát ghi rõ hồ sơ/trang "Chưa OCR xong"): {giu}.' if theo_don_vi else
                 '   rồi chạy lại các hồ sơ bị ảnh hưởng với mã phiên mới (bảng rà soát ghi rõ hồ sơ/trang bị ảnh hưởng).'), flush=True)
    elif stats['trang_chua_ocr']:
        qua_tai = sum(nn_tong[x] for x in llm_ocr.QUA_TAI)
        cach = '; '.join(c for n, c in ((nn_tong['tai_khoan_9router'], 'đăng nhập lại tài khoản đó trong dashboard 9router'),
                                        (nn_tong['khoa_sai'], 'kiểm khóa NINE_ROUTER_API_KEY khớp dashboard 9router'),
                                        (qua_tai, 'giảm "Hồ sơ xử lý song song", kiểm dashboard 9router')) if n)
        print(f'\n✗ {stats["trang_chua_ocr"]} trang chưa OCR được — {chuoi_nguyen_nhan(nn_tong) or "lỗi nhà cung cấp"} (dòng ✗ từng hồ sơ ở '
              'trên); các hồ sơ đó được phân loại "Chưa OCR xong": ' + (f'{cach}, rồi ' if cach else '')
              + (f'bấm OCR mới lần nữa — {giu}.' if theo_don_vi else 'chạy lại với mã phiên mới.'), flush=True)
    return all_rows, stats, ho_so_loi, t0, t1


# ------------------------------------------------------------------------------------------- OCR theo đơn vị (--don-vi, 29/10/2026)
def _doc_json(p):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _md5(p):
    import hashlib
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for khoi in iter(lambda: f.read(1 << 20), b''):
            h.update(khoi)
    return h.hexdigest()


def _tu_dict(files):
    return [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]


def _sap_dong(rows):
    """Dòng theo (Mã, n) như bảng một máy (dòng chờ '<Mã>#0' đứng đầu hồ sơ)."""
    def n(r):
        x = str(r.get('_id') or '').rsplit('#', 1)[-1]
        return int(x) if x.isdigit() else 10 ** 6
    return sorted(rows, key=lambda r: (r.get('_ma_ho_so') or '', n(r)))


def file_khac_ban_da_ocr(rels, da, nguon, tep_kho=None, dot_dir=None):
    """Hồ sơ đã OCR (da: các mục config.ho_so_da_ocr của mã đó) → PDF nào trong nguồn (rels, đường dẫn trong thư mục đơn vị) KHÁC mọi
    bản đã OCR: bản trên kho có md5 (Drive tính) → so md5 (nguồn trên kho: md5 của Drive, trên máy: băm); bản trên máy → bản sao cùng
    tên đầy đủ, cùng kích thước và cùng giờ sửa (tiếp nhận chép bằng copy2, giữ giờ sửa) là cùng file, không thì so sha256 với bản sao
    cùng kích thước. Phiên đã OCR không còn bản PDF nào của hồ sơ (chỉ còn JSON) → không có gì để so, không báo. → [đường dẫn]."""
    ban = [(x['phien'], x['thu_muc'], t, sz, md5) for x in da for t, (sz, md5) in x['pdf'].items()]
    base = Path(dot_dir) if dot_dir is not None else config.DOT_DIR
    khac = []
    if not ban:
        return khac
    for rel in rels:
        f = nguon / rel
        if any(b[4] for b in ban):
            m = (tep_kho[rel].md5 if tep_kho is not None and rel in tep_kho else None) or (_md5(f) if f.is_file() else None)
            if not (m and any(b[4] == m for b in ban)):
                khac.append(rel)
            continue
        sz = f.stat().st_size if f.is_file() else None
        ten = ingest.ten_dich(rel).casefold()
        cung = [base / b[0] / 'ho_so' / b[1] / b[2] for b in ban if b[3] == sz]
        if any(c.name.casefold() == ten and c.is_file() and c.stat().st_mtime_ns == f.stat().st_mtime_ns for c in cung):
            continue
        sha = ingest.sha256_of(f) if cung and f.is_file() else None
        if not (sha and any(c.is_file() and ingest.sha256_of(c) == sha for c in cung)):
            khac.append(rel)
    return khac


def gop_manifest(cu, entries_moi, entries_nguon, dot, don_vi, nguon, env, lan=None, bo_ma=()):
    """manifest.json của phiên OCR theo đơn vị sau một lần chạy: mục cũ giữ nguyên (mục cùng đường dẫn được thay — hồ sơ lỗi lần trước
    tiếp nhận lại), thêm mục của hồ sơ vừa tiếp nhận; mục 'bo_qua' không đường dẫn (file tên sai / ZIP / file thay trong nguồn, ghi chú
    tiếp nhận) chỉ giữ của lần này. bo_ma (khoa_ma_ho_so): hồ sơ OCR lại lần này — bỏ MỌI mục cũ của chúng (file đã thay / bớt trong
    nguồn không còn treo trong manifest). lan: bản ghi lần chạy (thêm vào 'lan_chay')."""
    cu = cu or {}
    luc = datetime.now().isoformat(timespec='seconds')
    moi = ingest.manifest_to_dicts(entries_moi)

    def khoa(e):
        return (e.get('duong_dan') or '').replace('\\', '/').casefold(), e.get('ten_file') or ''
    k_moi = {khoa(e) for e in moi if e.get('duong_dan')}
    bo = set(bo_ma)
    files = [e for e in cu.get('files') or [] if e.get('duong_dan') and khoa(e) not in k_moi
             and not (bo and config.khoa_ma_ho_so(e.get('ma_ho_so') or '') in bo)] + moi
    files += ingest.manifest_to_dicts(entries_nguon)
    return {'batch_id': dot, 'dot': dot, 'dia_ban': config.DIA_BAN, 'don_vi': don_vi, 'nguon': str(nguon), 'thu_muc': cu.get('thu_muc') or '',
            'thoi_gian': cu.get('thoi_gian') or luc, 'cap_nhat': luc, 'moi_truong': env, 'files': files,
            'lan_chay': list(cu.get('lan_chay') or []) + ([lan] if lan else [])}


def gop_tong_ket(cu, dot, entries, groups, rows_moi, stats_moi, env, t0, t1, ho_so_loi_moi, da_thu, lan=None, them=None,
                 chua_xong_moi=None, hs_lam_lai=(), ocr_lai_moi=None, xong_tu_json=()):
    """tong_ket.json của phiên OCR theo đơn vị sau một lần chạy: phần theo file / hồ sơ tính lại từ manifest gộp (entries, groups); số
    trang và số dòng = cũ + lần này (rows_moi, stats_moi: hồ sơ vừa OCR, dòng chờ của hồ sơ vừa lỗi, hồ sơ bù từ JSON); dòng chờ cũ của
    hồ sơ lần này thử lại (da_thu, cu['ho_so_loi']) và dòng / trang của kết quả cũ của hồ sơ OCR lại (hs_lam_lai: JSON cũ đã dời vào
    _cu_) bị trừ; ho_so_loi = cũ chưa thử lại + lỗi lần này; giờ OCR cộng dồn. 'ho_so_chua_xong' {mã: số trang chưa OCR được} = cũ trừ
    hồ sơ lần này OCR (lại) và hồ sơ xong_tu_json (JSON hiện có đã đủ trang — lần OCR lại trước dừng trước khi ghi tong_ket, R4-3) +
    chua_xong_moi (hồ sơ lần này / bù từ JSON còn trang lỗi) — OCR lại xong hẳn thì bỏ, vẫn lỗi thì giữ; 'ocr_lai' {mã: {'lan': số lần
    OCR lại, 'id_dau', 'id_cuoi'}}: ocr_lai_moi (hồ sơ OCR lại lần này: số ID dòng đầu / lớn nhất đã dùng) cộng một lần; mục cũ giữ cả
    khi hồ sơ tạm ra khỏi manifest (mọi PDF bị thay bằng file hỏng — R4-2). Nối bảng xong thì mục có thêm 'da_noi': true ([5] của
    ocr_theo_don_vi); OCR lại lần nữa thì mục mới lại chưa có."""
    cu = cu or {}
    loi_cu = dict(cu.get('ho_so_loi') or {})
    loi = {m: v for m, v in loi_cu.items() if m not in da_thu and m in groups}
    loi.update(ho_so_loi_moi)
    tk = tong_ket(dot, entries, groups, rows_moi, stats_moi, env, t0, t1, ho_so_loi=loi)
    tru = [r for m, v in loi_cu.items() if m in da_thu and m in groups for r in _dong_ho_so_loi(m, groups[m], v)]
    tru += [r for hs in hs_lam_lai for r in _dong_tu_json(hs)]
    for k in ('dong_sau_tach', 'du_CDIJ', 'can_bo_sung', 'dong_co_van_de', *TRANG_KEYS):
        tk[k] = tk.get(k, 0) + int(cu.get(k) or 0)
    for k, v in dem_trang_json(hs_lam_lai).items():
        tk[k] -= v
    tk['dong_sau_tach'] -= len(tru)
    tk['du_CDIJ'] -= sum(1 for r in tru if str(r.get('_phan_loai') or '').startswith('Đủ'))
    tk['can_bo_sung'] -= sum(1 for r in tru if not str(r.get('_phan_loai') or '').startswith('Đủ'))
    tk['dong_co_van_de'] -= sum(1 for r in tru if r.get('_issues'))
    if not da_thu:                                    # không OCR gì lần này: giữ giờ OCR cũ
        tk['ocr_ket_thuc'] = cu.get('ocr_ket_thuc') or ''
    tk['ocr_bat_dau'] = cu.get('ocr_bat_dau') or tk['ocr_bat_dau']
    tk['ocr_tong_giay'] = int(cu.get('ocr_tong_giay') or 0) + (tk['ocr_tong_giay'] if da_thu else 0)
    xong = {config.khoa_ma_ho_so(m) for m in xong_tu_json}
    cx = {m: v for m, v in (cu.get('ho_so_chua_xong') or {}).items()
          if m not in da_thu and m in groups and config.khoa_ma_ho_so(m) not in xong}
    cx.update(chua_xong_moi or {})
    ol = {m: dict(v) for m, v in (cu.get('ocr_lai') or {}).items() if isinstance(v, dict)}
    for m, v in (ocr_lai_moi or {}).items():
        ol[m] = {'lan': int((ol.get(m) or {}).get('lan') or 0) + 1, **v}
    tk.update({'ho_so_chua_xong': cx} if cx else {})
    tk.update({'ocr_lai': ol} if ol else {})
    tk.update(them or {})
    tk['lan_chay'] = list(cu.get('lan_chay') or []) + ([lan] if lan else [])
    return tk


def _dong_tu_json(hs):
    rows = []
    for n, r in enumerate(hs.get('rows') or [], 1):
        r.setdefault('_id', f"{hs['ma_ho_so']}#{n}")
        rows.append(r)
    return review.khoi_phuc_ngay(rows)


def _muc_tu_json(hs, thu_muc):
    """Mục manifest dựng lại từ JSON hồ sơ (hồ sơ có JSON mà manifest không có: lần trước ngắt sau khi OCR, trước khi ghi manifest)."""
    return [ingest.ManifestEntry(ten_file=d['file'], duong_dan=f'{thu_muc}/{d["file"]}', sha256=d.get('sha256') or '',
                                 ma_ho_so=hs['ma_ho_so'], loai=d['loai'], ghi_chu_ten=d.get('ghi_chu_ten') or '',
                                 so_trang=len(d.get('pages') or []), trang_thai='ok',
                                 canh_bao=['Dựng lại từ JSON hồ sơ: lần OCR trước ngắt trước khi ghi manifest'])
            for d in hs.get('documents') or [] if d.get('file') and d.get('loai') in ingest.OCR_TYPES]


def _json_phien(out_dir, dot, da, k):
    """JSON hồ sơ của phiên → {khoa_ma_ho_so: (tên thư mục <Mã>, hàm đọc → dict | None)}: trên máy mọi JSON trong ho_so/ (trong bộ
    chạy kho: JSON hồ sơ vừa OCR); trên kho thêm JSON đã có trên Drive theo danh sách ho_so_da_ocr (da) — chỉ đọc khi cần bù."""
    out = {}
    for p in ingest.tim_json_ho_so(out_dir):
        out[config.khoa_ma_ho_so(p.parent.name)] = (p.parent.name, lambda p=p: _doc_json(p))
    if k is not None:
        for kh, ds in da.items():
            for x in ds:
                if x['phien'] == dot and kh not in out:
                    lg = f'{config.DIA_BAN}/dot/{dot}/ho_so/{x["thu_muc"]}/{x["json"][0]}'
                    out[kh] = (x['thu_muc'], lambda lg=lg: json.loads(k.doc_bytes(lg)))
    return out


def doi_ho_so_do_dang_tren_kho(k, dot, mas):
    """Trên kho, trước khi OCR các hồ sơ mas (chưa có JSON ở đâu, hoặc chưa OCR xong ở phiên này): hồ sơ nào đã có thư mục ho_so/<Mã>/
    trong phiên trên Drive — lần trước lỗi khi OCR, bộ chạy đã đẩy bản sao PDF / ảnh trang dở; hoặc kết quả còn trang lỗi (RV-4) — thì
    dời thư mục đó vào dot/<mã>/_cu_<giờ>/ho_so/ (giữ ID, không xóa). Bộ chạy không kéo thư mục đó về nên lần đẩy sau gặp file cùng tên
    khác nội dung (PDF vừa thay trên Drive, ảnh dựng lại, JSON mới) sẽ sinh bản xung_dot và giữ bản cũ ở tên chuẩn (rà soát RV-9). Một
    lượt liệt kê ho_so/. → [tên thư mục đã dời]."""
    from kho import dinh_danh as dd
    goc = f'{config.DIA_BAN}/dot/{dot}'
    can = {config.khoa_ma_ho_so(m) for m in mas}
    co = [x for x in k.liet_ke(f'{goc}/ho_so') if x.kieu == dd.THU_MUC and config.khoa_ma_ho_so(dd.ten(x.duong_dan)) in can]
    if co:
        cu_dir = f'{goc}/_cu_{datetime.now():%Y%m%d_%H%M%S}/ho_so'
        for x in co:
            k.di_chuyen(x.duong_dan, f'{cu_dir}/{dd.ten(x.duong_dan)}')
    return [dd.ten(x.duong_dan) for x in co]


def ocr_theo_don_vi(args, td, env):
    """--don-vi: OCR theo đơn vị (docstring đầu file). [0] sắp xếp + liệt kê nguồn của đơn vị (trên kho: ngay trên Drive), [1] đối chiếu
    với hồ sơ đã OCR của mọi phiên (config.ho_so_da_ocr) — hồ sơ chưa OCR xong ở chính phiên này (tong_ket 'ho_so_chua_xong') thì OCR
    lại: đọc JSON cũ (số ID dòng, giá trị máy đọc cũ), dời ho_so/<Mã>/ cũ vào _cu_<giờ>/ho_so/, [2] tiếp nhận hồ sơ chưa OCR / OCR lại
    vào ho_so/ đang có (trên kho: chỉ kéo PDF của chúng), [3] OCR, [4] gộp manifest + tong_ket (ghi nguyên tử, TRƯỚC khi đụng bảng),
    [5] nối dòng vào mọi bảng rà soát của phiên (dòng cũ của hồ sơ OCR lại còn "Chưa kiểm" → Loại bỏ)."""
    import kho
    from kho import dinh_danh as dd, sap_xep as kho_sap_xep
    from kho.loi import KhoLoi
    tren_kho = kho.tren_kho()
    don_vi, dot, out_dir = args.don_vi, args.dot, td['DOT']
    nguon = Path(args.source) if args.source else config.thu_muc_nguon_ocr(don_vi)
    keo_tu_kho = tren_kho and not args.source             # nguồn chỉ có trên kho: sắp + liệt kê trên Drive, chỉ kéo hồ sơ chưa OCR
    print(f'   Đơn vị OCR: {don_vi} — nguồn {nguon}' + (' (trên kho Drive; chỉ kéo PDF của hồ sơ chưa OCR)' if keo_tu_kho else ''))
    chu_phien = config.don_vi_khac_cua_phien(td, don_vi)  # trên kho: manifest bộ chạy vừa kéo về vùng tạm
    if chu_phien:                                         # TRƯỚC mọi việc ghi (sắp nguồn, Ép chạy lại dời kết quả cũ)
        raise SystemExit(f'✗ Phiên {dot} đang là phiên OCR của đơn vị "{chu_phien}" — đơn vị "{don_vi}" ra cùng mã phiên (tên chỉ khác dấu / '
                         'ký tự) nhưng hồ sơ nằm ở thư mục khác: dừng, không OCR, để hồ sơ hai đơn vị không dồn vào một bảng rà soát và '
                         'Ép chạy lại của đơn vị này không dời mất kết quả của đơn vị kia. Đổi tên một thôn / tổ cho khác chữ '
                         f'({config.cau_khai_dia_ban("thon")}, hoặc ô Tổ dân phố của phiên Bước 1), hoặc chạy dòng lệnh với --dot <mã phiên khác>')
    k = b = tep_kho = goc = None
    print('\n[0] Sắp xếp và liệt kê hồ sơ của đơn vị')
    try:
        if tren_kho:
            k, b = kho.mo_kho_bang()
        if keo_tu_kho:
            goc = kho_sap_xep.duong_dan_logic(nguon)
            res = [] if args.khong_sap_xep else kho_sap_xep.sap_xep_logic(k, goc)
            tep_kho = {x.duong_dan[len(goc) + 1:]: x for x in k.liet_ke(goc, de_quy=True) if x.kieu != dd.THU_MUC}
            files = list(tep_kho)
        else:
            if nguon.is_file():
                raise SystemExit('✗ --don-vi: nguồn phải là thư mục của đơn vị (ZIP tải lên qua giao diện được giải nén vào đó)')
            res = kho_sap_xep.sap_xep(nguon)[0] if nguon.is_dir() and not args.khong_sap_xep else []
            ghep = ingest.ghep_anh_cay(nguon) if nguon.is_dir() and not tren_kho else []
            for tm, pdf, n, note, anh in ghep:       # ảnh chụp → PDF (02/11/2026): trước khi liệt kê, PDF ghép được OCR luôn lần này
                print(f'   ✓ ghép {len(anh)} ảnh → {pdf} ({n} trang)' + (f' — {note}' if note else '') if pdf
                      else f'   ⚠ {tm}/: {len(anh)} ảnh {note}')
            if ghep:
                print(f'   Đã ghép ảnh của {sum(1 for g in ghep if g[1])} hồ sơ thành PDF (ảnh gốc ở <Mã>/{ingest.THU_MUC_ANH_DA_GHEP}/)')
            files = [p.relative_to(nguon).as_posix() for p in nguon.rglob('*') if p.is_file()] if nguon.is_dir() else []
    except KhoLoi as e:
        raise SystemExit(f'✗ Nguồn của đơn vị trên kho Drive: {e}') from None
    moved = [r for r in res if r[1] and not r[2]]
    canh0 = [(name, note) for name, sub, note in res if sub and note]      # tên sai: phan_tich_nguon dưới đây
    for name, sub, note in res:
        if sub and not note:
            print(f'   ✓ {name} → {sub}/{ingest.ten_dich(name)}')
    for ln in gom_canh_bao(canh0):                    # gom theo loại (31/10/2026); bản đầy đủ: ghi_canh_bao_chi_tiet
        print(ln)
    if moved:
        print(f'   Đã xếp {len(moved)} file vào {len({r[1] for r in moved})} thư mục hồ sơ' + (' (ngay trên kho Drive)' if tren_kho else ''))
    ho_so, sai, zips = ingest.phan_tich_nguon(files, ghep_anh=not tren_kho)
    print(f'   Nguồn có {len(ho_so)} hồ sơ ({sum(len(v) for v in ho_so.values())} PDF)')
    muc_nguon = [(rel, why, 'bo_qua') for rel, why in sai] + [(rel, 'ZIP trong thư mục đơn vị không được đọc') for rel in zips]
    for ln in gom_canh_bao(muc_nguon):
        print(ln)
    muc0 = canh0 + muc_nguon
    tieu_de0 = f'Bước 4 — cảnh báo sắp xếp / liệt kê nguồn của đơn vị {don_vi} ({nguon})'

    print('\n[1] Đối chiếu với hồ sơ đã OCR của địa bàn (mọi phiên) và danh sách đã làm')
    # Danh sách đã làm (Biểu 1 — da_lam.py, 07/11/2026): hồ sơ có mã trong đó không OCR (kể cả --ghi-de), trừ khi --ke-ca-da-lam
    import da_lam
    dl, canh_dl = (None, '') if args.ke_ca_da_lam else da_lam.hay_none()
    if canh_dl:
        print(f'   ⚠ {canh_dl}')
    da_lam_bo = da_lam.chia_theo_ma(dl, list(ho_so))
    for ma in da_lam_bo:
        ho_so.pop(ma)
    if da_lam_bo:
        print(f'   • {len(da_lam_bo)} hồ sơ đã có trong {dl.ten} (đã làm) — không OCR: '
              + ', '.join(f'{ma} ({da_lam.cau_dong(ds)})' for ma, ds in list(da_lam_bo.items())[:30])
              + (f' … (+{len(da_lam_bo) - 30})' if len(da_lam_bo) > 30 else '') + '; muốn OCR: --ke-ca-da-lam')
    elif dl is not None:
        print(f'   • Danh sách đã làm {dl.tom_tat()}: không hồ sơ nào của nguồn có trong đó')
    if args.ghi_de:
        da = {}
        print('   --ghi-de (Ép chạy lại): OCR lại MỌI hồ sơ của đơn vị' + (' (trừ hồ sơ đã làm)' if da_lam_bo else ''))
    else:
        try:
            da = config.ho_so_da_ocr(chi_ma=list(ho_so), kho=k) if ho_so else {}
        except KhoLoi as e:
            raise SystemExit(f'✗ Không liệt kê được hồ sơ đã OCR trên kho: {e}') from None
    khoa = config.khoa_ma_ho_so
    # RV-4: hồ sơ có JSON ở CHÍNH phiên này mà còn trang chưa OCR được (tong_ket 'ho_so_chua_xong' — trên kho bộ chạy đã kéo tong_ket,
    # không tải JSON) là chưa OCR xong: OCR lại cả hồ sơ vào cùng phiên. Đã OCR ở phiên cũ theo ngày thì vẫn bỏ qua (người dùng chốt).
    tk0 = None if args.ghi_de or not td['TONG_KET'].exists() else _doc_json(td['TONG_KET'])
    cx_tk = {khoa(m): n for m, n in ((tk0 or {}).get('ho_so_chua_xong') or {}).items()}
    lai_tk = {khoa(m): v for m, v in ((tk0 or {}).get('ocr_lai') or {}).items() if isinstance(v, dict)}
    moi, bo_qua, thay, lam_lai = {}, {}, {}, {}
    # Hồ sơ chưa OCR xong: đọc JSON hiện có ngay (trên kho một lượt đọc mỗi hồ sơ) — giá trị máy đọc cũ để biết dòng cũ người kiểm đã sửa
    # chưa, số ID đã dùng, số dòng / trang cũ trừ khỏi tong_ket. JSON đã đủ trang (lần OCR lại trước xong mà dừng trước khi ghi tong_ket —
    # R4-3) thì không OCR lại: tính là đã OCR, bỏ khỏi 'ho_so_chua_xong', dòng của nó bù từ JSON ở [5] nếu bảng chưa có.
    hs_cu, tm_cu, xong = {}, {}, {}
    # --ocr-lai (14/11/2026, trang Chạy bước OCR "OCR lại hồ sơ chọn"): hồ sơ đã OCR ở CHÍNH phiên này đi đường OCR lại như hồ sơ chưa OCR
    # xong (kết quả cũ vào _cu_, dòng cũ chưa rà soát → Loại bỏ); đã OCR ở phiên khác / không có trong nguồn / đã làm → chỉ báo
    chon = {khoa(m): m for m in args.ocr_lai or []}
    chon_lai, chon_khac = [], []
    for ma, rels in ho_so.items():
        d = da.get(khoa(ma))
        if not d:
            moi[ma] = rels
            continue
        x = next((x for x in d if x['phien'] == dot), None) if khoa(ma) in cx_tk or khoa(ma) in chon else None
        if khoa(ma) in chon and x is None:
            chon_khac.append(f'{ma} (đã OCR ở phiên {", ".join(dict.fromkeys([y["phien"] for y in d]))})')
        if x is not None:
            try:
                hs = (json.loads(k.doc_bytes(f'{config.DIA_BAN}/dot/{dot}/ho_so/{x["thu_muc"]}/{x["json"][0]}')) if tren_kho
                      else _doc_json(td['HO_SO'] / x['thu_muc'] / x['json'][0]))
            except (KhoLoi, ValueError):
                hs = None
            if not isinstance(hs, dict):
                print(f'   ⚠ {ma}: không đọc được JSON kết quả cũ ({x["thu_muc"]}/{x["json"][0]}) — chưa OCR lại hồ sơ này (Ép chạy lại để OCR '
                      'lại cả đơn vị)')
                continue
            if trang_chua_xong(hs) or khoa(ma) in chon:
                lam_lai[ma], hs_cu[ma], tm_cu[ma] = rels, hs, x['thu_muc']   # OCR lại với PDF hiện có trong nguồn: không so "PDF khác"
                if khoa(ma) in chon and khoa(ma) not in cx_tk:
                    chon_lai.append(ma)
                continue
            xong[ma] = hs
        bo_qua[ma] = d
        khac = file_khac_ban_da_ocr(rels, d, nguon, tep_kho)
        if khac:
            thay[ma] = khac
    theo_phien = {}
    for ma, d in bo_qua.items():
        theo_phien.setdefault(', '.join(dict.fromkeys([x['phien'] for x in d])), []).append(ma)
    for p, mas in theo_phien.items():
        print(f'   • {len(mas)} hồ sơ đã OCR ở phiên {p} — bỏ qua: {", ".join(mas[:30])}' + (f' … (+{len(mas) - 30})' if len(mas) > 30 else ''))
    for ma, khac in thay.items():
        print(f'   ⚠ {ma} đã OCR ở phiên {bo_qua[ma][0]["phien"]} nhưng nguồn có PDF khác bản đã OCR ({", ".join(khac)}) — bỏ qua, '
              'chưa OCR lại; muốn OCR lại cả đơn vị: "Ép chạy lại" (--ghi-de)')
    if xong:
        print(f'   • {len(xong)} hồ sơ đã OCR lại xong ở lần chạy trước (dừng trước khi ghi tổng kết) — không OCR lại: '
              + ', '.join(list(xong)[:30]) + (f' … (+{len(xong) - 30})' if len(xong) > 30 else ''))
    chua_xong_lai = [ma for ma in lam_lai if ma not in chon_lai]
    if chua_xong_lai:
        print(f'   • {len(chua_xong_lai)} hồ sơ chưa OCR xong ở phiên {dot} (còn trang chưa OCR được) — OCR lại cả hồ sơ: '
              + ', '.join(f'{ma} ({cx_tk[khoa(ma)]} trang' + (f', đã OCR lại {n} lần' if (n := (lai_tk.get(khoa(ma)) or {}).get('lan')) else '')
                          + ')' for ma in chua_xong_lai[:30]) + (f' … (+{len(chua_xong_lai) - 30})' if len(chua_xong_lai) > 30 else ''))
    if chon_lai:
        print(f'   • {len(chon_lai)} hồ sơ chọn OCR lại (--ocr-lai) — OCR lại cả hồ sơ với PDF hiện có trong nguồn: ' + ', '.join(chon_lai))
    if args.ocr_lai:
        thieu = [m for k, m in chon.items() if k not in {khoa(x) for x in ho_so} and k not in {khoa(x) for x in da_lam_bo}]
        lam_bo = [m for k, m in chon.items() if k in {khoa(x) for x in da_lam_bo}]
        for nhan, ds in (('đã OCR ở phiên khác — không OCR lại vào phiên này (Ép chạy lại để OCR lại cả đơn vị)', chon_khac),
                         ('không có trong thư mục nguồn của đơn vị', thieu), ('có trong danh sách đã làm (Biểu 1) — thêm --ke-ca-da-lam', lam_bo)):
            if ds:
                print(f'   ⚠ --ocr-lai: {len(ds)} hồ sơ {nhan}: {", ".join(ds)}')
    print(f'   → {len(moi)} hồ sơ chưa OCR' + (f': {", ".join(list(moi)[:30])}' + (' …' if len(moi) > 30 else '') if moi else ''))

    cu = config.ket_qua_ocr_cu(td)
    co_phien = bool(cu) or any(x['phien'] == dot for ds in da.values() for x in ds)
    if not moi and not lam_lai and (args.ghi_de or not co_phien):
        if muc0 and td['DOT'].exists():
            print(f'   Danh sách đầy đủ cảnh báo ở [0]: {ghi_canh_bao_chi_tiet(td, muc0, tieu_de0)}')
        elif muc0:                                        # phiên chưa có thư mục: không tạo chỉ để ghi file — in đủ ở đây
            print('   Cảnh báo ở [0] (đầy đủ):\n' + '\n'.join(f'     {m[0]}: {m[1]}' for m in muc0))
        print('\n' + '=' * 80)
        print('✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR' + (' — nguồn trống, không dời kết quả cũ' if args.ghi_de and not ho_so and not da_lam_bo else '')
              + f' (đơn vị {don_vi}; tải hồ sơ vào {nguon} rồi chạy lại)'
              + (f'; {len(thay)} hồ sơ đã OCR có PDF khác bản đã OCR bị bỏ qua — muốn OCR lại: Ép chạy lại (--ghi-de)' if thay else '')
              + (f'; {len(da_lam_bo)} hồ sơ đã làm ({dl.ten}) không OCR' if da_lam_bo else ''))
        print('=' * 80)
        return
    engine = chon_engine(args.engine, env, kiem_mang=not args.skip_ocr) if moi or lam_lai else args.engine
    if args.ghi_de and (cu or tren_kho):
        if tren_kho:
            cu_dir, da_doi = chuyen_ket_qua_cu_tren_kho(dot, cu)
            if da_doi:
                print(f'   ⚠ --ghi-de: kết quả OCR cũ trên kho ({", ".join(da_doi)}) đã dời vào {cu_dir}/ — bỏ tay khi chắc không cần')
        else:
            try:
                cu_dir = chuyen_ket_qua_cu(td, cu)
            except OSError as e:
                raise SystemExit(f'✗ --ghi-de: {e}')
            print(f'   ⚠ --ghi-de: kết quả OCR cũ ({", ".join(x.name for x in cu)}) đã chuyển vào {cu_dir.name}/ — xóa tay khi chắc không cần')

    def cac_bang():
        """Bảng rà soát của phiên: trên kho các Google Sheet dot/<mã>/ra_soat*, trên máy ra_soat.xlsx + ra_soat_moi_*.xlsx."""
        return ([x for x in k.liet_ke(f'{config.DIA_BAN}/dot/{dot}') if dd.ten(x.duong_dan).startswith('ra_soat') and x.kieu == dd.SHEET]
                if tren_kho else config.cac_bang_ra_soat(out_dir))

    # Số ID dòng đầu của MỌI hồ sơ sắp OCR (mới hay OCR lại — R4-2) = số lớn nhất đã dùng cho mã đó + 1: ID máy đọc '<Mã>#<n>' đang có
    # trong các bảng rà soát của phiên (đọc TRƯỚC khi dời / OCR), tong_ket 'ocr_lai'.id_cuoi, JSON cũ của hồ sơ OCR lại; không có gì thì
    # 1. tong_ket thiếu (Dừng sau khi dời ho_so/<Mã>/ cũ vào _cu_ mà trước khi ghi JSON; hồ sơ tạm ra khỏi manifest) cũng không đánh số
    # lại từ #1 trùng dòng cũ còn trong bảng — trước đây hàm nối bỏ hết dòng mới trùng ID, bảng giữ dòng "Chưa OCR xong" cũ.
    so_max = {}
    if (moi or lam_lai) and not args.ghi_de:              # --ghi-de đã dời mọi bảng rà soát của phiên
        try:
            for x in cac_bang():
                try:
                    ids = review.ids_ra_soat_sheets(b, x.id) if tren_kho else review.cac_id_review(x)
                except PermissionError as e:                  # chỉ trên máy (xlsx)
                    raise SystemExit(f'✗ Không đọc được bảng rà soát {x.name} ({e}) — đóng file trong Excel rồi bấm OCR mới lần nữa; chưa '
                                     'OCR gì') from None
                for i in ids:
                    if n := _so_id(i):
                        kh = khoa(i.rsplit('#', 1)[0])
                        so_max[kh] = max(so_max.get(kh, 0), n)
        except KhoLoi as e:
            raise SystemExit(f'✗ Bảng rà soát trên kho: {e} — chưa OCR gì; bấm OCR mới lần nữa') from None
    id_dau = {}
    for ma in {**moi, **lam_lai}:
        hs = hs_cu.get(ma) or {}
        id_dau[khoa(ma)] = max([so_max.get(khoa(ma), 0), int((lai_tk.get(khoa(ma)) or {}).get('id_cuoi') or 0)]
                               + [_so_id(r.get('_id')) or n for n, r in enumerate(hs.get('rows') or [], hs.get('id_dau') or 1)]) + 1
    if lam_lai and not tren_kho:                          # trên kho: dời ngay trên Drive (doi_ho_so_do_dang_tren_kho, dưới)
        gio = datetime.now().strftime('%Y%m%d_%H%M%S')
        for n in range(2, 100):                           # hai lần chạy trong cùng một giây: không dời đè thư mục _cu_ vừa tạo
            if not (td['DOT'] / f'_cu_{gio}').exists():
                break
            gio = f'{gio.split("-")[0]}-{n}'
        dich = td['DOT'] / f'_cu_{gio}' / 'ho_so'
        for ma in list(lam_lai):
            try:
                dich.mkdir(parents=True, exist_ok=True)
                os.replace(td['HO_SO'] / tm_cu[ma], dich / tm_cu[ma])
            except OSError as e:
                print(f'   ⚠ {ma}: không dời được ho_so/{tm_cu[ma]}/ cũ ({e}) — chưa OCR lại hồ sơ này; đóng file đang mở rồi bấm OCR mới '
                      'lần nữa')
                del lam_lai[ma], hs_cu[ma]
        if lam_lai:
            print(f'   Kết quả cũ của {len(lam_lai)} hồ sơ OCR lại dời vào dot/{dot}/_cu_{gio}/ho_so/ (không xóa)')
        else:
            for p in (dich, dich.parent):
                try:
                    p.rmdir()
                except OSError:
                    pass

    can = {**moi, **lam_lai}
    chon = [rel for rels in can.values() for rel in rels]
    if keo_tu_kho and chon:
        nhom = {}
        for rel in chon:
            nhom.setdefault(rel.casefold(), []).append(rel)
        trung = {ma for ma, rels in can.items() if any(len(nhom[r.casefold()]) > 1 for r in rels)}
        for ma in sorted(trung):
            print(f'   ⚠ {ma}: trên kho có file chỉ khác hoa/thường ({", ".join(can[ma])}) — kéo về máy sẽ đè nhau; đổi tên / bỏ bớt trên '
                  'Drive rồi chạy lại. Chưa OCR hồ sơ này')
            for d in (can, moi, lam_lai, hs_cu):
                d.pop(ma, None)
        chon = [rel for rels in can.values() for rel in rels]
        print(f'   Kéo {len(chon)} PDF của {len(can)} hồ sơ chưa OCR' + (' / OCR lại' if lam_lai else '') + ' từ kho về máy', flush=True)
        try:
            for rel in chon:
                (nguon / rel).parent.mkdir(parents=True, exist_ok=True)
                k.tai_ve(f'{goc}/{rel}', nguon / rel, t=tep_kho[rel])
        except KhoLoi as e:
            raise SystemExit(f'✗ Kéo hồ sơ của đơn vị từ kho: {e}') from None
    if tren_kho and can and not args.ghi_de:              # --ghi-de đã dời cả ho_so/ của phiên
        try:
            doi = doi_ho_so_do_dang_tren_kho(k, dot, can)
        except KhoLoi as e:
            raise SystemExit(f'✗ Dời thư mục hồ sơ dở dang của phiên trên kho: {e}') from None
        lai_k = {khoa(m) for m in lam_lai}
        doi_loi, doi_lai = [t for t in doi if khoa(t) not in lai_k], [t for t in doi if khoa(t) in lai_k]
        if doi_loi:
            print(f'   ⚠ {len(doi_loi)} hồ sơ chưa có kết quả nhưng đã có thư mục trên kho (lần trước lỗi khi OCR): '
                  f'{", ".join(doi_loi[:10])}{"…" if len(doi_loi) > 10 else ""} — dời vào dot/{dot}/_cu_<giờ>/ho_so/ trước khi OCR lại')
        if doi_lai:
            print(f'   Kết quả cũ của {len(doi_lai)} hồ sơ OCR lại dời vào dot/{dot}/_cu_<giờ>/ho_so/ trên kho (không xóa)')
    for ma in lam_lai:                                    # kết quả cũ đã dời: không còn JSON của chúng ở ho_so/ của phiên
        da[khoa(ma)] = [x for x in da[khoa(ma)] if x['phien'] != dot]

    out_dir.mkdir(parents=True, exist_ok=True)
    if muc0:
        print(f'   Danh sách đầy đủ cảnh báo ở [0]: {ghi_canh_bao_chi_tiet(td, muc0, tieu_de0)}')
    entries, groups = [], {}
    if chon:
        print(f'\n[2] Tiếp nhận {len(moi)} hồ sơ chưa OCR' + (f' + {len(lam_lai)} hồ sơ OCR lại' if lam_lai else '')
              + f' → {td["HO_SO"]} (mỗi hồ sơ một thư mục, cạnh hồ sơ đã có)')
        _, entries = ingest.ingest_bo_sung(nguon, td['HO_SO'], chon)
        groups = ingest.group_by_ho_so(entries)
        n_ok = sum(1 for e in entries if e.trang_thai == 'ok')
        print(f'   PDF hợp lệ: {n_ok} → {len(groups)} hồ sơ ({sum(1 for g in groups.values() if g["GCN"] and g["GT"])} đủ GCN+GT)'
              f'; bỏ qua: {sum(1 for e in entries if e.trang_thai == "bo_qua")}; lỗi: {sum(1 for e in entries if e.trang_thai == "loi")}')
        for ln in gom_canh_bao(muc_tiep_nhan(entries)):  # gom theo loại; bản đầy đủ ở manifest → tab của bảng rà soát
            print(ln)
        if muc_tiep_nhan(entries):
            print('   (danh sách đầy đủ: sheet "File bỏ qua - cảnh báo" của bảng rà soát)')
    workers = max(1, args.workers)
    cx_moi = {}                                           # hồ sơ lần này còn trang chưa OCR được → tong_ket 'ho_so_chua_xong'
    if groups:
        rows, stats, ho_so_loi, t0, t1 = ocr_cac_ho_so(groups, td['HO_SO'], out_dir, args.skip_ocr, engine, workers, theo_don_vi=True,
                                                       muc='3', id_dau={m: id_dau[khoa(m)] for m in groups if khoa(m) in id_dau},
                                                       chua_xong=cx_moi)
    else:
        t0 = t1 = datetime.now()
        rows, stats, ho_so_loi = [], {'ho_so': 0, **{x: 0 for x in TRANG_KEYS}}, {}

    print(f'\n[4] Gộp manifest.json + tong_ket.json của phiên {dot}')
    mf_cu = _doc_json(td['MANIFEST']) if td['MANIFEST'].exists() else None
    tk_cu = _doc_json(td['TONG_KET']) if td['TONG_KET'].exists() else None
    nguon_bo = [ingest.ManifestEntry(ten_file=rel, duong_dan='', trang_thai='bo_qua', ly_do=f'{why} (trong thư mục đơn vị, không tiếp nhận)')
                for rel, why in sai]
    nguon_bo += [ingest.ManifestEntry(ten_file=rel, duong_dan='', trang_thai='bo_qua',
                                      ly_do='ZIP trong thư mục đơn vị không được đọc — tải ZIP qua giao diện hoặc giải nén') for rel in zips]
    nguon_bo += [ingest.ManifestEntry(ten_file=rel, duong_dan='', ma_ho_so=ma, trang_thai='bo_qua',
                                      ly_do=f'Hồ sơ đã OCR ở phiên {bo_qua[ma][0]["phien"]}; file khác bản đã OCR — chưa OCR lại '
                                            '(Ép chạy lại để OCR lại cả đơn vị)') for ma, ds in thay.items() for rel in ds]
    js = _json_phien(out_dir, dot, da, k)
    lai_g = [m for m in groups if khoa(m) in {khoa(x) for x in lam_lai}]           # hồ sơ OCR lại lần này
    lan = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'ho_so_moi': len(groups) - len(lai_g), 'ho_so_loi': len(ho_so_loi),
           'da_ocr_bo_qua': len(bo_qua), 'file_khac_bo_qua': len(thay), 'ghi_de': bool(args.ghi_de)}
    if lai_g:
        lan['ho_so_ocr_lai'] = len(lai_g)
    mf = gop_manifest(mf_cu, entries, nguon_bo, dot, don_vi, nguon, env, bo_ma={khoa(m) for m in lam_lai})
    mf['thu_muc'] = str(td['HO_SO'])
    co_mf = {config.khoa_ma_ho_so(m) for m in ingest.group_by_ho_so(_tu_dict(mf['files']))}
    nap, rows_bu, hs_bu = {}, [], []
    try:
        for kh, (thu_muc, doc) in js.items():
            if kh not in co_mf:
                hs = doc()
                if hs:
                    hs_bu.append(hs)
                    mf['files'] += ingest.manifest_to_dicts(_muc_tu_json(hs, thu_muc))
                    nap[kh] = _dong_tu_json(hs)
                    rows_bu += nap[kh]
    except KhoLoi as e:
        raise SystemExit(f'✗ Đọc JSON hồ sơ trên kho để bù manifest: {e}') from None
    if hs_bu:
        lan['bu_tu_json'] = len(hs_bu)
        print(f'   ⚠ {len(hs_bu)} hồ sơ có JSON mà manifest chưa có (lần trước ngắt giữa chừng) — bù từ JSON: '
              + ', '.join(h['ma_ho_so'] for h in hs_bu[:10]) + ('…' if len(hs_bu) > 10 else ''))
    lam = bool(groups or hs_bu)
    if lam:
        mf['lan_chay'].append(lan)
    entries_all = _tu_dict(mf['files'])
    groups_all = ingest.group_by_ho_so(entries_all)
    st = dict(stats)
    for x, v in dem_trang_json(hs_bu).items():
        st[x] = st.get(x, 0) + v
    cx_moi.update({hs['ma_ho_so']: n for hs in hs_bu if (n := trang_chua_xong(hs))})
    # Hồ sơ OCR lại lần này (chưa OCR xong; hoặc bảng / tong_ket còn dòng máy đọc cũ của mã — lần OCR lại trước lỗi hẳn hay bị Dừng sau khi
    # dời _cu_) và hồ sơ đã OCR lại xong ở lần trước bị ngắt (R4-3): ID dòng đầu / lớn nhất đã dùng — dòng cũ (số < id_dau) xét ở [5]
    lai_k, ol_moi = {khoa(m) for m in lam_lai}, {}
    for m in groups:
        d0 = id_dau.get(khoa(m), 1)
        if khoa(m) in lai_k or khoa(m) in lai_tk or d0 > 1:
            ol_moi[m] = {'id_dau': d0, 'id_cuoi': max([d0 - 1] + [_so_id(r['_id']) for r in rows if r['_ma_ho_so'] == m])}
    for m, hs in xong.items():
        d0 = int(hs.get('id_dau') or 1)
        ol_moi[m] = {'id_dau': d0, 'id_cuoi': max([d0 - 1] + [_so_id(r.get('_id')) for r in hs.get('rows') or []])}
    g_k = {khoa(m) for m in groups}
    them = {'don_vi': don_vi}
    if da_lam_bo:                                         # hồ sơ của nguồn không OCR vì đã làm (Biểu 1): {mã: [dòng trong file]}
        them['da_lam_bo_qua'] = {'file': dl.ten, 'ho_so': {ma: [d['dong'] for d in ds] for ma, ds in da_lam_bo.items()}}
    tk = gop_tong_ket(tk_cu, dot, entries_all, groups_all, rows + rows_bu, st, env, t0, t1, ho_so_loi, set(groups),
                      lan if lam else None, them, chua_xong_moi=cx_moi,
                      hs_lam_lai=[hs for m, hs in hs_cu.items() if khoa(m) in g_k], ocr_lai_moi=ol_moi, xong_tu_json=xong)
    ghi_json(td['MANIFEST'], mf)
    ghi_json(td['TONG_KET'], tk)
    print(f'   ✓ {len(groups_all)} hồ sơ trong phiên (thêm {len(groups)}' + (f', bù {len(hs_bu)}' if hs_bu else '') + ')')

    print('\n[5] Nối dòng vào bảng rà soát của phiên (giữ nguyên dòng cũ và mọi chỉnh sửa)')
    # Dòng chờ '<Mã>#0' đặt Loại bỏ: MỌI hồ sơ đã có JSON ở phiên này (không chỉ hồ sơ lỗi ghi trong tong_ket cũ — lần OCR lại thành
    # công mà nối bảng hỏng thì tong_ket đã bỏ mã đó, rà soát RV-8); mỗi bảng chỉ nhận mã thật có dòng '#0' trong bảng đó
    co_json = [m for m in groups_all if config.khoa_ma_ho_so(m) in js and m not in ho_so_loi]
    ghi_chu_lb = f'Đã OCR lại lúc {t1:%H:%M %d/%m/%Y}: xem các dòng máy đọc mới của hồ sơ'
    loi_con = {m: v for m, v in (tk.get('ho_so_loi') or {}).items() if m in groups_all and m not in ho_so_loi}
    cho_cu = [r for m, v in loi_con.items() for r in _dong_ho_so_loi(m, groups_all[m], v, theo_don_vi=True)]
    run_khoa = {config.khoa_ma_ho_so(r['_ma_ho_so']) for r in rows}
    skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                'canh_bao': ' | '.join(e.canh_bao)} for e in entries_all if e.trang_thai != 'ok' or e.canh_bao]
    counts = {ma: (len(d['GCN']), len(d['GT'])) for ma, d in groups_all.items()}
    # Hồ sơ đã OCR lại (tong_ket 'ocr_lai') có JSON hiện hành: dòng máy đọc của lần OCR trước = ID số < id_dau. Không chỉ hồ sơ OCR lại lần
    # này: lần OCR lại xong mà nối bảng hỏng (như RV-8) thì bảng chỉ còn dòng cũ → lần sau bù dòng mới từ JSON; dòng cũ khi đó không còn
    # giá trị máy đọc để so (JSON cũ đọc ở lượt trước) → giữ + ⚠ (R4-1), không đoán là chưa ai sửa
    loi_k = {khoa(m) for m in ho_so_loi}
    lai_hien = {khoa(m): int(v.get('id_dau') or 1) for m, v in (tk.get('ocr_lai') or {}).items() if khoa(m) in js and khoa(m) not in loi_k}
    # Dòng của lần OCR lại đã nối xong ở một lần chạy trước: bảng còn dòng của hồ sơ mà hết dòng mới là người kiểm đã xóa → không bù
    # (22/11/2026: 67 dòng đã xóa của phiên ocr_tam_kieu sống lại sau một lần OCR mới)
    da_noi = {khoa(m) for m, v in (tk.get('ocr_lai') or {}).items() if v.get('da_noi')}
    may_cu = {r['_id']: r for hs in hs_cu.values() for r in _dong_tu_json(hs)}

    def dong_cu(ids, moi_k):
        """Dòng máy đọc của lần OCR trước của hồ sơ đã OCR lại có trong bảng, chỉ hồ sơ có dòng mới vào bảng lượt này (moi_k: OCR lần này
        hoặc bù từ JSON — hồ sơ đã xong từ trước không đọc lại bảng mỗi lần) → {ID: dòng máy đọc cũ (JSON cũ đọc lần này) | None — không
        còn giá trị máy đọc để so: dòng của lần OCR trước nữa, lần trước bị ngắt / nối bảng hỏng → hàm nối giữ dòng đó}."""
        return {i: may_cu.get(i) for i in ids
                if 0 < _so_id(i) < lai_hien.get(khoa(i.rsplit('#', 1)[0]), 0) and khoa(i.rsplit('#', 1)[0]) in moi_k}

    def can_them(ids):
        """Dòng cần có trong một bảng: dòng lần này + dòng chờ của hồ sơ lỗi chưa thử lại + dòng của hồ sơ có JSON mà bảng chưa có dòng
        máy đọc nào của JSON hiện hành (lần trước ngắt trước khi nối; hồ sơ OCR lại chỉ còn dòng của lần trước mà chưa da_noi) — ID đã có
        thì hàm nối tự bỏ. → (dòng, [khóa mã hồ sơ bù])."""
        co = {khoa(m) for m in review.ma_co_dong_may(ids, tu=lambda m: lai_hien.get(khoa(m), 1))}
        co |= da_noi & {khoa(m) for m in review.ma_co_dong_may(ids)}
        bu = []
        for kh, (_, doc) in js.items():
            if kh in co or kh in run_khoa:
                continue
            if kh not in nap:
                hs = doc()
                nap[kh] = _dong_tu_json(hs) if hs else []
            if nap[kh]:
                bu.append(kh)
        return _sap_dong(rows + [r for kh in bu for r in nap[kh]] + cho_cu), bu

    loi_bang = []
    try:
        bang = cac_bang()
        if not bang:
            them, _ = can_them(set())
            noi = write_ra_soat(out_dir, them, entries_all, groups_all)
            print(f'   ✓ Bảng rà soát mới {len(them)} dòng: {noi}')
        for x in bang:
            ten = dd.ten(x.duong_dan) if tren_kho else x.name
            try:
                ids = review.ids_ra_soat_sheets(b, x.id) if tren_kho else review.cac_id_review(x)
                them, bu = can_them(ids)
                cho_loai_bo = [m for m in co_json if review.id_cho_loi(m) in ids]
                dc = dong_cu(ids, run_khoa | set(bu))
                n, n_lb, giu = (review.noi_ra_soat_sheets(b, x.id, them, skipped, counts, cho_loai_bo, ghi_chu_lb, dong_cu=dc) if tren_kho
                                else review.noi_review(x, them, skipped, counts, cho_loai_bo, ghi_chu_lb, backup_dir=td['RA_SOAT_BACKUP'],
                                                       dong_cu=dc))
            except (PermissionError, review.BangDaDoi) as e:
                loi_bang.append(f'{ten}: {e}')
                print(f'   ✗ {ten}: chưa nối được ({e}) — đóng file trong Excel rồi bấm OCR mới lần nữa (chỉ nối dòng còn thiếu)')
                continue
            print(f'   ✓ {ten}: thêm {n} dòng' + (f' (bù {len(bu)} hồ sơ có JSON mà bảng chưa có dòng)' if bu else '')
                  + (f'; {n_lb} dòng "Chưa OCR xong" cũ đặt Loại bỏ (hồ sơ đã OCR lại)' if n_lb else ''))
            giu = sorted(giu, key=lambda i: (i.rsplit('#', 1)[0], _so_id(i)))
            if giu:
                print(f'   ⚠ {ten}: {len(giu)} dòng cũ của hồ sơ OCR lại đã có người rà soát (đổi trạng thái / sửa giá trị / ghi chú) '
                      f'hoặc không còn giá trị máy đọc cũ để so — giữ nguyên: {", ".join(giu[:10])}{"…" if len(giu) > 10 else ""}; xem cả '
                      'dòng cũ lẫn dòng máy đọc mới của hồ sơ, đặt Loại bỏ cho dòng không dùng')
    except KhoLoi as e:
        raise SystemExit(f'✗ Bảng rà soát trên kho: {e} — kết quả OCR và manifest đã ghi; bấm OCR mới lần nữa để nối dòng còn thiếu') from None
    if lai_hien and not loi_bang:
        for m, v in tk['ocr_lai'].items():
            if khoa(m) in lai_hien:
                v['da_noi'] = True
        ghi_json(td['TONG_KET'], tk)

    print('\n' + '=' * 80)
    print(f'✅ HOÀN THÀNH OCR ĐƠN VỊ {don_vi.upper()}: {len(groups) - len(lai_g)} hồ sơ mới'
          + (f', {len(lai_g)} hồ sơ OCR lại' if lai_g else '') + (f' — {len(ho_so_loi)} HỒ SƠ LỖI, CHƯA OCR' if ho_so_loi else '')
          + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'📁 {out_dir}')
    if lai_g:                                             # RV-4: trang luôn lỗi thì mỗi lần bấm đều thử lại — nói rõ đã thử mấy lần
        con = [m for m in lai_g if m in cx_moi]
        loi_lai = [m for m in lai_g if m in ho_so_loi]
        print(f'   OCR lại {len(lai_g)} hồ sơ chưa OCR xong: {len(lai_g) - len(con) - len(loi_lai)} xong hẳn'
              + (f', {len(con)} vẫn còn trang chưa OCR được (' + '; '.join(f'{m}: {cx_moi[m]} trang, đã OCR lại {tk["ocr_lai"][m]["lan"]} lần'
                                                                          for m in con[:10]) + ('; …' if len(con) > 10 else '')
                 + ') — lần sau bấm OCR mới sẽ thử lại' if con else '')
              + (f', {len(loi_lai)} lỗi khi OCR (dòng ✗)' if loi_lai else ''))
    print(f'   Bỏ qua {len(bo_qua)} hồ sơ đã OCR' + (f' ({len(thay)} có file khác bản đã OCR)' if thay else '')
          + f'; phiên {dot} có {len(groups_all)} hồ sơ, {tk["dong_sau_tach"]} dòng người–thửa')
    if groups:
        print(f'⏱ OCR {len(groups)} hồ sơ trong {(t1 - t0).total_seconds() / 60:.1f} phút ({t0:%H:%M:%S} → {t1:%H:%M:%S}, {workers} hồ sơ '
              f'chạy cùng lúc); trang OK {stats["trang_ok"]} (LLM {stats["trang_llm"]}), lỗi {stats["trang_loi"]}'
              + (f'; CHƯA OCR {stats["trang_chua_ocr"]} trang' + (f' ({chuoi_nguyen_nhan(stats["nguyen_nhan"])})' if stats.get('nguyen_nhan') else '')
                 if stats['trang_chua_ocr'] else ''))
    print('   Bước tiếp: trang Rà soát OCR (phiên ' + dot + '), đối chiếu ảnh trong ho_so/<Mã>/, sửa giá trị và đặt "Đã kiểm"; tải thêm hồ sơ '
          'thì bấm OCR mới lần nữa — chỉ hồ sơ chưa OCR / chưa OCR xong được làm')
    print('=' * 80)
    if loi_bang:
        raise SystemExit(f'✗ Chưa nối được dòng vào {len(loi_bang)} bảng rà soát ({"; ".join(loi_bang)}) — kết quả OCR đã lưu; đóng Excel rồi '
                         'bấm OCR mới lần nữa: hồ sơ đã OCR không làm lại, chỉ nối dòng còn thiếu')
    if ho_so_loi:
        ds = list(ho_so_loi)
        roi = [m for m in ds if ho_so_loi[m] == POOL_VO]
        cach = ('Sửa / xin lại file PDF (thay trong thư mục hồ sơ của đơn vị)' if not roi else
                f'{len(roi)} hồ sơ rơi vì tiến trình con bị ngắt (thiếu RAM / lỗi bản địa, thường không phải lỗi file): giảm "Hồ sơ xử lý '
                'song song" (--workers)' + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(roi) < len(ds) else ''))
        dung = [m for m in ds if ho_so_loi[m] == DUNG_SOM]
        if dung:
            cach = (f'{len(dung)} hồ sơ chưa OCR vì Bước 4 ngừng sớm (tài khoản trong 9router mất đăng nhập): {CACH_DUNG_SOM}'
                    + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(dung) < len(ds) else ''))
        raise SystemExit(f'✗ {len(ds)} hồ sơ lỗi khi OCR ({", ".join(ds[:8])}{"…" if len(ds) > 8 else ""}) — xem dòng ✗ ở trên; bảng rà soát '
                         f'có một dòng "Chưa OCR xong" cho mỗi hồ sơ này, các hồ sơ khác rà soát được ngay. {cach} rồi bấm OCR mới lần '
                         'nữa: hồ sơ chưa có kết quả được OCR lại, dòng "Chưa OCR xong" tự đặt Loại bỏ')


# ------------------------------------------------------------------------------------------- OCR đơn ĐKĐĐ chưa có GCN (--loai ddk, 05/11/2026)
THU_MUC_GOC_DDK = '_goc'                         # trong <Mã>/ của nguồn đơn: file quét gốc trước khi tách trang đơn / CCCD
THU_MUC_TAM_DDK = '_tam_ddk'                     # trong ho_so/ của phiên: ảnh trang OCR lần đầu (xóa sau khi tách PDF)


def _ho_so_ddk_trong_nguon(nguon):
    """{tên thư mục con: [file đơn / CCCD (Path)]} của thư mục đơn vị: mỗi thư mục con cấp 1 là một hồ sơ (bỏ tên bắt đầu '_' / '.');
    file là PDF hoặc ảnh (ingest.la_anh), bỏ _goc/ (file gốc đã tách), _anh_da_ghep/ (ảnh đã ghép), file ẩn / khóa Office."""
    out = {}
    if not Path(nguon).is_dir():
        return out
    for d in sorted(p for p in Path(nguon).iterdir() if p.is_dir() and not p.name.startswith(('_', '.'))):
        fs = [p for p in sorted(d.rglob('*'), key=lambda x: [t.casefold() for t in x.relative_to(d).parts])
              if p.is_file() and not p.name.startswith(('.', '~$'))
              and not ({THU_MUC_GOC_DDK, ingest.THU_MUC_ANH_DA_GHEP, ingest.THU_MUC_BO_QUA} & set(p.relative_to(d).parts))
              and (p.suffix.lower() == '.pdf' or ingest.la_anh(p.name))]
        out[d.name] = fs
    return out


def _ma_ddk_cua(ten):
    """Thư mục đã mang mã của luồng đơn (CHUACOGIAY_… hoặc mã tạm DDK_CHUA_RO_…) → so với hồ sơ đã OCR; tên tùy ý → chưa OCR."""
    return don_dkdd.la_ma_ddk(ten) or ten.startswith(don_dkdd.MA_TAM_TIEN_TO)


def _dat_ten_khong_de(dich):
    """Đường dẫn chưa có: dich, dich (2), dich (3)…"""
    dich = Path(dich)
    if not dich.exists():
        return dich
    for n in range(2, 1000):
        x = dich.with_name(f'{dich.stem} ({n}){dich.suffix}')
        if not x.exists():
            return x
    raise OSError(f'Quá nhiều file trùng tên {dich.name}')


def _trang_moi(pdf_moi, tr):
    """PageRead của PDF vừa tách (không OCR lại, không lưu ảnh): kích cỡ trang dựng ở thư mục tạm; văn bản / góc xoay / trạng thái lấy
    từ trang gốc đã OCR (tr: [(PDF gốc, PageRead)] cùng thứ tự)."""
    with tempfile.TemporaryDirectory(prefix='gtdd_anh_', ignore_cleanup_errors=True) as tam:
        rendered = extract.render_pdf(pdf_moi, tam, luu=False)
    out = []
    for (p_no, img, w, h), (_, pr) in zip(rendered, tr):
        out.append(extract.PageRead(file=Path(pdf_moi).name, page=p_no, image=Path(img).name, width=w, height=h, rotation=pr.rotation,
                                    engine=pr.engine, status=pr.status, error=pr.error, text=pr.text, mean_conf=pr.mean_conf,
                                    text_focus=getattr(pr, 'text_focus', '') or ''))
    return out


def _ocr_mot_ho_so_ddk(ten, files, nguon, td, engine, skip_ocr, ma_xa, so_path):
    """Một thư mục hồ sơ đơn → (mã, dòng rà soát, thống kê trang, mục manifest, groups). Trình tự: ảnh → PDF (ingest._ghep_pdf) → OCR
    mọi trang (extract.read_pdf, ảnh tạm ở ho_so/_tam_ddk/) → nhận trang đơn / CCCD theo nội dung → đọc tờ/thửa → mã → tách
    "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" trong thư mục nguồn, file gốc vào _goc/, đổi tên thư mục → tiếp nhận vào ho_so/<Mã>/
    (ingest.ingest_bo_sung) → <Mã>.json như process_ho_so (văn bản OCR dùng lại, không gọi LLM lần hai; không lưu ảnh trang)."""
    nguon, d = Path(nguon), Path(nguon) / ten
    stats = {k: 0 for k in TRANG_KEYS}
    t_start = time.time()
    anh = sorted([f for f in files if ingest.la_anh(f.name)], key=lambda f: ingest._thu_tu_tu_nhien(f.name))
    pdfs = [f for f in files if f.suffix.lower() == '.pdf']
    ghi_chu = []
    if anh:
        dich = _dat_ten_khong_de(d / 'anh_ghep.pdf')
        tam = d / f'.{dich.name}.part'
        n = ingest._ghep_pdf(anh, tam)
        os.replace(tam, dich)
        (d / ingest.THU_MUC_ANH_DA_GHEP).mkdir(exist_ok=True)
        for a in anh:
            os.replace(a, _dat_ten_khong_de(d / ingest.THU_MUC_ANH_DA_GHEP / a.name))
        print(f'   · {ten}: ghép {len(anh)} ảnh → {dich.name} ({n} trang)', flush=True)
        pdfs.append(dich)
    if not pdfs:
        raise ValueError('thư mục không có PDF hay ảnh nào')
    tam_dir = td['HO_SO'] / THU_MUC_TAM_DDK / ingest.ten_thu_muc_ho_so(ten)
    tam_dir.mkdir(parents=True, exist_ok=True)
    print(f'   · {ten}: {len(pdfs)} file, đang đọc…', flush=True)
    trang = []                                        # [(PDF gốc, PageRead)] theo thứ tự file rồi trang
    for pdf in sorted(pdfs, key=lambda f: ingest._thu_tu_tu_nhien(f.name)):
        if skip_ocr:
            pages = [extract.PageRead(file=pdf.name, page=p, image=img, width=w, height=h, status='thieu_engine', engine='none',
                                      error='bỏ qua OCR theo tham số') for p, img, w, h in extract.render_pdf(pdf, tam_dir)]
        else:
            pages = extract.read_pdf(pdf, tam_dir, lang=config.TESSERACT_LANG_GCN, alt_lang=config.TESSERACT_LANG_GCN_ALT, engine=engine)
        trang += [(pdf, pr) for pr in pages]
    don_tr, gt_tr, cur = [], [], None                 # trang không rõ (lỗi, trống) đi theo trang rõ liền trước; chưa có → trang đơn
    for pdf, pr in trang:
        lt = don_dkdd.loai_trang(pr.text) if pr.status == 'ok' else ''
        if lt == 'DON':
            cur = don_tr
        elif lt == 'GT':
            cur = gt_tr
        elif cur is None:
            cur = don_tr
        cur.append((pdf, pr))
    try:
        return _hoan_tat_ho_so_ddk(ten, d, pdfs, don_tr, gt_tr, nguon, td, ma_xa, so_path, ghi_chu, stats, t_start)
    finally:
        shutil.rmtree(tam_dir, ignore_errors=True)


def _hoan_tat_ho_so_ddk(ten, d, pdfs, don_tr, gt_tr, nguon, td, ma_xa, so_path, ghi_chu, stats, t_start):
    """Phần sau OCR của một hồ sơ đơn (dùng chung với --phan-tich-lai, 06/11/2026): đọc tờ/thửa trên trang đơn don_tr → mã (không đọc được
    → mã tạm; thư mục đã mang mã tạm thì giữ) → tách "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" từ pdfs trong thư mục nguồn d (pdfs vào _goc/),
    đổi tên thư mục → tiếp nhận vào ho_so/<Mã>/, dựng ảnh trang, <Mã>.json. → (mã, dòng, thống kê, mục manifest, groups)."""
    don0 = don_dkdd.parse_don_pages([pr for _, pr in don_tr])
    ma = don_dkdd.ma_tu_don(ma_xa, don0)                       # thửa đầu có đủ tờ + thửa (bảng có thể bỏ trống ô Tờ)
    if not ma:
        ma = ten if ten.startswith(don_dkdd.MA_TAM_TIEN_TO) else don_dkdd.ma_tam(ten)
    else:
        dich_tm = nguon / ingest.ten_thu_muc_ho_so(ma)
        if dich_tm.exists() and dich_tm.resolve() != d.resolve():
            cu = ma
            ma = _dat_ten_khong_de(dich_tm).name
            ghi_chu.append(f'Trùng tờ-thửa với hồ sơ {cu} đã có (thư mục {dich_tm.name}): mã hồ sơ đặt "{ma}" — kiểm tra hai hồ sơ, '
                           'đặt Loại bỏ cho hồ sơ không dùng')
    ten_tm = ingest.ten_thu_muc_ho_so(ma)
    # Tách PDF theo loại trang ngay trong thư mục nguồn (ghi .part rồi mới dời file gốc để tên đích trùng tên gốc không đè nhau)
    part = {}
    for loai, tr in (('GCN', don_tr), ('GT', gt_tr)):
        if tr:
            part[loai] = (d / f'.{ten_tm} - {loai}.pdf.part', d / f'{ten_tm} - {loai}.pdf')
            don_dkdd.ghi_pdf_trang([(pdf, pr.page) for pdf, pr in tr], part[loai][0])
    goc = d / THU_MUC_GOC_DDK
    goc.mkdir(exist_ok=True)
    for pdf in pdfs:
        os.replace(pdf, _dat_ten_khong_de(goc / pdf.name))
    for loai, (p_tam, p_dich) in part.items():
        os.replace(p_tam, p_dich)
    if d.name != ten_tm:
        if (nguon / ten_tm).exists():
            ghi_chu.append(f'Không đổi được tên thư mục "{d.name}" thành "{ten_tm}" (đã có thư mục cùng tên): giữ tên cũ')
        else:
            os.replace(d, nguon / ten_tm)
            d = nguon / ten_tm
    rels = [f'{d.name}/{p_dich.name}' for _, p_dich in part.values()]
    _, entries = ingest.ingest_bo_sung(nguon, td['HO_SO'], rels)
    groups = ingest.group_by_ho_so(entries)
    docs = groups.get(ma) or {'GCN': [], 'GT': []}
    if not groups:
        raise ValueError('không tiếp nhận được PDF đã tách: ' + '; '.join(f'{e.ten_file}: {e.ly_do}' for e in entries if e.ly_do))
    pages_dir = ingest.thu_muc_ho_so_ket_qua(td['DOT'], ma)        # = ho_so/<Mã>/ của phiên (cạnh bản sao PDF)
    pages_dir.mkdir(parents=True, exist_ok=True)
    ho_so = {'ma_ho_so': ma, 'loai_ho_so': don_dkdd.LOAI_HO_SO, 'ma_xa': ma_xa, 'thu_muc_nguon': d.name, 'documents': [], 'people': [],
             'certificate': None, 'don': None, 'rows': [], 'issues': []}
    loi_trang, gt_cards, gt_pages_n, don_pages = [], [], 0, []
    for loai, tr in (('GCN', don_tr), ('GT', gt_tr)):
        e = (docs.get(loai) or [None])[0]
        if not tr or e is None:
            continue
        pages = _trang_moi(td['HO_SO'] / e.duong_dan, tr)
        for pr in pages:
            stats['trang_ok' if pr.status == 'ok' else 'trang_thieu_engine' if pr.status == 'thieu_engine' else 'trang_loi'] += 1
            if pr.status == 'ok' and pr.engine != 'text-layer':
                stats['trang_tesseract' if pr.engine.startswith('tesseract') else 'trang_llm'] += 1
            if pr.engine == 'text-layer':
                stats['trang_text_layer'] += 1
            if llm_ocr.is_quota_error(pr.error):
                stats['trang_het_han_muc'] += 1
            if pr.status == 'loi':
                stats['trang_chua_ocr'] += 1
                loi_trang.append(pr.error or '')
        ho_so['documents'].append({
            'file': e.ten_file, 'loai': loai, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten,
            'pages': [{'page': p.page, 'image': p.image, 'engine': p.engine, 'status': p.status, 'rotation': p.rotation,
                       'mean_conf': p.mean_conf, 'error': p.error, 'text': p.text, 'text_alt': None, 'text_focus': p.text_focus or None}
                      for p in pages]})
        if loai == 'GT':
            gt_pages_n = len(pages)
            for pr in pages:
                gt_cards += extract.parse_gt_page(pr)
        else:
            don_pages = pages
    if loi_trang:
        print(dong_loi_ho_so(ma, loi_trang, sum(len(x['pages']) for x in ho_so['documents'])), flush=True)
        stats['nguyen_nhan'] = dict(Counter(llm_ocr.nguyen_nhan(x) for x in loi_trang))
    files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': gt_pages_n}
    rows = _ket_qua_ddk(ho_so, ma, don_pages, gt_cards, files, ghi_chu, ma_xa, so_path, pages_dir)
    stats['giay'] = round(time.time() - t_start, 1)
    return ma, rows, stats, entries, groups


def _ket_qua_ddk(ho_so, ma, don_pages, gt_cards, files, ghi_chu, ma_xa, so_path, pages_dir):
    """Đọc trường đơn (trên trang đã đánh số theo PDF đã tách — nguồn ô trỏ đúng file / trang), ghép thẻ CCCD, dựng dòng rà soát, ghi
    <Mã>.json vào pages_dir. ghi_chu: ghi chú thêm vào mọi dòng (trùng tờ-thửa, không đổi được tên thư mục). → rows."""
    don = don_dkdd.parse_don_pages(don_pages)
    persons, orphans = extract.merge_cards(gt_cards)
    rows, issues = don_dkdd.build_rows_don(ma, don, persons, orphans, files, ma_xa)
    khop_so = don_dkdd.doi_chieu_so(rows, so_path)
    for n, r in enumerate(rows, 1):
        r['_id'] = f'{ma}#{n}'
        r['_issues'] += ghi_chu
        r['_phan_loai'] = validate.classify(r)
    _loi_note(ho_so['documents'], rows, issues, True)
    ho_so.update({'people': persons, 'gt_orphans': orphans, 'don': don, 'rows': rows, 'issues': issues + ghi_chu, 'khop_so': khop_so})
    ghi_json(pages_dir / f'{safe_stem(ma)}.json', review.sach_sau(extract.to_jsonable(ho_so)))
    return rows


GHI_CHU_GIU_DDK = ('Trùng tờ-thửa với hồ sơ', 'Không đổi được tên thư mục')     # ghi chú đặt lúc tách hồ sơ, --phan-tich-lai giữ lại


def reparse_ddk(td):
    """--phan-tich-lai cho phiên đơn ĐKĐĐ (06/11/2026, sau lượt đơn quét thật đầu tiên 93/99 hồ sơ ra mã tạm vì bộ đọc đòi dấu ";"): đọc
    lại tờ/thửa, thẻ CCCD, dòng rà soát từ văn bản đã OCR trong JSON — không gọi LLM. Hồ sơ mà tờ-thửa đọc ra mã KHÁC mã đang có (mã tạm
    nay đọc được; tờ/thửa đọc khác) → tách lại PDF trong thư mục nguồn theo mã mới (PDF đã tách cũ vào _goc/), đổi tên thư mục nguồn,
    ho_so/<mã cũ>/ của phiên dời vào _cu_phan_tich_lai_<giờ>/ho_so/, mục manifest của mã cũ thay bằng mục mới (_hoan_tat_ho_so_ddk —
    trùng tờ-thửa với hồ sơ đã có vẫn ra " (2)"); hồ sơ giữ mã (kể cả vẫn mã tạm) chỉ ghi lại JSON. Bảng rà soát mới như reparse_batch
    (bảng cũ không đổi; dòng của mã cũ mang ID cũ nên bảng cũ không dùng tiếp được cho hồ sơ đổi mã). tong_ket.json không tính lại.
    → (bảng, số dòng, {'doi': [(mã cũ, mã mới)], 'tam': [mã tạm còn lại], 'loi': {mã: lý do}})."""
    mf = _doc_json(td['MANIFEST']) or {}
    nguon = Path(mf.get('nguon') or '')
    if not nguon.is_dir():
        raise SystemExit(f'✗ --phan-tich-lai: không thấy thư mục nguồn đơn của phiên ({nguon}) — manifest.json ghi "nguon"')
    ma_xa = (_doc_json(td['TONG_KET']) or {}).get('ma_xa') or config.doc_ma_xa()
    so_path = config.can_dia_ban()['THEO_DOI_PATH']
    cu_dir = td['DOT'] / f'_cu_phan_tich_lai_{datetime.now().strftime("%Y%m%d_%H%M%S")}' / 'ho_so'
    rows_all, entries_moi, bo_ma, doi, tam, loi = [], [], set(), [], [], {}
    for p in ingest.tim_json_ho_so(td['DOT']):
        hs = _doc_json(p)
        if not hs or hs.get('loai_ho_so') != don_dkdd.LOAI_HO_SO:
            continue
        ma_cu = hs['ma_ho_so']
        ten = hs.get('thu_muc_nguon') or ''
        d = nguon / ten
        don_tr, gt_tr, pdfs, thieu = [], [], [], ''
        for doc in hs['documents']:
            pdf = d / doc['file']
            if not pdf.is_file():
                thieu = f'không thấy {pdf}'
                break
            pdfs.append(pdf)
            for pg in doc['pages']:
                pr = extract.PageRead(file=doc['file'], page=pg['page'], image=pg.get('image', ''), rotation=pg.get('rotation', 0),
                                      engine=pg.get('engine', ''), status=pg.get('status', ''), error=pg.get('error', ''),
                                      text=unicodedata.normalize('NFC', pg.get('text') or ''), mean_conf=pg.get('mean_conf') or 0.0)
                pr.text_focus = unicodedata.normalize('NFC', pg.get('text_focus') or '')
                (don_tr if doc['loai'] == 'GCN' else gt_tr).append((pdf, pr))
        if thieu or not d.is_dir():
            loi[ma_cu] = thieu or f'không thấy thư mục nguồn {d}'
            print(f'   ✗ {ma_cu}: {loi[ma_cu]} — giữ nguyên', flush=True)
            continue
        ma_moi = don_dkdd.ma_tu_don(ma_xa, don_dkdd.parse_don_pages([pr for _, pr in don_tr]))
        if not ma_moi or don_dkdd.tach_ma(ma_moi) == don_dkdd.tach_ma(ma_cu):
            ghi_chu = [x for x in hs.get('issues') or [] if x.startswith(GHI_CHU_GIU_DDK)]
            files = {'GCN': [x['file'] for x in hs['documents'] if x['loai'] == 'GCN'],
                     'GT': [x['file'] for x in hs['documents'] if x['loai'] == 'GT'], '_gt_pages': len(gt_tr)}
            gt_cards = [c for _, pr in gt_tr for c in extract.parse_gt_page(pr)]
            rows = _ket_qua_ddk(hs, ma_cu, [pr for _, pr in don_tr], gt_cards, files, ghi_chu, ma_xa, so_path, p.parent)
            if ma_cu.startswith(don_dkdd.MA_TAM_TIEN_TO):
                tam.append(ma_cu)
            print(f'   • {ma_cu}: {len(rows)} dòng thửa (giữ mã)', flush=True)
        else:
            cu_dir.mkdir(parents=True, exist_ok=True)
            os.replace(p.parent, cu_dir / p.parent.name)
            stats = {k: 0 for k in TRANG_KEYS}
            try:
                ma, rows, _, entries, _ = _hoan_tat_ho_so_ddk(ten, d, pdfs, don_tr, gt_tr, nguon, td, ma_xa, so_path, [], stats, time.time())
            except Exception as e:  # noqa: BLE001 — một hồ sơ tách lại lỗi (PDF không tách được, file đang mở) không dừng cả lượt (11/11/2026)
                os.replace(cu_dir / p.parent.name, p.parent)          # trả kết quả cũ về ho_so/: manifest + bảng mới vẫn có hồ sơ này
                loi[ma_cu] = f'không tách lại được ({type(e).__name__}: {e})'
                print(f'   ✗ {ma_cu}: {loi[ma_cu]} — giữ nguyên mã cũ', flush=True)
                continue
            bo_ma.add(config.khoa_ma_ho_so(ma_cu))
            entries_moi += entries
            doi.append((ma_cu, ma))
            print(f'   • {ma_cu} → {ma}: {len(rows)} dòng thửa (tách lại PDF, đổi tên thư mục)', flush=True)
        rows_all += rows
    rows_all.sort(key=lambda r: (r['_ma_ho_so'], int(r['_id'].rsplit('#', 1)[1])))
    lan = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'loai': don_dkdd.LOAI_HO_SO, 'phan_tich_lai': True, 'doi_ma': len(doi)}
    mf = gop_manifest(mf, entries_moi, [], mf.get('dot') or td['DOT'].name, mf.get('don_vi') or '', nguon, mf.get('moi_truong'), lan=lan,
                      bo_ma=bo_ma)
    mf['thu_muc'], mf['loai'] = str(td['HO_SO']), don_dkdd.LOAI_HO_SO
    ghi_json(td['MANIFEST'], mf)
    entries_tat = _tu_dict(mf['files'])
    target = config.bang_ra_soat(td['DOT'])
    if target.exists():
        target = td['DOT'] / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_ra_soat(td['DOT'], rows_all, entries_tat, ingest.group_by_ho_so(entries_tat), target)
    return target, len(rows_all), {'doi': doi, 'tam': tam, 'loi': loi}


def ocr_don_dkdd(args, td, env):
    """--loai ddk (docstring đầu file): [0] liệt kê thư mục hồ sơ trong dau_vao/bieu_mau_da_ky/<thôn>/, [1] bỏ thư mục đã mang mã và đã
    có JSON ở phiên nào của địa bàn (config.ho_so_da_ocr; --ghi-de làm lại hết), [2] từng hồ sơ: OCR, nhận trang, đặt mã, tách PDF, đổi
    tên thư mục, JSON (_ocr_mot_ho_so_ddk — một hồ sơ lỗi không dừng lượt, thư mục giữ tên cũ để lần sau làm lại), [3] gộp manifest +
    tong_ket, [4] nối dòng vào bảng rà soát của phiên ddk_<thôn>. Chỉ trên máy (người dùng bỏ Drive 01/11/2026)."""
    import kho
    if kho.tren_kho():
        raise SystemExit('✗ --loai ddk: OCR đơn đăng ký chưa chạy trên kho Drive — chạy trên máy (KHO_BACKEND=local)')
    ma_xa = config.doc_ma_xa()
    if not ma_xa:
        raise SystemExit('✗ Địa bàn chưa khai mã xã (mã đơn vị hành chính cấp xã, 5 chữ số — Cẩm Lý 07519): '
                         f'{config.cau_khai_dia_ban("ma_xa")}, rồi chạy lại — mã hồ sơ CHUACOGIAY_<mã xã>_<tờ>_<thửa> cần mã này')
    don_vi, dot, out_dir = args.don_vi, args.dot, td['DOT']
    nguon = Path(args.source) if args.source else config.thu_muc_nguon_ddk(don_vi)
    chu_phien = config.don_vi_khac_cua_phien(td, don_vi)
    if chu_phien:
        raise SystemExit(f'✗ Phiên {dot} đang là phiên của đơn vị "{chu_phien}" — đơn vị "{don_vi}" ra cùng mã phiên (tên chỉ khác dấu / ký '
                         f'tự): dừng, không OCR. Đổi tên một thôn cho khác chữ ({config.cau_khai_dia_ban("thon")}), hoặc --dot <mã phiên khác>')
    print(f'   Đơn vị: {don_vi} — đơn ĐKĐĐ + CCCD ở {nguon}; mã xã {ma_xa}')
    print('\n[0] Liệt kê hồ sơ đơn trong thư mục đơn vị (mỗi hồ sơ một thư mục con)')
    if nguon.is_file():
        raise SystemExit('✗ --loai ddk: nguồn phải là thư mục của đơn vị, mỗi hồ sơ một thư mục con')
    tat = _ho_so_ddk_trong_nguon(nguon)
    roi = [p.name for p in nguon.iterdir() if p.is_file() and not p.name.startswith(('.', '~$'))] if nguon.is_dir() else []
    if roi:
        print(f'   ⚠ {len(roi)} file nằm rời ngay trong thư mục đơn vị, không thuộc hồ sơ nào — bỏ qua: {_vi_du(roi)} (mỗi hồ sơ một thư mục con)')
    rong = [t for t, fs in tat.items() if not fs]
    if rong:
        print(f'   ⚠ {len(rong)} thư mục không có PDF / ảnh — bỏ qua: {_vi_du(rong)}')
    ho_so = {t: fs for t, fs in tat.items() if fs}
    print(f'   Nguồn có {len(ho_so)} thư mục hồ sơ ({sum(len(v) for v in ho_so.values())} file)')

    print('\n[1] Đối chiếu với hồ sơ đã OCR của địa bàn (mọi phiên)')
    khoa = config.khoa_ma_ho_so
    co_ma = [t for t in ho_so if _ma_ddk_cua(t)]
    da = {} if args.ghi_de or not co_ma else config.ho_so_da_ocr(chi_ma=co_ma)
    if args.ghi_de:
        print('   --ghi-de (Ép chạy lại): OCR lại MỌI hồ sơ của đơn vị')
    bo_qua = {t: da[khoa(t)] for t in co_ma if khoa(t) in da}
    moi = {t: fs for t, fs in ho_so.items() if t not in bo_qua}
    theo_phien = {}
    for t, d in bo_qua.items():
        theo_phien.setdefault(', '.join(dict.fromkeys([x['phien'] for x in d])), []).append(t)
    for p, mas in theo_phien.items():
        print(f'   • {len(mas)} hồ sơ đã OCR ở phiên {p} — bỏ qua: {_vi_du(mas, 30)}')
    print(f'   → {len(moi)} hồ sơ chưa OCR' + (f': {_vi_du(list(moi), 30)}' if moi else ''))
    if not moi:
        print('\n' + '=' * 80)
        print(f'✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR (đơn vị {don_vi}; đặt mỗi hồ sơ đơn + CCCD vào một thư mục con trong {nguon} rồi chạy lại)')
        print('=' * 80)
        return
    engine = chon_engine(args.engine, env, kiem_mang=not args.skip_ocr)
    cu = config.ket_qua_ocr_cu(td)
    if args.ghi_de and cu:
        try:
            cu_dir = chuyen_ket_qua_cu(td, cu)
        except OSError as e:
            raise SystemExit(f'✗ --ghi-de: {e}')
        print(f'   ⚠ --ghi-de: kết quả OCR cũ ({", ".join(x.name for x in cu)}) đã chuyển vào {cu_dir.name}/ — xóa tay khi chắc không cần')
    out_dir.mkdir(parents=True, exist_ok=True)
    td['HO_SO'].mkdir(parents=True, exist_ok=True)
    so_path = config.can_dia_ban()['THEO_DOI_PATH']

    print(f'\n[2] OCR {len(moi)} hồ sơ đơn — nhận trang đơn / CCCD theo nội dung, đặt mã CHUACOGIAY_{ma_xa}_<tờ>_<thửa>, tách PDF trong nguồn')
    t0 = datetime.now()
    rows_all, entries_all, groups_all, ho_so_loi, cx_moi, ma_tam, trung = [], [], {}, {}, {}, [], []
    stats = {'ho_so': 0, **{k: 0 for k in TRANG_KEYS}}
    nn_tong = Counter()
    for i, (ten, fs) in enumerate(moi.items(), 1):
        try:
            ma, rows, st, entries, groups = _ocr_mot_ho_so_ddk(ten, fs, nguon, td, engine, args.skip_ocr, ma_xa, so_path)
        except Exception as e:  # noqa: BLE001 — một hồ sơ lỗi không dừng cả lượt; thư mục giữ tên cũ, lần sau làm lại
            ho_so_loi[ten] = f'{type(e).__name__}: {e}'
            print(f'   ✗ [{i}/{len(moi)}] {ten}: lỗi khi OCR — {ho_so_loi[ten]}', flush=True)
            continue
        giay = st.pop('giay', 0.0)
        nn_tong.update(st.pop('nguyen_nhan', None) or {})
        if st.get('trang_loi', 0) + st.get('trang_thieu_engine', 0):
            cx_moi[ma] = st.get('trang_loi', 0) + st.get('trang_thieu_engine', 0)
        for k, v in st.items():
            stats[k] += v
        stats['ho_so'] += 1
        rows_all += rows
        entries_all += entries
        groups_all.update(groups)
        if ma.startswith(don_dkdd.MA_TAM_TIEN_TO):
            ma_tam.append(ma)
        if don_dkdd.la_ma_ddk(ma) and ma.endswith(')'):
            trung.append(ma)
        n_issue = len({x for r in rows for x in r['_issues']})
        print(f'   • [{i}/{len(moi)}] {ten}' + (f' → {ma}' if ma != ten else '') + f': {len(rows)} dòng thửa; vấn đề: {n_issue}'
              f'  ({giay:.0f} s, tổng {(datetime.now() - t0).total_seconds() / 60:.1f} phút)', flush=True)
    t1 = datetime.now()
    stats['nguyen_nhan'] = dict(nn_tong)
    rows_all.sort(key=lambda r: (r['_ma_ho_so'], int(r['_id'].rsplit('#', 1)[1])))

    print(f'\n[3] Gộp manifest.json + tong_ket.json của phiên {dot}')
    mf_cu = _doc_json(td['MANIFEST']) if td['MANIFEST'].exists() else None
    tk_cu = _doc_json(td['TONG_KET']) if td['TONG_KET'].exists() else None
    lan = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'loai': don_dkdd.LOAI_HO_SO, 'ho_so_moi': len(groups_all),
           'ho_so_loi': len(ho_so_loi), 'da_ocr_bo_qua': len(bo_qua), 'ghi_de': bool(args.ghi_de)}
    mf = gop_manifest(mf_cu, entries_all, [], dot, don_vi, nguon, env, lan=lan if groups_all else None)
    mf['thu_muc'], mf['loai'] = str(td['HO_SO']), don_dkdd.LOAI_HO_SO
    entries_tat = _tu_dict(mf['files'])
    groups_tat = ingest.group_by_ho_so(entries_tat)
    tk = gop_tong_ket(tk_cu, dot, entries_tat, groups_tat, rows_all, stats, env, t0, t1, ho_so_loi, set(groups_all),
                      lan if groups_all else None, {'don_vi': don_vi, 'loai': don_dkdd.LOAI_HO_SO, 'ma_xa': ma_xa}, chua_xong_moi=cx_moi)
    ghi_json(td['MANIFEST'], mf)
    ghi_json(td['TONG_KET'], tk)
    print(f'   ✓ {len(groups_tat)} hồ sơ trong phiên (thêm {len(groups_all)})')

    print('\n[4] Nối dòng vào bảng rà soát của phiên (giữ nguyên dòng cũ và mọi chỉnh sửa)')
    skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                'canh_bao': ' | '.join(e.canh_bao)} for e in entries_tat if e.trang_thai != 'ok' or e.canh_bao]
    counts = {ma: (len(d['GCN']), len(d['GT'])) for ma, d in groups_tat.items()}
    bang = config.cac_bang_ra_soat(out_dir)
    loi_bang = []
    if not bang:
        noi = write_ra_soat(out_dir, rows_all, entries_tat, groups_tat)
        print(f'   ✓ Bảng rà soát mới {len(rows_all)} dòng: {noi}')
    for x in bang:
        try:
            n, *_ = review.noi_review(x, rows_all, skipped, counts, backup_dir=td['RA_SOAT_BACKUP'])
        except (PermissionError, review.BangDaDoi) as e:
            loi_bang.append(f'{x.name}: {e}')
            print(f'   ✗ {x.name}: chưa nối được ({e}) — đóng file trong Excel rồi bấm OCR mới lần nữa (chỉ nối dòng còn thiếu)')
            continue
        print(f'   ✓ {x.name}: thêm {n} dòng')

    print('\n' + '=' * 80)
    print(f'✅ HOÀN THÀNH OCR ĐƠN ĐKĐĐ ĐƠN VỊ {don_vi.upper()}: {len(groups_all)} hồ sơ mới'
          + (f' — {len(ho_so_loi)} HỒ SƠ LỖI, CHƯA OCR' if ho_so_loi else '') + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'📁 {out_dir}')
    if ma_tam:
        print(f'   ⚠ {len(ma_tam)} hồ sơ chưa đọc được tờ / thửa trên đơn (mã tạm, C trống): {_vi_du(ma_tam, 20)} — ở trang Rà soát điền T/U '
              'rồi Lưu, C tự thành CHUACOGIAY_…; thư mục nguồn mang mã tạm (tên cũ nằm trong mã)')
    if trung:
        print(f'   ⚠ {len(trung)} hồ sơ trùng tờ-thửa với hồ sơ đã có: {_vi_du(trung, 20)} — kiểm tra, đặt Loại bỏ cho hồ sơ không dùng')
    print(f'   Bỏ qua {len(bo_qua)} hồ sơ đã OCR; phiên {dot} có {len(groups_tat)} hồ sơ, {tk["dong_sau_tach"]} dòng người–thửa')
    if groups_all:
        print(f'⏱ OCR {len(groups_all)} hồ sơ trong {(t1 - t0).total_seconds() / 60:.1f} phút ({t0:%H:%M:%S} → {t1:%H:%M:%S}); trang OK '
              f'{stats["trang_ok"]} (LLM {stats["trang_llm"]}, text layer {stats["trang_text_layer"]}), lỗi {stats["trang_loi"]}'
              + (f'; CHƯA OCR {stats["trang_chua_ocr"]} trang ({chuoi_nguyen_nhan(nn_tong)})' if stats['trang_chua_ocr'] else ''))
    print(f'   Bước tiếp: trang Rà soát OCR (phiên {dot}) — đối chiếu ảnh đơn và CCCD, sửa T/U nếu máy đọc sai (C đổi theo), đặt "Đã kiểm"; '
          'Bước 5 xuất BIEU 01 (Loại 5) kèm thư mục hồ sơ <C>-GCN.pdf / <C>-GT.pdf')
    print('=' * 80)
    if loi_bang:
        raise SystemExit(f'✗ Chưa nối được dòng vào {len(loi_bang)} bảng rà soát ({"; ".join(loi_bang)}) — kết quả OCR đã lưu; đóng Excel rồi '
                         'bấm OCR mới lần nữa')
    if ho_so_loi:
        raise SystemExit(f'✗ {len(ho_so_loi)} hồ sơ lỗi khi OCR ({_vi_du(list(ho_so_loi), 8)}) — xem dòng ✗ ở trên; thư mục giữ tên cũ, sửa / '
                         'xin lại file rồi bấm OCR mới lần nữa')


if __name__ == '__main__':
    main()
