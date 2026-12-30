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
  trước khi dọn) được xóa khi bắt đầu lần chạy sau (config.clean_leftover_temp_folders — cũ hơn 1 giờ, 12/11/2026).
  ra_soat.xlsx             bảng rà soát cho người kiểm (ocr/review.py)
  tong_ket.json            thống kê: số trang theo engine, số dòng đủ C/D/I/J, môi trường
  Số đếm lời gọi model OCR (28/11/2026, chỉ đo — llm_ocr.record_call / dem_goi): khóa 'llm' {goi, loi, khong_ro, anh, token_vao, token_ra,
  token_tong, token_nho_dem, giay, theo_model} ở ho_so/<Mã>/<Mã>.json (của hồ sơ), tong_ket.json (cộng dồn cả phiên) và từng mục
  'lan_chay' (của lần chạy đó); cuối lượt OCR in một dòng "· Model OCR: … lời gọi …; token vào …, ra …, tổng … — trung bình … token/hồ
  sơ". Số đếm của tiến trình con (--workers) về cha cùng thống kê trang; hồ sơ ném lỗi giữa chừng vẫn được cộng (_count_llm). Không ghi
  câu lệnh / chữ trả lời, không quy ra tiền. --chi-tao-ra-soat dựng lại tong_ket.json thì không có 'llm' (số của từng hồ sơ còn trong JSON).

OCR theo đơn vị (--don-vi "<tổ dân phố / xóm | phường/xã>", người dùng chốt 29/10/2026 — giao diện luôn chạy kiểu này):
  phiên = dot/ocr_<tên đơn vị dạng mã> (config.ocr_session_of), nguồn = dau_vao/ho_so_quet/<tên đơn vị>/ (config.ocr_source_folder)
  khi không truyền --dot / --source. Hồ sơ tải thêm bao nhiêu lần cũng vào nguồn đó; mỗi lần chạy CHỈ OCR hồ sơ chưa có kết quả
  (JSON hồ sơ) ở phiên này hay bất kỳ phiên cũ nào của địa bàn (config.ocr_done_dossier, đối chiếu theo Mã) — hồ sơ đã OCR in rõ "đã OCR ở
  phiên …" rồi bỏ qua; hồ sơ đã OCR mà nguồn có PDF khác bản đã OCR → bỏ qua + cảnh báo. Dòng của hồ sơ mới NỐI vào mọi bảng rà soát
  của phiên (ra_soat.xlsx / ra_soat_moi_*), giữ nguyên dòng cũ và mọi chỉnh sửa; manifest.json + tong_ket.json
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
  ghi (config.other_unit_of_session). ZIP nằm trong thư mục đơn vị không được đọc (tải ZIP qua giao diện: tự giải nén vào thư mục
  đơn vị).

OCR đơn đăng ký đất đai chưa có GCN (--don-vi <thôn> --loai ddk, người dùng chốt 05/11/2026 — ocr/don_dkdd.py):
  nguồn = dau_vao/bieu_mau_da_ky/<thôn>/ (config.dkdd_source_folder), mỗi hồ sơ MỘT THƯ MỤC CON tên tùy ý chứa đơn ĐKĐĐ đã ký + CCCD
  (PDF hoặc ảnh, tên file tùy ý); phiên riêng dot/ddk_<thôn> (config.dkdd_session_of). Máy OCR mọi trang, nhận trang nào là đơn / là
  CCCD theo nội dung (don_dkdd.page_type), đọc tờ / thửa trên đơn rồi đặt mã hồ sơ CHUACOGIAY_<mã xã>_<tờ>_<thửa> (mã xã của địa bàn:
  data/<tỉnh>/<xã>/dia_ban.json — thiếu thì dừng), tách thành "<Mã> - GCN.pdf" (trang đơn) + "<Mã> - GT.pdf" (trang CCCD) ngay trong
  thư mục nguồn (file gốc dời vào <Mã>/_goc/), đổi tên thư mục thành <Mã>; không đọc được tờ/thửa → mã tạm DDK_CHUA_RO_<tên thư mục>
  (thư mục cũng đổi theo mã tạm để lần sau không OCR lại; C trống — người kiểm điền T/U ở trang Rà soát, C tự tính); trùng tờ-thửa
  với hồ sơ đã có → mã thêm " (2)". Dòng rà
  soát theo cột BIEU 01 (don_dkdd.build_application_rows: H/I/J/K/L theo CCCD, T/U tờ thửa trên đơn, V/W trống, AY Loại 5, mỗi thửa của đơn
  nhiều thửa một dòng), đối chiếu sổ theo dõi Bước 2 (cảnh báo). Thư mục đã mang mã và đã có JSON ở phiên nào của địa bàn thì bỏ qua
  (--ghi-de OCR lại hết); hồ sơ lỗi khi OCR giữ tên thư mục cũ, lần sau làm lại.
  Lệnh cũ --dot X --source Y (không --don-vi) giữ hành vi cũ: phiên đã có kết quả thì từ chối trừ khi --ghi-de.

Engine OCR (--engine, mặc định config.OCR_ENGINE):
  llm        Gemini/OpenAI qua config.LLM_PROVIDERS (9router cục bộ chuyển tiếp) — ảnh rời máy, người dùng đã
             xác nhận 22/10/2026; hết hạn mức/lỗi thì chuyển nhà cung cấp kế tiếp trong LLM_PROVIDERS (hiện một combo
             9router); hết nhà cung cấp thì trang ghi "chưa OCR" — Tesseract đang tắt, không dự phòng.
             Chỉ chạy ở máy có 9router (28/10/2026): trước khi nhận hồ sơ nào, choose_engine gọi GET <base_url>/models
             (llm_ocr.check_connection, 3 s, không gửi ảnh); không có khóa hoặc không gọi được → dừng ✗ (Tesseract tắt).
             Rồi MỘT yêu cầu thử chỉ chữ (llm_ocr.test_model, 31/10/2026 — /models đạt cả khi tài khoản phía sau combo mất đăng
             nhập): tài khoản 9router mất đăng nhập / khóa sai / hết hạn mức → dừng ✗ trước khi tiếp nhận; lỗi khác chỉ ⚠, vẫn chạy.
             --skip-ocr không kiểm.
  tesseract  chỉ cục bộ, không gửi gì ra ngoài.
Tọa độ ô trên ảnh (08/11/2026, ocr/toa_do.py — RapidOCR, PP-OCR của Paddle chạy onnxruntime, phụ thuộc TÙY CHỌN): có thư viện thì mỗi
  hồ sơ vừa OCR xong được tính khung dòng ở MỘT luồng nền của tiến trình chính (_province_frame, không làm chậm LLM) → JSON ghi
  documents[].pages[].khung và rows[]._fields_src[cột].bbox (0–1); trang Rà soát vẽ khung đỏ đúng ô khi bấm ô form, thiếu thì dải ước
  lượng. Một RapidOCR cho cả lượt (10/11/2026; trước đó mỗi tiến trình con một bản, --workers 16 = 16 model × 8 luồng onnxruntime, CPU
  95 %): GPU khi cài onnxruntime-directml (card bất kỳ, gói phát hành có sẵn) hay onnxruntime-gpu (NVIDIA), không thì CPU tối đa toa_do.max_threads() luồng (nửa số luồng CPU). --toa-do: chỉ tính tọa
  độ cho mọi hồ sơ đã OCR của phiên (song song min(--workers, toa_do.max_processes()) tiến trình, chia nhau luong_toi_da() luồng
  onnxruntime; không gọi LLM, không cần 9router); hồ sơ đã có khung bỏ qua. --toa-do-llm: như trên nhưng hỏi model OCR (combo 9router) hộp của từng ô theo giá trị
  đã có, một yêu cầu mỗi trang, --workers × config.LLM_PAGE_WORKERS yêu cầu cùng lúc (chờ mạng, nhanh hơn RapidOCR trên máy yếu; tốn hạn
  mức, ảnh rời máy như OCR; đúng trên GCN mẫu mới + thẻ, GCN mẫu cũ hay sai — toa_do.assign_frames_llm).
Mỗi hồ sơ là một việc độc lập → --workers N chạy song song (process_ho_so). Không sửa PDF nguồn. Một hồ sơ ném lỗi không dừng cả phiên
(tat-ca, 29/10/2026): dòng ✗, một dòng rà soát "Chưa OCR xong", tong_ket.json ghi 'ho_so_loi'; hồ sơ khác vẫn có bảng + tổng kết, thoát mã 1.
Tiến trình con bị ngắt (pool vỡ, mọi hồ sơ còn lại cùng rơi) ghi POOL_BREAK và khuyên giảm --workers thay vì sửa file PDF.
Log gọn (31/10/2026): cảnh báo sắp xếp / tiếp nhận gom theo loại (gather_side_report — số lượng, tối đa 5 ví dụ, cách xử lý; bản đầy đủ ở tab
"File bỏ qua - cảnh báo" của bảng rà soát, cảnh báo sắp xếp ở dot/<phiên>/log/canh_bao_tiep_nhan_<giờ>.txt), trang chưa OCR gom một
dòng ✗ mỗi hồ sơ kèm nguyên nhân (row_error_dossier), lỗi dồn dập (≥ 80 % của 30 trang gần nhất) in một dòng ✗ chung (OverlappingFormWarning):
quá tải chỉ cảnh báo; tài khoản trong 9router mất đăng nhập thì ngừng nhận hồ sơ mới (STOP_EARLY: dòng chờ như hồ sơ lỗi, mã thoát 1).

Cách chạy:
  python -X utf8 scripts/4_ocr_processor.py --don-vi "Bích Động" --engine llm --workers 4   # OCR theo đơn vị: chỉ hồ sơ chưa OCR
  python -X utf8 scripts/4_ocr_processor.py --don-vi "Bích Động" --ghi-de                   # Ép chạy lại cả đơn vị
  python -X utf8 scripts/4_ocr_processor.py --don-vi "An Đức" --loai ddk                    # đơn ĐKĐĐ chưa có GCN + CCCD: phiên ddk_an_duc
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --source "data/bac_ninh/viet_yen/dau_vao/ho_so_quet/<bộ>" --engine llm --workers 4
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --phan-tich-lai      # phân tích lại từ text đã OCR, không OCR lại
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --chi-tao-ra-soat    # tạo lại bảng rà soát từ JSON; dựng tong_ket.json nếu thiếu và đủ JSON mọi hồ sơ
  python -X utf8 scripts/4_ocr_processor.py --dot dot01 --source ... --ghi-de # phiên đã OCR: dọn kết quả cũ sang _cu_<thời gian>/ rồi OCR lại
  (--dia-ban <tinh>/<phuong> khi không dùng địa bàn mặc định trong data/cau_hinh.json; PDF rời trong nguồn được tự xếp
   vào <Mã>/ trước khi sao chép, tắt bằng --khong-sap-xep. Với --don-vi: ảnh chụp .jpg/.png/.tif
   trong <Mã>/ được ghép thành <Mã> - GCN.pdf / <Mã> - GT.pdf trước khi liệt kê, ảnh gốc dời vào <Mã>/_anh_da_ghep/ —
   ingest.merge_image_tree, 02/11/2026)
"""

import argparse
import ast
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
from datetime import datetime
from functools import wraps
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ocr import don_dkdd, extract, ingest, llm_ocr, review, toa_do, validate  # noqa: E402


safe_stem = ingest.safe_stem      # giữ tên cũ cho chỗ gọi trong script này


def write_json(path, obj):
    """Ghi manifest.json / tong_ket.json / ho_so/<Mã>/<Mã>.json qua <tên>.tmp rồi os.replace: ngắt giữa lúc ghi (đĩa đầy, mất điện,
    Dừng) không để lại file cụt — tong_ket.json cụt vẫn được coi là phiên đã xong, Bước 5 / --chi-tao-ra-soat vỡ JSONDecodeError (rà
    soát T8-202, 29/10/2026); JSON hồ sơ cụt mất văn bản OCR đã trả tiền LLM (RV-6). Tên tạm kèm pid + luồng (config.write_json,
    11/11/2026): hai Bước 4 cùng phiên (bấm OCR mới hai lần nhanh, dòng lệnh + giao diện) không tráo file tạm của nhau."""
    path = Path(path)
    temp = path.with_name(f'{path.name}.{os.getpid()}_{time.monotonic_ns()}.tmp')
    try:
        with open(temp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def write_review(out_dir, all_rows, entries, groups, path=None):
    """Bảng rà soát sửa được cho người kiểm (ocr/review.py). → đường dẫn file đã ghi."""
    skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                'canh_bao': ' | '.join(e.canh_bao)} for e in entries if e.trang_thai != 'ok' or e.canh_bao]
    counts = {code: (len(d['GCN']), len(d['GT'])) for code, d in groups.items()}
    path = path or config.review_table(out_dir)
    review.write_review(path, all_rows, skipped, counts)
    return path


def reparse_batch(batch_dir):
    """Phân tích lại từ văn bản đã OCR (không OCR lại, không gọi dịch vụ ngoài): ghi lại ho_so/*.json và tạo bảng
    rà soát mới (không ghi đè bảng cũ). Dùng khi parser đổi quy tắc. Bản phụ Tesseract (text_alt) dùng nếu đã lưu. Text đã lưu từ
    trước 28/10/2026 có thể còn dấu rời (NFD) → về NFC như Bước 4 hiện ghi. Hồ sơ OCR lại (JSON có 'id_dau') giữ số dòng đã đánh tiếp."""
    all_rows = []
    by_unit = bool((_read_json(batch_dir / 'manifest.json') or {}).get('don_vi'))     # lời khuyên của _error_note

    def nfc(s):
        return unicodedata.normalize('NFC', s or '')
    for p in ingest.find_dossier_json(batch_dir):
        with open(p, encoding='utf-8') as f:
            dossier = json.load(f)
        code = dossier['ma_ho_so']
        document = []
        for read in dossier['documents']:
            pages = []
            for pg in read['pages']:
                pr = extract.PageRead(file=read['file'], page=pg['page'], image=pg.get('image', ''), rotation=pg.get('rotation', 0),
                                      engine=pg.get('engine', ''), status=pg.get('status', ''), error=pg.get('error', ''),
                                      text=nfc(pg.get('text')), mean_conf=pg.get('mean_conf') or 0.0)
                if pg.get('text_alt'):
                    pr.alt = extract.PageRead(file=read['file'], page=pg['page'], image=pr.image, text=nfc(pg['text_alt']), status='ok')
                pr.text_focus = nfc(pg.get('text_focus'))
                pages.append(pr)
            document.append(('GT' if read['loai'] == 'GT' else 'GCN', read['file'], pages))
        files = {'GCN': [d['file'] for d in dossier['documents'] if d['loai'] == 'GCN'],
                 'GT': [d['file'] for d in dossier['documents'] if d['loai'] == 'GT'],
                 '_gt_pages': sum(len(p) for kind, _, p in document if kind == 'GT')}
        persons, orphans, cert, rows, issues = _read_dossier(code, document, files, dossier.get('id_dau') or 1, report_merge=False)
        _error_note(dossier['documents'], rows, issues, by_unit)
        dossier.update(people=persons, gt_orphans=orphans, certificate=cert, rows=rows, issues=issues)
        if not toa_do.missing_frames(dossier):                # khung dòng đã có (Bước 4 / --toa-do): tính lại hộp ô cho dòng mới, không cần model
            toa_do.assign_frames(dossier, _missing_image)
        write_json(p, extract.to_jsonable(dossier))          # ngắt giữa lúc ghi: bản cũ (văn bản OCR) còn nguyên (RV-6)
        all_rows += rows
        print(f'   • {code}: {len(rows)} dòng người–thửa; vấn đề: {len(issues)}')
    with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
        files = json.load(f)['files']
    entries = [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]
    groups = ingest.group_by_dossier(entries)
    target = config.review_table(batch_dir)
    if target.exists():
        target = batch_dir / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_review(batch_dir, all_rows, entries, groups, target)
    return target, len(all_rows)


def total_result(batch, entries, groups, rows, stats, env=None, t0=None, t1=None, note='', dossier_error=None):
    """Nội dung tong_ket.json — một chỗ duy nhất cho cả chạy OCR và dựng lại (--chi-tao-ra-soat) để Bước 5 / tinh_trang đọc đủ khóa.
    ho_so_loi {mã: lỗi}: hồ sơ ném lỗi khi OCR (chế độ tat-ca) — ghi khóa 'ho_so_loi' để dựng lại bảng giữ dòng "Chưa OCR xong"."""
    status = [e.trang_thai for e in entries]
    d = {'batch_id': batch, 'dot': batch, 'dia_ban': config.LOCALITY, 'thoi_gian': datetime.now().isoformat(timespec='seconds'),
         'moi_truong': env or {}, 'pdf_hop_le': status.count('ok'), 'pdf_bo_qua': status.count('bo_qua'), 'pdf_loi': status.count('loi'),
         'ho_so': len(groups), **{k: stats.get(k, 0) for k in PAGE_KEYS},
         'ho_so_du_gcn_gt': sum(1 for g in groups.values() if g['GCN'] and g['GT']),
         'ho_so_chi_gcn': sum(1 for g in groups.values() if g['GCN'] and not g['GT']),
         'ho_so_chi_gt': sum(1 for g in groups.values() if g['GT'] and not g['GCN']),
         'ocr_bat_dau': t0.isoformat(timespec='seconds') if t0 else '', 'ocr_ket_thuc': t1.isoformat(timespec='seconds') if t1 else '',
         'ocr_tong_giay': round((t1 - t0).total_seconds()) if t0 and t1 else 0,
         'dong_sau_tach': len(rows),
         'du_CDIJ': sum(1 for r in rows if str(r.get('_phan_loai') or '').startswith('Đủ')),
         'can_bo_sung': sum(1 for r in rows if not str(r.get('_phan_loai') or '').startswith('Đủ')),
         'dong_co_van_de': sum(1 for r in rows if r.get('_issues'))}
    if stats.get('llm'):                      # số đếm lời gọi model của lượt OCR (bản dựng lại từ JSON không có)
        d['llm'] = stats['llm']
    if note:
        d['ghi_chu'] = note
    if dossier_error:
        d['ho_so_loi'] = dict(dossier_error)
    return d


POOL_BREAK = 'BrokenProcessPool: tiến trình con bị ngắt (thiếu RAM / lỗi bản địa) — thường không phải lỗi file của hồ sơ này'
STOP_EARLY = 'chưa OCR: Bước 4 ngừng nhận hồ sơ mới vì tài khoản trong 9router mất đăng nhập'     # OverlappingFormWarning.stop (31/10/2026)
WAY_STOP_EARLY = 'đăng nhập lại tài khoản đó trong dashboard 9router (http://localhost:20128/dashboard)'


def _row_dossier_error(code, docs, error, by_unit=False):
    """Hồ sơ ném lỗi khi OCR (không có JSON): một dòng rà soát phân loại "Chưa OCR xong" (như trang chưa OCR, _error_note) để người kiểm
    thấy hồ sơ trong bảng và Bước 5 không lặng lẽ bỏ nó. docs: {'GCN': [ManifestEntry], 'GT': [...]} của hồ sơ. loi = POOL_BREAK (pool
    vỡ: mọi hồ sơ còn chờ / đang chạy cùng rơi) thì khuyên giảm số hồ sơ song song thay vì sửa file. ID dòng '<Mã>#1' như trước.
    theo_don_vi: phiên ocr_<đơn vị> — cách xử lý là bấm OCR mới lần nữa (hồ sơ chưa có kết quả được OCR lại), không phải mã phiên mới;
    ID dòng '<Mã>#0' (review.id_for_error) vì hồ sơ được OCR lại vào CÙNG phiên, dòng máy đọc mới '<Mã>#1…' không trùng dòng chờ."""
    files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': 0}
    rows, _ = validate.build_rows(code, [], [], None, files)
    if by_unit:
        way = ('giảm "Hồ sơ xử lý song song" (--workers) rồi bấm OCR mới lần nữa' if error == POOL_BREAK
                else f'{WAY_STOP_EARLY} rồi bấm OCR mới lần nữa' if error == STOP_EARLY
                else 'sửa / xin lại file PDF (thay trong thư mục hồ sơ của đơn vị) rồi bấm OCR mới lần nữa')
        way += ' — hồ sơ chưa có kết quả được OCR lại, dòng này tự đặt Loại bỏ'
    else:
        way = ('giảm "Hồ sơ xử lý song song" (--workers) rồi chạy lại hồ sơ này với mã phiên mới' if error == POOL_BREAK
                else f'{WAY_STOP_EARLY} rồi chạy lại hồ sơ này với mã phiên mới' if error == STOP_EARLY
                else 'sửa / xin lại file PDF rồi chạy lại hồ sơ này với mã phiên mới')
    rows = rows[:1]
    for r in rows:
        r.update({'_id': review.id_for_error(code) if by_unit else f'{code}#1', '_phan_loai': 'Chưa OCR xong', '_so_trang': '0 / 0',
                  '_issues': [f'CHƯA OCR XONG: lỗi khi xử lý hồ sơ ({error[:160]}); {way}']})
    return rows


PAGE_KEYS = ('trang_ok', 'trang_loi', 'trang_thieu_engine', 'trang_text_layer', 'trang_llm', 'trang_tesseract', 'trang_het_han_muc', 'trang_chua_ocr',
              'trang_chan')
# trạng thái trang → khóa đếm; còn lại (loi) là trang_loi. 'chan': loại ảnh không có trong config.LLM_SEND_ALLOWED (extract.read_pdf) —
# không gửi model, không tính là chưa OCR (OCR mới không gửi lại)
KEY_PAGE = {'ok': 'trang_ok', 'thieu_engine': 'trang_thieu_engine', 'chan': 'trang_chan'}


def page_pending(dossier):
    """Số trang chưa OCR được (hết hạn mức, hết giờ chờ, lỗi nhà cung cấp, thiếu engine) của một JSON hồ sơ — > 0 là hồ sơ "chưa OCR
    xong" (OCR theo đơn vị OCR lại ở lần sau, tong_ket.json 'ho_so_chua_xong'). Trang 'chan' (loại ảnh không được gửi) không tính."""
    return sum(1 for d in dossier.get('documents') or [] for p in d.get('pages') or [] if p.get('status') not in ('ok', 'chan'))


def _number_id(i):
    """Số n của ID dòng máy đọc '<Mã>#<n>' (0 với dòng chờ '#0', ID khác / dòng thêm tay '#tay<n>')."""
    x = str(i or '').rsplit('#', 1)[-1]
    return int(x) if '#' in str(i or '') and x.isdigit() else 0


def count_page_json(dossier_list):
    """Thống kê trang (như lúc OCR) từ JSON hồ sơ đã có — cho tong_ket.json dựng lại."""
    st = {k: 0 for k in PAGE_KEYS}
    for dossier in dossier_list:
        for read in dossier.get('documents', []):
            for pg in read.get('pages', []):
                status, engine, err = pg.get('status'), pg.get('engine') or '', pg.get('error') or ''
                st[KEY_PAGE.get(status, 'trang_loi')] += 1
                if status == 'ok' and engine not in ('text-layer', 'qr'):          # 'qr': thẻ đọc từ mã QR, không gửi model
                    st['trang_tesseract' if engine.startswith('tesseract') else 'trang_llm'] += 1
                if engine == 'text-layer':
                    st['trang_text_layer'] += 1
                if llm_ocr.is_quota_error(err):
                    st['trang_het_han_muc'] += 1
                if status == 'loi':
                    st['trang_chua_ocr'] += 1
    return st


def convert_result_old(td, old):
    """--ghi-de: KHÔNG xóa — chuyển kết quả OCR cũ (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, evaluate/, log/ kể cả sao lưu rà soát)
    vào dot/<mã>/_cu_<thời gian>/ bằng os.replace (cùng ổ, tức thì). Chuyển dở (file đang mở trong Excel…) thì trả lại hết và ném OSError."""
    old_dir = td['BATCH'] / f'_cu_{datetime.now().strftime("%Y%m%d_%H%M%S")}'
    old_dir.mkdir(parents=True, exist_ok=True)
    done = []
    try:
        for x in old:
            os.replace(x, old_dir / x.name)
            done.append(x)
    except OSError as e:
        for x in done:
            os.replace(old_dir / x.name, x)
        try:
            old_dir.rmdir()
        except OSError:
            pass
        raise OSError(f'không chuyển được {x.name}: {e} — đóng file đang mở (Excel?) rồi chạy lại; chưa đụng gì') from e
    return old_dir


def rebuild_review(batch_dir):
    """Tạo lại bảng rà soát từ JSON đã có (không OCR lại); không ghi đè bảng đang có. Dựng tong_ket.json nếu thiếu và MỌI hồ sơ
    trong manifest đã có JSON (OCR ngắt trước khi ghi tổng kết); còn thiếu hồ sơ thì không dựng — đợt vẫn là "dở dang"."""
    rows, dossier_list = [], []
    for p in ingest.find_dossier_json(batch_dir):
        with open(p, encoding='utf-8') as f:
            dossier = json.load(f)
        dossier_list.append(dossier)
        for n, r in enumerate(dossier['rows'], 1):
            r.setdefault('_id', f"{dossier['ma_ho_so']}#{n}")
            rows.append(r)
    review.restore_dates(rows)
    with open(batch_dir / 'manifest.json', encoding='utf-8') as f:
        mf = json.load(f)
    files = mf['files']
    entries = [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]
    groups = ingest.group_by_dossier(entries)
    account = batch_dir / 'tong_ket.json'
    try:                                      # hồ sơ lỗi khi OCR (không có JSON) ghi trong tổng kết: giữ dòng "Chưa OCR xong" của chúng
        dossier_error = (json.loads(account.read_text(encoding='utf-8')).get('ho_so_loi') or {}) if account.exists() else {}
    except (OSError, ValueError):
        dossier_error = {}
    has_json = {dossier.get('ma_ho_so') for dossier in dossier_list}
    for code, error in dossier_error.items():
        if code in groups and code not in has_json:
            rows += _row_dossier_error(code, groups[code], error, by_unit=bool(mf.get('don_vi')))
    target = config.review_table(batch_dir)
    if target.exists():
        target = batch_dir / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_review(batch_dir, rows, entries, groups, target)
    # phiên theo đơn vị: hồ sơ chưa OCR xong (còn trang lỗi) tính lại từ JSON — OCR mới lần sau OCR lại chúng (RV-4)
    cx = {dossier.get('ma_ho_so'): n for dossier in dossier_list if (n := page_pending(dossier))} if mf.get('don_vi') else None
    if not account.exists():
        missing = [code for code in groups if code not in {dossier.get('ma_ho_so') for dossier in dossier_list}]
        if missing:
            print(f'   ⚠ Chưa có tong_ket.json và còn {len(missing)} hồ sơ chưa OCR ({", ".join(missing[:5])}{"…" if len(missing) > 5 else ""}) '
                  '→ không dựng tổng kết: phiên vẫn "dở dang", chạy lại Bước 4 (Ép chạy lại) để OCR nốt')
        else:
            d = total_result(batch_dir.name, entries, groups, rows, count_page_json(dossier_list),
                         note='Dựng lại từ JSON hồ sơ (--chi-tao-ra-soat): không có thời gian OCR')
            if cx:
                d['ho_so_chua_xong'] = cx
            write_json(account, d)
            print(f'   ⚠ Chưa có tong_ket.json (OCR ngắt trước khi ghi) → đã dựng lại từ JSON của {len(groups)} hồ sơ: {account}')
    elif cx is not None:
        d = _read_json(account)
        if d is not None and (d.get('ho_so_chua_xong') or {}) != cx:
            d.pop('ho_so_chua_xong', None)
            d.update({'ho_so_chua_xong': cx} if cx else {})
            write_json(account, d)
            print(f'   Hồ sơ chưa OCR xong (còn trang chưa OCR được) tính lại từ JSON: {len(cx)}'
                  + (f' ({", ".join(list(cx)[:10])}{"…" if len(cx) > 10 else ""}) — OCR mới lần sau OCR lại chúng' if cx else ''))
    return target, len(rows)


# ------------------------------------------------------------------------------------------- log Bước 4 gọn (31/10/2026)
# Một lần chạy thật (366 hồ sơ, 16 tiến trình) in ~400 dòng cảnh báo tiếp nhận (mỗi cặp file hai lần), một dòng ✗ cho mỗi trang lỗi
# (cắt ngang chữ) và không câu chung nào khi gần mọi trang lỗi HTTP 503. Các hàm dưới đây chỉ đổi cách in — trừ OverlappingFormWarning.stop:
# tài khoản phía sau combo 9router mất đăng nhập thì ocr_dossiers ngừng nhận hồ sơ mới (thử lại không bao giờ được).
EXAMPLES_MAXIMUM = 5


def _examples(items, maximum=EXAMPLES_MAXIMUM):
    """'a, b, c, d, e (+N)' — tối đa toi_da ví dụ."""
    items = list(items)
    return ', '.join(items[:maximum]) + (f' (+{len(items) - maximum})' if len(items) > maximum else '')


def cause_summary(count, error=None):
    """{khóa nguyên nhân: số trang} → '9router lỗi máy chủ (HTTP 5xx) 497, hết giờ chờ / lỗi mạng 3' (nhiều trang trước). loi
    {khóa: [chuỗi lỗi]} (tùy chọn) cho nhãn chi tiết (mã HTTP, tài khoản — llm_ocr.describe_cause)."""
    return ', '.join(f'{llm_ocr.describe_cause(k, (error or {}).get(k, ()))} {n}'
                     for k, n in sorted(count.items(), key=lambda x: -x[1]) if n)


def row_error_dossier(code, error, page_count):
    """Dòng ✗ duy nhất của một hồ sơ còn trang chưa OCR: '✗ <Mã>: K/N trang chưa OCR — <nguyên nhân>' (một nguyên nhân: nhãn chi
    tiết; nhiều: 'nhãn k, nhãn k'). loi: lỗi của từng trang chưa OCR. ui/core/logview.py (ERR_RE) gom dòng này vào khối của hồ sơ."""
    by = {}
    for x in error:
        by.setdefault(llm_ocr.cause(x), []).append(x)
    if len(by) == 1:
        (k, items), = by.items()
        reason = llm_ocr.describe_cause(k, items)
    else:
        reason = cause_summary({k: len(v) for k, v in by.items()}, by)
    return f'   ✗ {code}: {len(error)}/{page_count} trang chưa OCR — {reason}'


class OverlappingFormWarning:
    """Cảnh báo chung khi lỗi trang dồn dập (31/10/2026: từ hồ sơ ~19 gần mọi trang lỗi HTTP 503 mà log không nói gì chung). Mỗi hồ
    sơ xong: add(i, số trang đọc được, {nguyên nhân: số trang lỗi}) → dòng ✗ cần in hoặc None. Trong WINDOW trang gần nhất mà ≥ THRESHOLD
    là cùng một họ lỗi — quá tải (máy chủ 5xx / hết giờ chờ, llm_ocr.OVERLOADED) hay tài khoản 9router mất đăng nhập — thì in MỘT lần,
    nhắc lại khi đã qua REMIND_AFTER hồ sơ. Quá tải: chỉ cảnh báo, Bước 4 chạy tiếp (không tự dừng). Tài khoản 9router: thử lại không
    bao giờ được → stop = True, ocr_dossiers ngừng nhận hồ sơ mới (hồ sơ đang chạy làm nốt)."""
    WINDOW, THRESHOLD, REMIND_AFTER = 30, 0.8, 50

    def __init__(self, by_unit=False):
        self.page = deque(maxlen=self.WINDOW)
        self.last_seen = {}
        self.stop = False
        self.by_unit = by_unit

    def add(self, i, page_ok, nguyen_receive):
        self.page.extend(['ok'] * page_ok)
        for k, n in nguyen_receive.items():
            self.page.extend(['qua_tai' if k in llm_ocr.OVERLOADED else k] * n)
        if len(self.page) < self.WINDOW:
            return None
        count = Counter(self.page)
        for household in ('tai_khoan_9router', 'qua_tai'):
            if count[household] < self.THRESHOLD * len(self.page) or (household in self.last_seen and i - self.last_seen[household] < self.REMIND_AFTER):
                continue
            self.last_seen[household] = i
            again = ('bấm OCR mới lần nữa: hồ sơ chưa OCR / chưa OCR xong sẽ được OCR lại' if self.by_unit
                   else 'chạy lại các hồ sơ bị ảnh hưởng với mã phiên mới')
            if household == 'tai_khoan_9router':
                self.stop = True
                return (f'   ✗ Tài khoản trong 9router mất đăng nhập: {count[household]}/{len(self.page)} trang gần nhất bị từ chối xác thực — '
                        'ngừng nhận hồ sơ mới (hồ sơ đang chạy làm nốt). Mở dashboard 9router (http://localhost:20128/dashboard) đăng nhập '
                        f'lại tài khoản đó (tên ở dòng ✗ của hồ sơ), rồi {again}')
            return (f'   ✗ 9router đang lỗi / quá tải: {count[household]}/{len(self.page)} trang gần nhất lỗi máy chủ (HTTP 5xx) / hết giờ chờ — '
                    'bấm ⏹ Dừng, giảm "Hồ sơ xử lý song song" (ví dụ 4), kiểm dashboard 9router (http://localhost:20128/dashboard), '
                    f'rồi {again}. Không dừng thì Bước 4 vẫn chạy tiếp')
        return None


# Cảnh báo sắp xếp ([0]) và tiếp nhận (manifest, [2]) gom theo loại: (khóa, mẫu, biểu tượng, mô tả, cách xử lý) — thứ tự in
KIND_SIDE_REPORT = (
    ('khac_nd_sx', re.compile(r'thư mục hồ sơ đã có file cùng tên KHÁC nội dung'), '⚠',
     'file trùng tên nhưng KHÁC nội dung với file đã có trong thư mục hồ sơ — không ghi đè, file nằm nguyên chỗ',
     'kiểm tra tay: giữ bản đúng, bản kia đổi tên (hậu tố ghi chú, ví dụ "_2") hoặc bỏ'),
    ('cung_nd_sx', re.compile(r'đã có file cùng nội dung trong thư mục hồ sơ'), '⚠',
     'file đã có bản cùng nội dung trong thư mục hồ sơ — để nguyên bản ở ngoài', 'bỏ bản ở ngoài được'),
    ('khong_pdf', re.compile(r'Không phải PDF'), '⚠', 'file không phải PDF — bỏ qua',
     'chỉ PDF (và ảnh JPG/PNG/TIF — tự ghép thành PDF) được OCR'),
    ('anh_khong_ma', re.compile(r'^Ảnh không rõ mã hồ sơ'), '⚠', 'ảnh chụp không rõ mã hồ sơ — không ghép, bỏ qua',
     'đặt ảnh vào thư mục <Mã>/ hoặc đặt tên "<Mã> - GCN 1.jpg"'),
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
STATUS_FILE = {'bo_qua': 'bỏ qua', 'loi': 'lỗi'}


def gather_side_report(item, maximum=EXAMPLES_MAXIMUM):
    """Cảnh báo từng file → dòng log gom theo loại (KIND_SIDE_REPORT): '<biểu tượng> <số> <mô tả>: <tối đa toi_da ví dụ> (+N) — <cách xử
    lý>'. muc: [(tên file, câu)] hoặc [(tên file, câu, trạng thái 'bo_qua' | 'loi')] (mục manifest không hợp lệ: câu là lý do). Cùng
    một cặp / nhóm file (cảnh báo gắn vào mỗi file của nhóm) chỉ đếm một lần. Câu không thuộc loại nào: gom theo đúng câu đó."""
    group = {}                                       # khóa loại → {khóa mục: ví dụ}
    other = {}                                       # câu lạ → [tên file]
    for m in item:
        name, sentence, status = (*m, '')[:3]
        for key, template, *_ in KIND_SIDE_REPORT:
            g = template.search(sentence)
            if not g:
                continue
            if key == 'cung_ma':
                k, vd = (g['ma'], g['loai']), f'{g["ma"]} ({g["loai"]})'
            elif key in ('trung_khac_ma', 'trung_nd'):
                try:
                    items = sorted({name, *ast.literal_eval(g['ds'])})
                except (ValueError, SyntaxError):
                    items = [name]
                k, vd = tuple(items), ' = '.join(items)
            else:
                k, vd = name, name
            group.setdefault(key, {}).setdefault(k, vd)
            break
        else:
            receive = f'file {STATUS_FILE[status]} — {sentence}' if status in STATUS_FILE else f'file — {sentence}'
            other.setdefault(receive, {})[name] = name
    out = []
    for key, _, bt, describe, way in KIND_SIDE_REPORT:
        if key in group:
            vd = list(group[key].values())
            out.append(f'   {bt} {len(vd)} {describe}: {_examples(vd, maximum)}' + (f' — {way}' if way else ''))
    for receive, items in other.items():
        out.append(f'   ⚠ {len(items)} {receive}: {_examples(items, maximum)}')
    return out


def intake_summary(entries):
    """Mục manifest không hợp lệ hay có cảnh báo → [(tên, câu, trạng thái)] cho gather_side_report (bản đầy đủ: sheet "File bỏ qua - cảnh báo"
    của bảng rà soát, dựng từ manifest)."""
    return ([(e.ten_file, e.ly_do, e.trang_thai) for e in entries if e.trang_thai != 'ok']
            + [(e.ten_file, w) for e in entries for w in e.canh_bao])


def write_side_report_only_detail(td, item, title):
    """Bản đầy đủ của cảnh báo không có trong manifest (sắp xếp nguồn, file bỏ qua ở [0]) → dot/<phiên>/log/canh_bao_tiep_nhan_<giờ>.txt
    (UTF-8 có BOM — mở bằng Notepad). → đường dẫn hiển thị 'dot/<phiên>/log/<tên>'."""
    p = td['LOG'] / f'canh_bao_tiep_nhan_{datetime.now():%Y%m%d_%H%M%S}.txt'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f'{title} — {datetime.now():%d/%m/%Y %H:%M}\n' + ''.join(f'{m[0]}: {m[1]}\n' for m in item), encoding='utf-8-sig')
    return f'dot/{td["BATCH"].name}/log/{p.name}'


def _read_dossier(code, document, files, id_first=1, report_merge=True):
    """Đọc trường một hồ sơ từ chữ đã OCR: tai_lieu [(loại 'GCN' / 'GT', tên file, [PageRead…]), …] theo thứ tự đọc → (người, thẻ không
    có số, GCN (nhiều file GCN cùng mã: gộp ứng viên; bao_gop: kèm vấn đề cảnh báo), dòng có _id / _phan_loai / _so_trang, vấn đề).
    BANIN_BUOC4_RUST=1 / so: bản Rust (scripts/buoc4_rust.py)."""
    gt_cards, gt_pages_n, cert = [], 0, None
    for kind, filename, pages in document:
        if kind == 'GT':
            gt_pages_n += len(pages)
            for pr in pages:
                gt_cards += extract.parse_id_doc_page(pr)
            continue
        c = extract.parse_gcn_pages(pages, code)
        if cert is None:
            cert = c
        else:   # nhiều file GCN cùng mã: gộp ứng viên, cảnh báo
            for k in ('so_phat_hanh', 'so_vao_so', 'ngay_cap', 'chu', 'thua', 'dia_chi_thua', 'muc_dich',
                      'thoi_han', 'nguon_goc', 'bien_dong', 'trang', 'issues'):
                cert[k] += c[k]
            if report_merge:
                cert['issues'].append(f'Nhiều file GCN cùng mã ({filename}): đã gộp ứng viên, kiểm tra lại')
    persons, orphans = extract.merge_cards(gt_cards)
    rows, issues = validate.build_rows(code, persons, orphans, cert, files)
    for n, r in enumerate(rows, id_first):
        r['_id'] = f'{code}#{n}'
        r['_phan_loai'] = validate.classify(r)
        r['_so_trang'] = f"{len(cert['trang']) if cert else 0} / {gt_pages_n}"
    return persons, orphans, cert, rows, issues


try:                                              # BANIN_BUOC4_RUST=1 / so: bản Rust; tắt (mặc định) thì nguyên hàm
    import buoc4_rust as _step4_rust
    _read_dossier = _step4_rust.wrap_read(_read_dossier)
except ImportError:
    pass


def _count_llm(function):
    """Bọc hàm OCR một hồ sơ (process_ho_so, _ocr_one_dossier_dkdd — chạy trong tiến trình con của --workers hay ở tiến trình chính): mở
    một sổ đếm lời gọi model (llm_ocr.call_counter) cho cả hồ sơ, đưa vào tham số llm_counter. Hàm ném lỗi giữa chừng → sổ đi theo lỗi (e.llm,
    qua được ranh giới tiến trình) để cha vẫn cộng số token đã dùng vào tổng lượt."""
    @wraps(function)
    def run(*a, **k):
        with llm_ocr.call_counter() as number:
            try:
                return function(*a, llm_counter=number, **k)
            except Exception as e:
                e.llm = number
                raise
    return run


def row_total_llm(llm, number_dossier, page_llm=None):
    """Dòng tổng số đếm lời gọi model của một lượt cho log (llm: sổ đã cộng của các hồ sơ — llm_ocr.add_counters): số lời gọi, số trang,
    token vào / ra / tổng, phần nhớ đệm nếu có, trung bình mỗi hồ sơ. Chỉ số đếm, không quy ra tiền."""
    def n(x):
        return f'{x:,}'.replace(',', '.')
    token = 'không có số token'
    if llm.get('token_tong'):
        token = (f'token vào {n(llm.get("token_vao", 0))}' + (f' (nhớ đệm {n(llm["token_nho_dem"])})' if llm.get('token_nho_dem') else '')
                 + f', ra {n(llm.get("token_ra", 0))}, tổng {n(llm["token_tong"])}'
                 + (f' — trung bình {n(round(llm["token_tong"] / number_dossier))} token/hồ sơ' if number_dossier else ''))
    return (f'   · Model OCR: {n(llm.get("goi", 0))} lời gọi' + (f' ({n(llm["loi"])} lỗi)' if llm.get('loi') else '')
            + (f' cho {n(page_llm)} trang LLM đọc được' if page_llm is not None else '') + f'; {token}'
            + (f'; {n(llm["khong_ro"])} câu trả lời không kèm số token (usage) — tổng trên là mức tối thiểu' if llm.get('khong_ro') else ''))


@_count_llm
def process_dossier(code, docs, dossier_dir, out_dir, skip_ocr, engine='tesseract', id_first=1, by_unit=False, llm_counter=None):
    """OCR và đối chiếu một hồ sơ; <Mã>.json ghi vào ho_so/<Mã>/ (cạnh bản sao PDF), ảnh trang dựng ở thư mục tạm rồi xóa (JSON
    'image' chỉ còn tên file ảnh). Trả về (rows, số vấn đề, thống kê trang). Hàm độc lập để chạy được trong tiến trình con (--workers);
    không chạy RapidOCR — tọa độ ô tính sau ở tiến trình chính (_province_frame).
    id_dau: số của ID dòng đầu ('<Mã>#<id_dau>') — hồ sơ OCR lại vào cùng phiên theo đơn vị đánh số tiếp sau dòng của lần trước (JSON
    ghi 'id_dau' khi khác 1); theo_don_vi: lời khuyên của _error_note. llm_counter (_count_llm): số đếm lời gọi model của hồ sơ — có lời gọi thì
    ghi vào JSON ('llm') và thống kê trả về ('llm', cha lấy ra trước khi cộng)."""
    dossier = {'ma_ho_so': code, 'documents': [], 'people': [], 'certificate': None, 'rows': [], 'issues': []}
    if id_first != 1:
        dossier['id_dau'] = id_first
    stats = {'trang_ok': 0, 'trang_loi': 0, 'trang_thieu_engine': 0, 'trang_text_layer': 0, 'trang_llm': 0, 'trang_tesseract': 0,
             'trang_het_han_muc': 0, 'trang_chua_ocr': 0, 'trang_chan': 0, 'giay': 0.0}
    t_start = time.time()
    document = []                             # (loại, tên file, trang) theo thứ tự đọc → _read_dossier
    pages_dir = ingest.result_dossier_folder(out_dir, code)
    pages_dir.mkdir(parents=True, exist_ok=True)
    error_page = []                            # lỗi của trang chưa OCR (status 'loi') → một dòng ✗ cho cả hồ sơ (row_error_dossier)
    if not skip_ocr:                          # tổng số trang cho dòng "đang đọc… x/y trang" của khung log (ui/core/logview.py)
        print(f'   · {code}: {sum(e.so_trang or 0 for e in docs["GCN"] + docs["GT"])} trang cần đọc '
              f'({len(docs["GCN"])} file GCN, {len(docs["GT"])} file GT)', flush=True)
    # ảnh trang chỉ để OCR, xóa khi xong hồ sơ; ignore_cleanup_errors: Windows (diệt virus, lập chỉ mục) giữ một PNG đúng lúc dọn thì
    # không được ném PermissionError làm hồ sơ bị ghi "lỗi khi OCR" và mất văn bản LLM đã trả tiền (11/11/2026; như excel_io.load_values)
    with tempfile.TemporaryDirectory(prefix='gtdd_anh_', ignore_cleanup_errors=True) as temp:
        for kind, e in [(kind, e) for kind in ('GCN', 'GT') for e in docs[kind]]:  # noqa: B020 — danh sách dựng xong trước vòng lặp
            pdf = dossier_dir / e.duong_dan
            if skip_ocr:
                rendered = extract.render_pdf(pdf, temp)
                pages = [extract.PageRead(file=e.ten_file, page=p, image=img, width=w, height=h,
                                          status='thieu_engine', engine='none', error='bỏ qua OCR theo tham số')
                         for p, img, w, h in rendered]
            elif kind == 'GCN':
                pages = extract.read_pdf(pdf, temp, lang=config.TESSERACT_LANG_GCN, alt_lang=config.TESSERACT_LANG_GCN_ALT, engine=engine,
                                         max_side=config.LLM_MAX_SIDE_GCN or None, image_type='gcn')
            else:
                pages = extract.read_pdf(pdf, temp, lang=config.TESSERACT_LANG_GT, engine=engine, reread_handwriting=False,
                                         max_side=config.LLM_MAX_SIDE_GT or None, card_qr=config.LLM_QR_CARD, read_small=True, image_type='gt')
            for pr in pages:
                stats[KEY_PAGE.get(pr.status, 'trang_loi')] += 1
                if pr.status == 'ok' and pr.engine not in ('text-layer', 'qr'):        # 'qr': thẻ đọc từ mã QR, không gửi model
                    stats['trang_tesseract' if pr.engine.startswith('tesseract') else 'trang_llm'] += 1
                if pr.engine == 'text-layer':
                    stats['trang_text_layer'] += 1
                if llm_ocr.is_quota_error(pr.error):
                    stats['trang_het_han_muc'] += 1
                if pr.status == 'loi':
                    stats['trang_chua_ocr'] += 1
                    error_page.append(pr.error or '')
            dossier['documents'].append({
                'file': e.ten_file, 'loai': kind, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten,
                'pages': [{'page': p.page, 'image': Path(p.image).name if p.image else '', 'engine': p.engine, 'status': p.status,
                           'rotation': p.rotation, 'mean_conf': p.mean_conf, 'error': p.error, 'text': p.text,
                           'text_alt': p.alt.text if getattr(p, 'alt', None) else None,
                           'text_focus': getattr(p, 'text_focus', '') or None}
                          for p in pages],
            })
            document.append((kind, e.ten_file, pages))
        # còn trong thư mục tạm: đọc lại dòng tên thẻ (extract._refine_name_vi, khi bật Tesseract) mở ảnh trang
        files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']],
                 '_gt_pages': sum(len(p) for kind, _, p in document if kind == 'GT')}
        persons, orphans, cert, rows, issues = _read_dossier(code, document, files, id_first)
    if error_page:                             # cha (ocr_dossiers) lấy ra trước khi cộng thống kê: cảnh báo dồn dập, câu tổng kết
        print(row_error_dossier(code, error_page, sum(len(d['pages']) for d in dossier['documents'])), flush=True)
        stats['nguyen_nhan'] = dict(Counter(llm_ocr.cause(x) for x in error_page))
    dossier['people'] = persons
    dossier['gt_orphans'] = orphans
    dossier['certificate'] = cert
    _error_note(dossier['documents'], rows, issues, by_unit)
    stats['giay'] = round(time.time() - t_start, 1)
    dossier['rows'] = rows
    dossier['issues'] = issues
    if llm_counter:
        dossier['llm'] = stats['llm'] = llm_counter
    write_json(pages_dir / f'{safe_stem(code)}.json', review.deep_clean(extract.to_jsonable(dossier)))   # bỏ ký tự điều khiển ngay từ nguồn
    return rows, len(issues), stats


def _province_frame(code, docs, dossier_dir, out_dir, count=None):
    """Tọa độ ô (toa_do.compute_json: khung dòng RapidOCR + hộp từng ô) cho JSON hồ sơ process_ho_so vừa ghi, ảnh dựng lại từ đúng các PDF
    vừa OCR. Chạy ở tiến trình CHÍNH — một RapidOCR cho cả lượt (GPU nếu có), không phải mỗi tiến trình con một bản (10/11/2026:
    --workers 16 = 16 model × 8 luồng onnxruntime, CPU 95 %). dem: số trang thử tính + lý do trang lỗi (toa_do.assign_frames) cộng dồn
    cả lượt. → số trang đã tính; lỗi → 0, hồ sơ giữ dải ước lượng."""
    try:
        pdf = {e.ten_file: Path(dossier_dir) / e.duong_dan for kind in ('GCN', 'GT') for e in docs[kind]}
        return toa_do.compute_json(ingest.result_dossier_folder(out_dir, code) / f'{safe_stem(code)}.json', pdf_of=pdf, count=count)
    except Exception as e:  # noqa: BLE001 — tọa độ chỉ là tiện ích xem ảnh, không làm hồ sơ lỗi
        print(f'   · {code}: không tính được tọa độ ô ({type(e).__name__})', flush=True)
        return 0


def _missing_image(*_):
    raise FileNotFoundError('ảnh trang tạm đã xóa')


def coordinates_session(batch_dir, workers=1, llm=False):
    """--toa-do: tính khung dòng + hộp ô (toa_do.compute_json) cho mọi JSON hồ sơ của phiên còn thiếu, song song min(workers,
    toa_do.max_processes()) tiến trình (mỗi tiến trình một model; GPU: config.RAPIDOCR_GPU_PROCESSES; CPU: các tiến trình chia nhau
    toa_do.max_threads() luồng onnxruntime — 8 tiến trình × 1 luồng đo 08/11/2026 không nhanh hơn 1 tiến trình đủ luồng), không gọi
    LLM. llm=True (--toa-do-llm): hỏi model OCR hộp từng ô (toa_do.compute_json_llm), `workers` hồ sơ cùng lúc × LLM_PAGE_WORKERS
    trang mỗi hồ sơ (luồng, chờ mạng). → (số hồ sơ đã tính, số bỏ qua vì đủ, {mã: lỗi})."""
    if llm:
        if not llm_ocr.available_providers():
            raise SystemExit('✗ --toa-do-llm cần khóa model OCR (NINE_ROUTER_API_KEY / .secrets/khoa_api.env) — như OCR Bước 4')
    elif not toa_do.has_rapidocr():
        reason = toa_do.rapidocr_reason() or toa_do.MISSING_RAPIDOCR
        raise SystemExit(f'✗ --toa-do cần thư viện rapidocr + onnxruntime chạy được — máy này {reason}. Cách sửa: '
                         f'{toa_do.rapidocr_fix(reason)}')
    js = ingest.find_dossier_json(batch_dir)
    page_ss = max(1, int(getattr(config, 'LLM_PAGE_WORKERS', 4)))
    k = workers if llm else max(1, min(workers, toa_do.max_processes()))   # GPU: ít tiến trình (~1 GB bộ nhớ GPU mỗi tiến trình)
    machine = f'GPU ({toa_do.gpu_type()})' if toa_do.has_gpu() else f'CPU tối đa {toa_do.max_threads()} luồng'
    print(f'\n[1] Tính tọa độ ô trên ảnh cho {len(js)} hồ sơ đã OCR của {batch_dir}'
          + (f' — hỏi model OCR, {workers} hồ sơ × {page_ss} trang cùng lúc (ảnh gửi ra ngoài máy như OCR)' if llm else
             f' (RapidOCR trên {machine}' + (f', {k} tiến trình song song' if k > 1 else '') + ') — không gọi LLM'))
    t0, done, remove, error, llm_counter = time.time(), 0, 0, {}, {}

    def _done(p, n):
        nonlocal done, remove
        if done + remove == 0 and toa_do.reader_machine():
            print(f'   · RapidOCR đang chạy {toa_do.reader_machine()}', flush=True)        # máy đọc THẬT sau trang đầu (lùi CPU thì có ⚠ phía trên)
        if n:
            done += 1
            print(f'   • [{done + remove + len(error)}/{len(js)}] {p.parent.name}: {n} trang  ({(time.time() - t0) / 60:.1f} phút)', flush=True)
        else:
            remove += 1
    if llm:                                   # chờ mạng: luồng, mỗi hồ sơ một luồng, trong đó trang_ss trang cùng lúc
        with llm_ocr.call_counter() as llm_counter, ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futs = {pool.submit(toa_do.compute_json_llm, p, None, page_ss): p for p in js}
            for f in as_completed(futs):
                try:
                    _done(futs[f], f.result())
                except Exception as e:  # noqa: BLE001
                    error[futs[f].parent.name] = f'{type(e).__name__}: {e}'
    elif k <= 1:
        for p in js:
            try:
                _done(p, toa_do.compute_json(p))
            except Exception as e:  # noqa: BLE001
                error[p.parent.name] = f'{type(e).__name__}: {e}'
    else:
        flow = max(1, toa_do.max_threads() // k)     # k tiến trình chia nhau luong_toi_da() luồng onnxruntime (1 luồng/tiến trình chậm gấp 5)
        with ProcessPoolExecutor(max_workers=k) as pool:
            futs = {pool.submit(toa_do.compute_json, p, flow): p for p in js}
            for f in as_completed(futs):
                try:
                    _done(futs[f], f.result())
                except Exception as e:  # noqa: BLE001
                    error[futs[f].parent.name] = f'{type(e).__name__}: {e}'
    for code, e in error.items():
        print(f'   ✗ {code}: {e}', flush=True)
    if llm_counter:
        print(row_total_llm(llm_counter, done + len(error)), flush=True)
    print(f'✅ Tọa độ ô: {done} hồ sơ đã tính, {remove} hồ sơ đã có sẵn, {len(error)} lỗi — {(time.time() - t0) / 60:.1f} phút')
    return done, remove, error


def _error_note(documents, rows, issues, by_unit=False):
    """Trang không OCR được (hết hạn mức, hết giờ, lỗi nhà cung cấp) → ghi vào vấn đề hồ sơ và mọi dòng rà soát, phân loại
    "Chưa OCR xong" để người kiểm thấy ngay (Tesseract đang tắt, không có dự phòng). Cách làm lại: phiên theo ngày — chạy lại hồ sơ với
    mã phiên mới; theo_don_vi (phiên ocr_<đơn vị>) — bấm OCR mới lần nữa, hồ sơ chưa OCR xong được OCR lại vào cùng phiên (RV-4)."""
    block = [f"{d['file']} trang {p['page']}" for d in documents for p in d['pages'] if p.get('status') == 'chan']
    if block:                                  # loại ảnh không được gửi model (config.LLM_SEND_ALLOWED): không phải "Chưa OCR xong", OCR mới không gửi lại
        msg = 'KHÔNG GỬI MODEL (loại ảnh không có trong config.LLM_SEND_ALLOWED): ' + ', '.join(block) + ' — đọc ảnh và nhập tay'
        issues.append(msg)
        for r in rows:
            r['_issues'].append(msg)
    bad = [(d['file'], p['page'], p.get('error') or '') for d in documents for p in d['pages'] if p.get('status') not in ('ok', 'chan')]
    if not bad:
        return
    quota = [f'{f} trang {n}' for f, n, e in bad if llm_ocr.is_quota_error(e)]
    other = [f'{f} trang {n} ({e[:60]})' for f, n, e in bad if not llm_ocr.is_quota_error(e)]
    way = ('bấm OCR mới lần nữa' + (' khi hạn mức mở lại' if quota else '') + ' — cả hồ sơ được OCR lại vào phiên này, dòng này (còn '
            'Chưa kiểm) tự đặt Loại bỏ' if by_unit else 'chạy lại hồ sơ này với mã phiên mới')
    msg = 'CHƯA OCR XONG: ' + ('9router hết hạn mức ở ' + ', '.join(quota) + '; ' if quota else '') \
          + ('không đọc được ' + ', '.join(other) + '; ' if other else '') + way
    issues.append(msg)
    for r in rows:
        r['_issues'].append(msg)
        r['_phan_loai'] = 'Chưa OCR xong'


def process_dossier_star(job):
    return process_dossier(*job)


KIND_DOSSIER = ('gcn', 'ddk')                      # --loai: hồ sơ GCN + GT (mặc định) / đơn ĐKĐĐ chưa có GCN + CCCD (ocr_dkdd_form)


def choose_engine(engine, env, check_network=True):
    """Kiểm engine OCR của máy này (--engine) và in tình trạng; llm mà không có khóa hoặc (kiem_mang) không gọi được model
    (llm_ocr.check_connection — máy không chạy 9router) thì lùi về Tesseract nếu đang bật, không thì dừng TRƯỚC khi nhận hồ sơ nào.
    Kết nối được thì gửi một yêu cầu thử chỉ chữ (llm_ocr.test_model): bị từ chối vì tài khoản 9router / khóa / hạn mức → dừng như trên
    với cách xử lý đúng nguyên nhân; quá tải / mạng lúc thử chỉ ⚠. → engine dùng (cũng ghi vào env['ocr_engine'])."""
    tess_on = getattr(config, 'TESSERACT_ENABLED', False)
    print('   Tesseract: ' + (f'{env["tesseract"] or "CHƯA CÀI"}; tessdata vie: {"có" if env["tessdata"] else "THIẾU"}' if tess_on
                             else 'đang tắt (config.TESSERACT_ENABLED = False) — không dự phòng, trang lỗi ghi "chưa OCR"'))
    if engine == 'tesseract' and not tess_on:
        raise SystemExit('✗ --engine tesseract: Tesseract đang tắt (config.TESSERACT_ENABLED = False); dùng --engine llm')
    if engine == 'llm':
        provs = llm_ocr.available_providers()
        error = None if provs else 'không có khóa NINE_ROUTER_API_KEY (setx hoặc .secrets/khoa_api.env)'
        if provs and check_network:
            ok, reason = llm_ocr.check_connection(provs)
            error = None if ok else f'máy này không gọi được model OCR ({reason})'
        collect = ''
        if error is None and check_network:             # GET /models đạt cả khi tài khoản phía sau combo mất đăng nhập: thử một yêu cầu nhỏ
            ok, kind, reason = llm_ocr.test_model(provs)
            if not ok and kind in llm_ocr.EARLY_STOP_ERROR and not tess_on:
                way = {'tai_khoan_9router': 'Đăng nhập lại tài khoản đó trong dashboard 9router (http://localhost:20128/dashboard)',
                        'khong_duoc_phep': 'Kiểm khóa NINE_ROUTER_API_KEY (setx hoặc .secrets/khoa_api.env) khớp khóa trong dashboard 9router',
                        'het_han_muc': 'Kiểm Quota Tracker trong dashboard 9router (http://localhost:20128/dashboard), đợi hạn mức mở lại '
                                       'hoặc thêm model vào combo'}[kind]
                raise SystemExit(f'✗ Model OCR chưa dùng được — yêu cầu thử (chỉ chữ, không gửi ảnh) bị từ chối: {reason}. {way}, rồi bấm '
                                 'OCR mới lần nữa. Chưa tiếp nhận / OCR hồ sơ nào, phiên giữ nguyên')
            if not ok and kind in llm_ocr.EARLY_STOP_ERROR:
                error = f'yêu cầu thử tới model OCR bị từ chối ({reason})'
            elif not ok:                          # quá tải / mạng chập chờn lúc thử: vẫn chạy, trang lỗi ghi "Chưa OCR xong"
                print(f'   ⚠ Yêu cầu thử tới model OCR chưa được trả lời ({reason}) — vẫn chạy; nếu trang lỗi dồn dập log sẽ báo')
            else:
                collect = '; yêu cầu thử: đạt'
        if error is None and not check_network:         # --skip-ocr: không trang nào được gửi đi, cũng chưa kiểm 9router
            print('   OCR bằng LLM: ' + ', '.join(f"{p['name']} ({p['model']} @ {p['base_url']})" for p in provs)
                  + ' — --skip-ocr: không OCR, không gửi ảnh ra ngoài (chỉ lập manifest + ảnh trang), chưa kiểm kết nối 9router')
        elif error is None:
            print('   OCR bằng LLM: ' + ', '.join(f"{p['name']} ({p['model']} @ {p['base_url']})" for p in provs)
                  + f' — ảnh giấy tờ được gửi ra ngoài máy; chờ tối đa {config.LLM_TIMEOUT:g} s/yêu cầu, dò hướng trang: {config.ROTATE_DETECT}'
                  + (', đọc lại dòng viết tay' if config.LLM_REREAD_HANDWRITING else '') + collect)
        elif tess_on:
            print(f'   ⚠ --engine llm nhưng {error} → dùng Tesseract cục bộ')
            engine = 'tesseract'
        else:
            raise SystemExit(f'✗ --engine llm nhưng {error}; Tesseract đang tắt. OCR chỉ chạy ở máy có 9router — chạy "OCR mới" ở '
                             'máy đó; máy này vẫn chạy được Chỉ tạo lại bảng rà soát và rà soát')
    env['ocr_engine'] = engine
    if engine == 'tesseract' and (not env['tesseract'] or not env['tessdata']):
        print('   ⚠ Thiếu engine OCR: trang scan sẽ được ghi trạng thái "thieu_engine", không coi là đã đọc')
    return engine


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
    parser.add_argument('--loai', choices=KIND_DOSSIER, default='gcn',
                        help='gcn = hồ sơ GCN + GT (mặc định). ddk = đơn đăng ký đất đai chưa có GCN + CCCD (cần --don-vi; nguồn '
                             'dau_vao/bieu_mau_da_ky/<đơn vị>/, mỗi hồ sơ một thư mục con; phiên ddk_<đơn vị>; mã hồ sơ CHUACOGIAY_'
                             '<mã xã>_<tờ>_<thửa> đặt theo tờ / thửa đọc trên đơn)')
    parser.add_argument('--ghi-de', action='store_true',
                        help='Chuyển kết quả OCR cũ của phiên (ho_so/, manifest, tong_ket, ra_soat*.xlsx, bao_cao/, danh_gia/, log/) vào '
                             'dot/<mã>/_cu_<thời gian>/ rồi chạy lại; không xóa gì, không đụng phan_loai/ (Bước 1) và bieu_mau/ (Bước 3). '
                             'Với --don-vi: "Ép chạy lại" — OCR lại mọi hồ sơ của đơn vị')
    parser.add_argument('--khong-sap-xep', action='store_true',
                        help='Không di chuyển PDF rời trong thư mục nguồn vào <Mã>/ trước khi sao chép (mặc định có sắp xếp; '
                             'ảnh chụp trong <Mã>/ vẫn được ghép thành PDF khi chạy --don-vi)')
    parser.add_argument('--ke-ca-da-lam', action='store_true',
                        help='Với --don-vi: OCR cả hồ sơ có mã trong danh sách đã làm của địa bàn (Biểu 1 khai ở dia_ban.json "da_lam" — '
                             'mặc định những hồ sơ này không OCR, log "• N hồ sơ đã có trong <file> (đã làm) — không OCR")')
    parser.add_argument('--ocr-lai', nargs='+', metavar='MÃ', default=None,
                        help='Với --don-vi (hồ sơ GCN): OCR lại các hồ sơ này (đã OCR ở chính phiên ocr_<đơn vị>) như hồ sơ chưa OCR xong — '
                             'kết quả cũ của chúng dời vào _cu_<giờ>/, dòng cũ chưa ai rà soát đặt Loại bỏ, dòng đã rà soát giữ nguyên; '
                             'các hồ sơ khác không đụng (thay cho Ép chạy lại cả đơn vị khi chỉ vài hồ sơ đọc sai / có PDF mới)')
    config.add_locality_argument(parser)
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
    args = parser.parse_args()
    if args.don_vi is not None:
        if config.unit_error(args.don_vi):
            raise SystemExit(f'✗ --don-vi: {config.unit_error(args.don_vi)}')
        args.don_vi = config.unit_name(args.don_vi)
        args.dot = args.dot or (config.dkdd_session_of(args.don_vi) if args.loai == 'ddk' else config.ocr_session_of(args.don_vi))
    elif args.loai == 'ddk':
        parser.error('--loai ddk cần --don-vi <tên thôn> (nguồn dau_vao/bieu_mau_da_ky/<thôn>/)')
    elif not args.dot:
        parser.error('cần --dot <mã phiên> hoặc --don-vi <tên đơn vị>')
    if args.ocr_lai and (args.don_vi is None or args.loai == 'ddk' or args.ghi_de):
        parser.error('--ocr-lai chỉ đi với --don-vi (hồ sơ GCN), không cùng --ghi-de (Ép chạy lại đã OCR lại mọi hồ sơ)')
    config.apply_locality(args)
    td = config.batch_folder(args.dot)
    # quy đổi tờ GCN → BĐĐC theo xã cũ mặc định của thôn (06/11/2026): --don-vi, hoặc đơn vị ghi trong manifest của phiên
    validate.set_unit(args.don_vi or (_read_json(td['BATCH'] / 'manifest.json') or {}).get('don_vi'))

    print('=' * 80)
    print(('BƯỚC 4: OCR ĐƠN ĐĂNG KÝ ĐẤT ĐAI CHƯA CÓ GCN + CCCD' if args.loai == 'ddk' else 'BƯỚC 4: TIẾP NHẬN VÀ OCR HỒ SƠ QUÉT')
          + (f' — ĐƠN VỊ {args.don_vi.upper()}' if args.don_vi else ''))
    print('=' * 80)
    print(f'   Địa bàn: {config.LOCALITY} — phiên: {args.dot} → {td["BATCH"]}')
    config.clean_leftover_temp_folders()      # ảnh trang / đơn sót trong thư mục tạm của lần bị Dừng giữa chừng (cũ hơn 1 giờ) — 12/11/2026
    if args.toa_do or args.toa_do_llm:
        coordinates_session(td['BATCH'], max(1, args.workers), llm=args.toa_do_llm)
        return
    if args.chi_tao_ra_soat:
        target, n = rebuild_review(td['BATCH'])
        print(f'✅ Đã tạo lại bảng rà soát {n} dòng: {target}')
        return
    if args.phan_tich_lai:
        if (_read_json(td['BATCH'] / 'manifest.json') or {}).get('loai') == don_dkdd.DOSSIER_TYPE:   # phiên đơn ĐKĐĐ (06/11/2026)
            target, n, result = reparse_dkdd(td)
            print(f'✅ Đã phân tích lại phiên đơn ĐKĐĐ từ văn bản đã OCR: {n} dòng; bảng rà soát mới: {target}')
            if result['doi']:
                print(f'   ✓ {len(result["doi"])} hồ sơ đổi mã (tách lại PDF, đổi tên thư mục nguồn; kết quả cũ ở _cu_phan_tich_lai_<giờ>/): '
                      + _examples([f'{a} → {b}' for a, b in result['doi']], 10))
            if result['tam']:
                print(f'   ⚠ {len(result["tam"])} hồ sơ vẫn chưa đọc được tờ / thửa (mã tạm): {_examples(result["tam"], 20)} — ở trang Rà soát điền T/U rồi Lưu')
            if result['loi']:
                print(f'   ✗ {len(result["loi"])} hồ sơ không phân tích lại được: ' + '; '.join(f'{k}: {v}' for k, v in result['loi'].items()))
        else:
            target, n = reparse_batch(td['BATCH'])
            print(f'✅ Đã phân tích lại từ văn bản đã OCR: {n} dòng; bảng rà soát mới: {target}')
        m = re.search(r'ra_soat_moi_\d{8}_\d{6}\.xlsx', str(target))
        if m:                                        # rà soát T8-903: bảng cũ không đổi, Bước 5 mặc định vẫn đọc bảng chính
            print(f'   ⚠ Bảng rà soát cũ giữ giá trị máy đọc cũ: Bước 5 chọn bảng {m.group(0)} (giao diện: ô Bảng rà soát; dòng lệnh: '
                  f'--ra-soat "{target}") — xuất trên bảng cũ thì ô máy đọc '
                  'mới khác bảng bị ghi "Người kiểm sửa" trong DoiChieu')
        return
    env = ingest.quick_env_check()
    if args.don_vi and args.loai == 'ddk':            # đơn ĐKĐĐ chưa có GCN (05/11/2026)
        ocr_dkdd_form(args, td, env)
        return
    if args.don_vi:                                   # kiểm engine bên trong, chỉ khi có hồ sơ cần OCR
        ocr_by_unit(args, td, env)
        return
    engine = choose_engine(args.engine, env, check_network=not args.skip_ocr)

    if not args.source:
        raise SystemExit('✗ Thiếu --source')
    out_dir = td['BATCH']
    source = Path(args.source)
    if not source.exists():
        raise SystemExit(f'✗ Không thấy nguồn {source}')
    old = config.old_ocr_result(td)                    # phan_loai/ (Bước 1), bieu_mau/ (Bước 3) cùng thư mục đợt → không tính
    if old and not args.ghi_de:
        raise SystemExit(f'✗ Đã có kết quả OCR cho phiên {args.dot} tại {td["BATCH"]} ({", ".join(x.name for x in old)}); '
                         'thêm --ghi-de (giao diện: "Ép chạy lại") để dọn sang _cu_<thời gian>/ và OCR lại, hoặc dùng mã phiên khác')
    if args.ghi_de and old:
        if source.is_file():                          # kiểm tra nguồn TRƯỚC khi đụng kết quả cũ
            error_zip = ingest.check_zip(source)
            if error_zip:
                raise SystemExit('✗ ZIP bị từ chối:\n  - ' + '\n  - '.join(error_zip))
        try:
            old_dir = convert_result_old(td, old)
        except OSError as e:
            raise SystemExit(f'✗ --ghi-de: {e}')
        print(f'   ⚠ --ghi-de: kết quả OCR cũ ({", ".join(x.name for x in old)}) đã chuyển vào {old_dir.name}/ — xóa tay khi chắc không cần')

    canh0 = []
    if source.is_dir() and not args.khong_sap_xep:
        print(f'\n[0] Sắp xếp PDF rời trong {source} vào thư mục từng hồ sơ')
        res = ingest.sort_tree(source)
        moved = [r for r in res if r[1] and not r[2]]
        canh0 = [(name, note) for name, sub, note in res if note]
        for name, sub, note in res:
            if not note:
                print(f'   ✓ {name}' + (f' → {sub}/' if sub else ''))
        for ln in gather_side_report(canh0):                # gom theo loại (31/10/2026); bản đầy đủ: write_side_report_only_detail
            print(ln)
        print(f'   Đã chuyển {len(moved)} file vào {len({r[1] for r in moved})} thư mục hồ sơ' if moved
              else '   Không có PDF rời cần sắp xếp (hồ sơ đã nằm trong thư mục riêng)')
    out_dir.mkdir(parents=True, exist_ok=True)
    if canh0:
        print(f'   Danh sách đầy đủ cảnh báo ở [0]: {write_side_report_only_detail(td, canh0, f"Bước 4 — cảnh báo sắp xếp nguồn {source}")}')

    print(f'\n[1] Tiếp nhận {args.source} → {td["DOSSIER"]} (mỗi hồ sơ một thư mục)')
    batch_dir, entries = ingest.ingest(source, td['DOSSIER'])
    write_json(out_dir / 'manifest.json', {'batch_id': args.dot, 'dot': args.dot, 'dia_ban': config.LOCALITY, 'nguon': str(args.source),
                                         'thu_muc': str(batch_dir), 'thoi_gian': datetime.now().isoformat(timespec='seconds'),
                                         'moi_truong': env, 'files': ingest.manifest_to_dicts(entries)})
    n_ok = sum(1 for e in entries if e.trang_thai == 'ok')
    n_skip = sum(1 for e in entries if e.trang_thai == 'bo_qua')
    n_err = sum(1 for e in entries if e.trang_thai == 'loi')
    groups = ingest.group_by_dossier(entries)
    n_enough = sum(1 for d in groups.values() if d['GCN'] and d['GT'])
    n_only_gcn = sum(1 for d in groups.values() if d['GCN'] and not d['GT'])
    n_only_gt = len(groups) - n_enough - n_only_gcn
    print(f'   PDF hợp lệ: {n_ok} → {len(groups)} hồ sơ ({n_enough} đủ GCN+GT'
          + (f', {n_only_gcn} chỉ có GCN' if n_only_gcn else '') + (f', {n_only_gt} chỉ có GT' if n_only_gt else '')
          + f'); bỏ qua: {n_skip}; lỗi: {n_err}')
    for ln in gather_side_report(intake_summary(entries)):      # gom theo loại; bản đầy đủ ở manifest → tab của bảng rà soát
        print(ln)
    if intake_summary(entries):
        print('   (danh sách đầy đủ: sheet "File bỏ qua - cảnh báo" của bảng rà soát)')

    workers = max(1, args.workers)
    all_rows, stats, dossier_error, t0, t1 = ocr_dossiers(groups, batch_dir, out_dir, args.skip_ocr, engine, workers)
    total_paper = (t1 - t0).total_seconds()

    # Bảng rà soát sửa được + file bỏ qua
    review_table = write_review(out_dir, all_rows, entries, groups)

    summary = total_result(args.dot, entries, groups, all_rows, stats, env, t0, t1, dossier_error=dossier_error)
    write_json(out_dir / 'tong_ket.json', summary)

    print('\n' + '=' * 80)
    print('✅ HOÀN THÀNH OCR' + (f' — {len(dossier_error)} HỒ SƠ LỖI, CHƯA OCR' if dossier_error else '')
          + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'📁 {out_dir}')
    print(f'   Bước tiếp: mở {review_table} (hoặc trang Rà soát OCR), đối chiếu với ảnh trong ho_so/<Mã>/, sửa giá trị và đặt "Đã kiểm" cho từng dòng')
    print(f'⏱ Tổng thời gian OCR: {total_paper / 60:.1f} phút ({t0:%H:%M:%S} → {t1:%H:%M:%S}, {len(groups)} hồ sơ, {workers} hồ sơ chạy cùng lúc)')
    print(f'   PDF hợp lệ {n_ok} / bỏ qua {n_skip} / lỗi {n_err}; hồ sơ {len(groups)} ({n_enough} đủ GCN+GT, {n_only_gcn} chỉ GCN, {n_only_gt} chỉ GT); '
          f'trang OK {stats["trang_ok"]} (LLM {stats["trang_llm"]}, Tesseract {stats["trang_tesseract"]}, text layer {stats["trang_text_layer"]}), lỗi {stats["trang_loi"]}, thiếu engine {stats["trang_thieu_engine"]}'
          + (f'; HẾT HẠN MỨC {stats["trang_het_han_muc"]} trang' if stats['trang_het_han_muc'] else '')
          + (f'; CHƯA OCR {stats["trang_chua_ocr"]} trang' + (f' ({cause_summary(stats["nguyen_nhan"])})' if stats.get('nguyen_nhan') else '')
             if stats['trang_chua_ocr'] else '')
          + (f'; KHÔNG GỬI MODEL {stats["trang_chan"]} trang (config.LLM_SEND_ALLOWED)' if stats.get('trang_chan') else ''))
    print(f'   Dòng người–thửa: {len(all_rows)}; đủ C/D/I/J: {summary["du_CDIJ"]}; cần bổ sung: {summary["can_bo_sung"]}; '
          f'có vấn đề phải kiểm: {summary["dong_co_van_de"]}')
    print('=' * 80)
    if dossier_error:                             # mã thoát 1 khi có hồ sơ lỗi; kết quả các hồ sơ khác đã ghi đủ
        items = list(dossier_error)
        then = [m for m in items if dossier_error[m] == POOL_BREAK]
        way = 'Sửa / xin lại file PDF rồi chạy' if not then else (
            f'{len(then)} hồ sơ ({", ".join(then[:8])}{"…" if len(then) > 8 else ""}) rơi vì tiến trình con bị ngắt (thiếu RAM / lỗi bản địa, thường '
            'không phải lỗi file): giảm "Hồ sơ xử lý song song" (--workers)'
            + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(then) < len(items) else '') + '; rồi chạy')
        use = [m for m in items if dossier_error[m] == STOP_EARLY]
        if use:
            way = (f'{len(use)} hồ sơ chưa OCR vì Bước 4 ngừng sớm (tài khoản trong 9router mất đăng nhập): {WAY_STOP_EARLY}'
                    + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(use) < len(items) else '') + '; rồi chạy')
        raise SystemExit(f'✗ {len(items)} hồ sơ lỗi khi OCR ({", ".join(items[:8])}{"…" if len(items) > 8 else ""}) — xem dòng ✗ ở trên; bảng rà soát '
                         f'có một dòng "Chưa OCR xong" cho mỗi hồ sơ này, các hồ sơ khác rà soát được ngay. {way} '
                         'Bước 4 riêng các hồ sơ đó với mã phiên mới (đặt "Loại bỏ" cho dòng "Chưa OCR xong" ở phiên này)')


def ocr_dossiers(groups, batch_dir, out_dir, skip_ocr, engine, workers, by_unit=False, item='2', id_first=None, pending=None):
    """[2] của Bước 4 (một máy): OCR từng hồ sơ của groups (mỗi hồ sơ một việc, workers > 1 thì song song — hồ sơ nào xong in trước),
    một hồ sơ lỗi không dừng cả lượt (dòng ✗ + một dòng chờ "Chưa OCR xong"). → (dòng xếp theo (Mã, n), thống kê trang, {mã: lỗi},
    lúc bắt đầu, lúc xong). theo_don_vi: lời khuyên theo luồng OCR theo đơn vị (process_ho_so nhận thêm id_dau, theo_don_vi); id_dau
    {mã: số ID dòng đầu} (thiếu mã = 1); chua_xong (dict, tùy chọn) nhận {mã: số trang chưa OCR được} của hồ sơ còn trang lỗi; muc:
    số mục in ra. Có RapidOCR: hồ sơ nào xong thì tọa độ ô của nó được tính ở MỘT luồng nền của tiến trình này (_province_frame — một model
    cho cả lượt, GPU nếu có); hết hồ sơ thì chờ luồng nền tính nốt."""
    print(f'\n[{item}] Đọc và OCR {len(groups)} hồ sơ' + (f' ({workers} tiến trình song song)' if workers > 1 else '') + '...')
    all_rows = []
    stats = {'ho_so': len(groups), 'trang_ok': 0, 'trang_loi': 0, 'trang_thieu_engine': 0, 'trang_text_layer': 0, 'trang_llm': 0,
             'trang_tesseract': 0, 'trang_het_han_muc': 0, 'trang_chua_ocr': 0, 'trang_chan': 0}
    jobs = {code: (code, docs, batch_dir, out_dir, skip_ocr, engine) + (((id_first or {}).get(code, 1), True) if by_unit else ())
            for code, docs in groups.items()}
    dossier_error = {}                            # mã → lỗi: một hồ sơ lỗi không dừng cả phiên (như vong_nhan_viec của phiên nhiều máy)
    t0 = datetime.now()
    report, nn_total, remove = OverlappingFormWarning(by_unit), Counter(), []     # cảnh báo lỗi dồn dập, trang lỗi theo nguyên nhân, hồ sơ ngừng sớm
    llm_total = {}                             # số đếm lời gọi model cộng từ mọi hồ sơ (kể cả hồ sơ ném lỗi giữa chừng — e.llm của _count_llm)
    has_frame = not skip_ocr and toa_do.has_rapidocr()
    if not skip_ocr and not has_frame and (reason := toa_do.rapidocr_reason()) and reason != toa_do.MISSING_RAPIDOCR:
        print(toa_do.frame_warning(reason), flush=True)   # có rapidocr mà không chạy được (28/11/2026: mất thư mục cv2): báo, đừng im
    frame = ThreadPoolExecutor(max_workers=1) if has_frame else None    # tọa độ ô, một RapidOCR cho cả lượt
    frame_work, frame_count = [], {}

    def _done(i, code, rows, n_issues, st):
        paper = st.pop('giay', 0.0)
        nn = st.pop('nguyen_nhan', None) or {}
        llm_ocr.add_counters(llm_total, st.pop('llm', None))
        if pending is not None and st.get('trang_loi', 0) + st.get('trang_thieu_engine', 0):
            pending[code] = st.get('trang_loi', 0) + st.get('trang_thieu_engine', 0)
        for k, v in st.items():
            stats[k] += v
        all_rows.extend(rows)
        docs = groups[code]
        print(f'   • [{i}/{len(groups)}] {code}: GCN {len(docs["GCN"])} file, GT {len(docs["GT"])} file '
              f'→ {len(rows)} dòng người–thửa; vấn đề: {n_issues}  ({paper:.0f} s, tổng {(datetime.now() - t0).total_seconds() / 60:.1f} phút)', flush=True)
        nn_total.update(nn)
        side = report.add(i, st.get('trang_ok', 0), nn)
        if side:
            print(side, flush=True)
        if frame:
            frame_work.append(frame.submit(_province_frame, code, docs, batch_dir, out_dir, frame_count))

    def _error(i, code, e):
        llm_ocr.add_counters(llm_total, getattr(e, 'llm', None))
        dossier_error[code] = POOL_BREAK if isinstance(e, BrokenProcessPool) else f'{type(e).__name__}: {e}'
        all_rows.extend(_row_dossier_error(code, groups[code], dossier_error[code], by_unit))
        print(f'   ✗ [{i}/{len(groups)}] {code}: lỗi khi OCR — {dossier_error[code]}', flush=True)

    try:
        if workers == 1:
            for i, (code, job) in enumerate(jobs.items(), 1):
                if report.stop:                      # tài khoản 9router mất đăng nhập: không nhận hồ sơ mới
                    remove.append(code)
                    continue
                try:
                    result = process_dossier(*job)
                except Exception as e:  # noqa: BLE001 — một hồ sơ lỗi không dừng cả phiên
                    _error(i, code, e)
                    continue
                _done(i, code, *result)
        else:                                     # hồ sơ nào xong in trước (as_completed), không chờ hồ sơ chậm nhất
            with ProcessPoolExecutor(max_workers=workers) as pool:
                futs = {pool.submit(process_dossier_star, job): code for code, job in jobs.items()}
                for i, fut in enumerate(as_completed(futs), 1):
                    if fut.cancelled():
                        remove.append(futs[fut])
                        continue
                    try:
                        result = fut.result()
                    except Exception as e:  # noqa: BLE001 — như trên; tiến trình con bị ngắt → BrokenProcessPool cho mọi hồ sơ còn lại (_loi ghi POOL_BREAK)
                        _error(i, futs[fut], e)
                        continue
                    _done(i, futs[fut], *result)
                    if report.stop:                  # hủy hồ sơ chưa bắt đầu; hồ sơ đang chạy làm nốt
                        for f in futs:
                            f.cancel()
    finally:
        if frame and sys.exc_info()[0]:     # vòng OCR vỡ (BrokenProcessPool lúc submit, Ctrl+C): không để luồng tọa độ ô giữ tiến trình (11/11/2026)
            frame.shutdown(wait=False, cancel_futures=True)
    if frame:                                 # tọa độ ô của các hồ sơ xong sau cùng: chờ luồng nền rồi mới tổng kết
        remaining = sum(not f.done() for f in frame_work)
        if remaining:
            print(f'   · Đang tính nốt tọa độ ô cho {remaining} hồ sơ…', flush=True)
        frame.shutdown(wait=True)
        page = sum(f.result() for f in frame_work)
        if page:
            print(f'   · Tọa độ ô: {page} trang, RapidOCR chạy {toa_do.reader_machine() or "trên máy này"}', flush=True)
        collect = frame_count.get('thu', 0)
        if collect and 2 * page <= collect:          # 0/N trang (hay lỗi hàng loạt): gan_khung nuốt lỗi từng trang — báo một dòng
            print(toa_do.frame_warning(frame_count.get('ly_do') or toa_do.PAGE_ERROR, page, collect), flush=True)
    for code in remove:                             # như hồ sơ lỗi: dòng chờ "Chưa OCR xong", chưa có JSON nên lần OCR mới sau làm
        dossier_error[code] = STOP_EARLY
        all_rows.extend(_row_dossier_error(code, groups[code], STOP_EARLY, by_unit))
    if remove:
        print(f'   ✗ Ngừng nhận hồ sơ mới: {len(remove)} hồ sơ chưa OCR ({_examples(sorted(remove))}) — '
              + ('lần OCR mới sau sẽ làm' if by_unit else 'chạy lại với mã phiên mới'), flush=True)
    stats['nguyen_nhan'] = dict(nn_total)      # câu tổng kết: trang lỗi theo nguyên nhân (total_result.json chỉ lấy PAGE_KEYS)
    all_rows.sort(key=lambda r: (r['_ma_ho_so'], int(r['_id'].rsplit('#', 1)[1])))
    t1 = datetime.now()
    total_paper = (t1 - t0).total_seconds()
    if groups:
        print(f'   ⏱ {len(groups)} hồ sơ trong {total_paper / 60:.1f} phút — trung bình {total_paper / len(groups):.0f} giây/hồ sơ '
              f'({workers} hồ sơ chạy cùng lúc)', flush=True)
    if llm_total:                              # total_result.json 'llm' (total_result), dòng tổng trong log
        stats['llm'] = llm_total
        print(row_total_llm(llm_total, len(groups) - len(remove), stats['trang_llm']), flush=True)
    keep = 'chỉ hồ sơ chưa OCR xong được OCR lại, hồ sơ đã OCR tốt và bảng đã rà soát giữ nguyên'
    by_nn = f' — theo nguyên nhân: {cause_summary(nn_total)}' if len(nn_total) > 1 else ''
    if stats['trang_het_han_muc']:
        print(f'\n✗ HẾT HẠN MỨC 9router: {stats["trang_het_han_muc"]} trang chưa OCR được{by_nn}.\n'
              '   Kiểm Quota Tracker trong dashboard 9router (http://localhost:20128/dashboard), đợi hạn mức mở lại hoặc thêm model vào combo,\n'
              + (f'   rồi bấm OCR mới lần nữa (bảng rà soát ghi rõ hồ sơ/trang "Chưa OCR xong"): {keep}.' if by_unit else
                 '   rồi chạy lại các hồ sơ bị ảnh hưởng với mã phiên mới (bảng rà soát ghi rõ hồ sơ/trang bị ảnh hưởng).'), flush=True)
    elif stats['trang_chua_ocr']:
        result_load = sum(nn_total[x] for x in llm_ocr.OVERLOADED)
        way = '; '.join(c for n, c in ((nn_total['tai_khoan_9router'], 'đăng nhập lại tài khoản đó trong dashboard 9router'),
                                        (nn_total['khoa_sai'], 'kiểm khóa NINE_ROUTER_API_KEY khớp dashboard 9router'),
                                        (result_load, 'giảm "Hồ sơ xử lý song song", kiểm dashboard 9router')) if n)
        print(f'\n✗ {stats["trang_chua_ocr"]} trang chưa OCR được — {cause_summary(nn_total) or "lỗi nhà cung cấp"} (dòng ✗ từng hồ sơ ở '
              'trên); các hồ sơ đó được phân loại "Chưa OCR xong": ' + (f'{way}, rồi ' if way else '')
              + (f'bấm OCR mới lần nữa — {keep}.' if by_unit else 'chạy lại với mã phiên mới.'), flush=True)
    return all_rows, stats, dossier_error, t0, t1


# ------------------------------------------------------------------------------------------- OCR theo đơn vị (--don-vi, 29/10/2026)
def _read_json(p):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _from_dict(files):
    return [ingest.ManifestEntry(**{k: v for k, v in e.items() if k in ingest.ManifestEntry.__dataclass_fields__}) for e in files]


def _arrange_row(rows):
    """Dòng theo (Mã, n) như bảng một máy (dòng chờ '<Mã>#0' đứng đầu hồ sơ)."""
    def n(r):
        x = str(r.get('_id') or '').rsplit('#', 1)[-1]
        return int(x) if x.isdigit() else 10 ** 6
    return sorted(rows, key=lambda r: (r.get('_ma_ho_so') or '', n(r)))


def file_other_map_done_ocr(rels, done, source, batch_dir=None):
    """Hồ sơ đã OCR (da: các mục config.ocr_done_dossier của mã đó) → PDF nào trong nguồn (rels, đường dẫn trong thư mục đơn vị) KHÁC mọi
    bản đã OCR: bản sao cùng tên đầy đủ, cùng kích thước và cùng giờ sửa (tiếp nhận chép bằng copy2, giữ giờ sửa) là cùng file, không
    thì so sha256 với bản sao cùng kích thước. Phiên đã OCR không còn bản PDF nào của hồ sơ (chỉ còn JSON) → không có gì để so, không báo. → [đường dẫn]."""
    map = [(x['phien'], x['thu_muc'], t, sz) for x in done for t, (sz, _) in x['pdf'].items()]
    base = Path(batch_dir) if batch_dir is not None else config.BATCH_DIR
    other = []
    if not map:
        return other
    for rel in rels:
        f = source / rel
        sz = f.stat().st_size if f.is_file() else None
        name = ingest.destination_name(rel).casefold()
        hardware = [base / b[0] / 'ho_so' / b[1] / b[2] for b in map if b[3] == sz]
        if any(c.name.casefold() == name and c.is_file() and c.stat().st_mtime_ns == f.stat().st_mtime_ns for c in hardware):
            continue
        sha = ingest.sha256_of(f) if hardware and f.is_file() else None
        if not (sha and any(c.is_file() and ingest.sha256_of(c) == sha for c in hardware)):
            other.append(rel)
    return other


def merge_manifest(old, entries_new, entries_source, batch, unit, source, env, run_info=None, set_code=()):
    """manifest.json của phiên OCR theo đơn vị sau một lần chạy: mục cũ giữ nguyên (mục cùng đường dẫn được thay — hồ sơ lỗi lần trước
    tiếp nhận lại), thêm mục của hồ sơ vừa tiếp nhận; mục 'bo_qua' không đường dẫn (file tên sai / ZIP / file thay trong nguồn, ghi chú
    tiếp nhận) chỉ giữ của lần này. bo_ma (dossier_code_key): hồ sơ OCR lại lần này — bỏ MỌI mục cũ của chúng (file đã thay / bớt trong
    nguồn không còn treo trong manifest). lan: bản ghi lần chạy (thêm vào 'lan_chay')."""
    old = old or {}
    duration_text = datetime.now().isoformat(timespec='seconds')
    new = ingest.manifest_to_dicts(entries_new)

    def key(e):
        return (e.get('duong_dan') or '').replace('\\', '/').casefold(), e.get('ten_file') or ''
    k_new = {key(e) for e in new if e.get('duong_dan')}
    remove = set(set_code)
    files = [e for e in old.get('files') or [] if e.get('duong_dan') and key(e) not in k_new
             and not (remove and config.dossier_code_key(e.get('ma_ho_so') or '') in remove)] + new
    files += ingest.manifest_to_dicts(entries_source)
    return {'batch_id': batch, 'dot': batch, 'dia_ban': config.LOCALITY, 'don_vi': unit, 'nguon': str(source), 'thu_muc': old.get('thu_muc') or '',
            'thoi_gian': old.get('thoi_gian') or duration_text, 'cap_nhat': duration_text, 'moi_truong': env, 'files': files,
            'lan_chay': list(old.get('lan_chay') or []) + ([run_info] if run_info else [])}


def merge_total_result(old, batch, entries, groups, rows_new, stats_new, env, t0, t1, dossier_error_new, done_collect, run_info=None, add=None,
                 pending_new=None, dossier_redo=(), ocr_again_new=None, done_from_json=()):
    """tong_ket.json của phiên OCR theo đơn vị sau một lần chạy: phần theo file / hồ sơ tính lại từ manifest gộp (entries, groups); số
    trang và số dòng = cũ + lần này (rows_moi, stats_moi: hồ sơ vừa OCR, dòng chờ của hồ sơ vừa lỗi, hồ sơ bù từ JSON); dòng chờ cũ của
    hồ sơ lần này thử lại (da_thu, cu['ho_so_loi']) và dòng / trang của kết quả cũ của hồ sơ OCR lại (hs_lam_lai: JSON cũ đã dời vào
    _cu_) bị trừ; ho_so_loi = cũ chưa thử lại + lỗi lần này; giờ OCR cộng dồn. 'ho_so_chua_xong' {mã: số trang chưa OCR được} = cũ trừ
    hồ sơ lần này OCR (lại) và hồ sơ xong_tu_json (JSON hiện có đã đủ trang — lần OCR lại trước dừng trước khi ghi tong_ket, R4-3) +
    chua_xong_moi (hồ sơ lần này / bù từ JSON còn trang lỗi) — OCR lại xong hẳn thì bỏ, vẫn lỗi thì giữ; 'ocr_lai' {mã: {'lan': số lần
    OCR lại, 'id_dau', 'id_cuoi'}}: ocr_lai_moi (hồ sơ OCR lại lần này: số ID dòng đầu / lớn nhất đã dùng) cộng một lần; mục cũ giữ cả
    khi hồ sơ tạm ra khỏi manifest (mọi PDF bị thay bằng file hỏng — R4-2). Nối bảng xong thì mục có thêm 'da_noi': true ([5] của
    ocr_by_unit); OCR lại lần nữa thì mục mới lại chưa có."""
    old = old or {}
    error_old = dict(old.get('ho_so_loi') or {})
    error = {m: v for m, v in error_old.items() if m not in done_collect and m in groups}
    error.update(dossier_error_new)
    account = total_result(batch, entries, groups, rows_new, stats_new, env, t0, t1, dossier_error=error)
    residence = [r for m, v in error_old.items() if m in done_collect and m in groups for r in _row_dossier_error(m, groups[m], v)]
    residence += [r for dossier in dossier_redo for r in _row_from_json(dossier)]
    for k in ('dong_sau_tach', 'du_CDIJ', 'can_bo_sung', 'dong_co_van_de', *PAGE_KEYS):
        account[k] = account.get(k, 0) + int(old.get(k) or 0)
    for k, v in count_page_json(dossier_redo).items():
        account[k] -= v
    if old.get('llm') or account.get('llm'):                # số đếm lời gọi model: cộng dồn mọi lần chạy (token của lần OCR trước vẫn đã dùng)
        account['llm'] = llm_ocr.add_counters(llm_ocr.add_counters({}, old.get('llm')), account.get('llm'))
    account['dong_sau_tach'] -= len(residence)
    account['du_CDIJ'] -= sum(1 for r in residence if str(r.get('_phan_loai') or '').startswith('Đủ'))
    account['can_bo_sung'] -= sum(1 for r in residence if not str(r.get('_phan_loai') or '').startswith('Đủ'))
    account['dong_co_van_de'] -= sum(1 for r in residence if r.get('_issues'))
    if not done_collect:                                    # không OCR gì lần này: giữ giờ OCR cũ
        account['ocr_ket_thuc'] = old.get('ocr_ket_thuc') or ''
    account['ocr_bat_dau'] = old.get('ocr_bat_dau') or account['ocr_bat_dau']
    account['ocr_tong_giay'] = int(old.get('ocr_tong_giay') or 0) + (account['ocr_tong_giay'] if done_collect else 0)
    done = {config.dossier_code_key(m) for m in done_from_json}
    cx = {m: v for m, v in (old.get('ho_so_chua_xong') or {}).items()
          if m not in done_collect and m in groups and config.dossier_code_key(m) not in done}
    cx.update(pending_new or {})
    ol = {m: dict(v) for m, v in (old.get('ocr_lai') or {}).items() if isinstance(v, dict)}
    for m, v in (ocr_again_new or {}).items():
        ol[m] = {'lan': int((ol.get(m) or {}).get('lan') or 0) + 1, **v}
    account.update({'ho_so_chua_xong': cx} if cx else {})
    account.update({'ocr_lai': ol} if ol else {})
    account.update(add or {})
    account['lan_chay'] = list(old.get('lan_chay') or []) + ([run_info] if run_info else [])
    return account


def _row_from_json(dossier):
    rows = []
    for n, r in enumerate(dossier.get('rows') or [], 1):
        r.setdefault('_id', f"{dossier['ma_ho_so']}#{n}")
        rows.append(r)
    return review.restore_dates(rows)


def _item_from_json(dossier, folder):
    """Mục manifest dựng lại từ JSON hồ sơ (hồ sơ có JSON mà manifest không có: lần trước ngắt sau khi OCR, trước khi ghi manifest)."""
    return [ingest.ManifestEntry(ten_file=d['file'], duong_dan=f'{folder}/{d["file"]}', sha256=d.get('sha256') or '',
                                 ma_ho_so=dossier['ma_ho_so'], loai=d['loai'], ghi_chu_ten=d.get('ghi_chu_ten') or '',
                                 so_trang=len(d.get('pages') or []), trang_thai='ok',
                                 canh_bao=['Dựng lại từ JSON hồ sơ: lần OCR trước ngắt trước khi ghi manifest'])
            for d in dossier.get('documents') or [] if d.get('file') and d.get('loai') in ingest.OCR_TYPES]


def _json_session(out_dir):
    """JSON hồ sơ của phiên → {dossier_code_key: (tên thư mục <Mã>, hàm đọc → dict | None)}: mọi JSON trong ho_so/ — chỉ đọc khi cần bù."""
    out = {}
    for p in ingest.find_dossier_json(out_dir):
        out[config.dossier_code_key(p.parent.name)] = (p.parent.name, lambda p=p: _read_json(p))
    return out


def ocr_by_unit(args, td, env):
    """--don-vi: OCR theo đơn vị (docstring đầu file). [0] sắp xếp + liệt kê nguồn của đơn vị, [1] đối chiếu
    với hồ sơ đã OCR của mọi phiên (config.ocr_done_dossier) — hồ sơ chưa OCR xong ở chính phiên này (tong_ket 'ho_so_chua_xong') thì OCR
    lại: đọc JSON cũ (số ID dòng, giá trị máy đọc cũ), dời ho_so/<Mã>/ cũ vào _cu_<giờ>/ho_so/, [2] tiếp nhận hồ sơ chưa OCR / OCR lại
    vào ho_so/ đang có, [3] OCR, [4] gộp manifest + tong_ket (ghi nguyên tử, TRƯỚC khi đụng bảng),
    [5] nối dòng vào mọi bảng rà soát của phiên (dòng cũ của hồ sơ OCR lại còn "Chưa kiểm" → Loại bỏ)."""
    unit, batch, out_dir = args.don_vi, args.dot, td['BATCH']
    source = Path(args.source) if args.source else config.ocr_source_folder(unit)
    print(f'   Đơn vị OCR: {unit} — nguồn {source}')
    owner_session = config.other_unit_of_session(td, unit)
    if owner_session:                                         # TRƯỚC mọi việc ghi (sắp nguồn, Ép chạy lại dời kết quả cũ)
        raise SystemExit(f'✗ Phiên {batch} đang là phiên OCR của đơn vị "{owner_session}" — đơn vị "{unit}" ra cùng mã phiên (tên chỉ khác dấu / '
                         'ký tự) nhưng hồ sơ nằm ở thư mục khác: dừng, không OCR, để hồ sơ hai đơn vị không dồn vào một bảng rà soát và '
                         'Ép chạy lại của đơn vị này không dời mất kết quả của đơn vị kia. Đổi tên một thôn / tổ cho khác chữ '
                         f'({config.declared_locality_sentence("thon")}), hoặc chạy dòng lệnh với --dot <mã phiên khác>')
    print('\n[0] Sắp xếp và liệt kê hồ sơ của đơn vị')
    if source.is_file():
        raise SystemExit('✗ --don-vi: nguồn phải là thư mục của đơn vị (ZIP tải lên qua giao diện được giải nén vào đó)')
    res = ingest.sort_tree(source) if source.is_dir() and not args.khong_sap_xep else []
    join = ingest.merge_image_tree(source) if source.is_dir() else []
    for tm, pdf, n, note, image in join:       # ảnh chụp → PDF (02/11/2026): trước khi liệt kê, PDF ghép được OCR luôn lần này
        print(f'   ✓ ghép {len(image)} ảnh → {pdf} ({n} trang)' + (f' — {note}' if note else '') if pdf
              else f'   ⚠ {tm}/: {len(image)} ảnh {note}')
    if join:
        print(f'   Đã ghép ảnh của {sum(1 for g in join if g[1])} hồ sơ thành PDF (ảnh gốc ở <Mã>/{ingest.MERGED_IMAGE_FOLDER}/)')
    files = [p.relative_to(source).as_posix() for p in source.rglob('*') if p.is_file()] if source.is_dir() else []
    moved = [r for r in res if r[1] and not r[2]]
    canh0 = [(name, note) for name, sub, note in res if sub and note]      # tên sai: phan_tich_nguon dưới đây
    for name, sub, note in res:
        if sub and not note:
            print(f'   ✓ {name} → {sub}/{ingest.destination_name(name)}')
    for ln in gather_side_report(canh0):                    # gom theo loại (31/10/2026); bản đầy đủ: write_side_report_only_detail
        print(ln)
    if moved:
        print(f'   Đã xếp {len(moved)} file vào {len({r[1] for r in moved})} thư mục hồ sơ')
    dossier, wrong, zips = ingest.analyze_source(files)
    print(f'   Nguồn có {len(dossier)} hồ sơ ({sum(len(v) for v in dossier.values())} PDF)')
    item_source = [(rel, why, 'bo_qua') for rel, why in wrong] + [(rel, 'ZIP trong thư mục đơn vị không được đọc') for rel in zips]
    for ln in gather_side_report(item_source):
        print(ln)
    muc0 = canh0 + item_source
    criteria_de0 = f'Bước 4 — cảnh báo sắp xếp / liệt kê nguồn của đơn vị {unit} ({source})'

    print('\n[1] Đối chiếu với hồ sơ đã OCR của địa bàn (mọi phiên) và danh sách đã làm')
    # Danh sách đã làm (Biểu 1 — da_lam.py, 07/11/2026): hồ sơ có mã trong đó không OCR (kể cả --ghi-de), trừ khi --ke-ca-da-lam
    import da_lam
    data, side_data = (None, '') if args.ke_ca_da_lam else da_lam.hay_none()
    if side_data:
        print(f'   ⚠ {side_data}')
    done_set = da_lam.split_by_code(data, list(dossier))
    for code in done_set:
        dossier.pop(code)
    if done_set:
        print(f'   • {len(done_set)} hồ sơ đã có trong {data.name} (đã làm) — không OCR: '
              + ', '.join(f'{code} ({da_lam.sentence_row(items)})' for code, items in list(done_set.items())[:30])
              + (f' … (+{len(done_set) - 30})' if len(done_set) > 30 else '') + '; muốn OCR: --ke-ca-da-lam')
    elif data is not None:
        print(f'   • Danh sách đã làm {data.summary()}: không hồ sơ nào của nguồn có trong đó')
    if args.ghi_de:
        done = {}
        print('   --ghi-de (Ép chạy lại): OCR lại MỌI hồ sơ của đơn vị' + (' (trừ hồ sơ đã làm)' if done_set else ''))
    else:
        done = config.ocr_done_dossier(only_code=list(dossier)) if dossier else {}
    key = config.dossier_code_key
    # RV-4: hồ sơ có JSON ở CHÍNH phiên này mà còn trang chưa OCR được (total_result 'ho_so_chua_xong') là chưa OCR xong: OCR lại cả hồ sơ vào cùng phiên. Đã OCR ở phiên cũ theo ngày thì vẫn bỏ qua (người dùng chốt).
    tk0 = None if args.ghi_de or not td['SUMMARY'].exists() else _read_json(td['SUMMARY'])
    cx_account = {key(m): n for m, n in ((tk0 or {}).get('ho_so_chua_xong') or {}).items()}
    again_account = {key(m): v for m, v in ((tk0 or {}).get('ocr_lai') or {}).items() if isinstance(v, dict)}
    new, set_result, replace, redo = {}, {}, {}, {}
    # Hồ sơ chưa OCR xong: đọc JSON hiện có ngay — giá trị máy đọc cũ để biết dòng cũ người kiểm đã sửa
    # chưa, số ID đã dùng, số dòng / trang cũ trừ khỏi total_result. JSON đã đủ trang (lần OCR lại trước xong mà dừng trước khi ghi total_result —
    # R4-3) thì không OCR lại: tính là đã OCR, bỏ khỏi 'ho_so_chua_xong', dòng của nó bù từ JSON ở [5] nếu bảng chưa có.
    dossier_old, tm_old, done_2 = {}, {}, {}
    # --ocr-lai (14/11/2026, trang Chạy bước OCR "OCR lại hồ sơ chọn"): hồ sơ đã OCR ở CHÍNH phiên này đi đường OCR lại như hồ sơ chưa OCR
    # xong (kết quả cũ vào _cu_, dòng cũ chưa rà soát → Loại bỏ); đã OCR ở phiên khác / không có trong nguồn / đã làm → chỉ báo
    choose = {key(m): m for m in args.ocr_lai or []}
    choose_again, choose_other = [], []
    for code, rels in dossier.items():
        d = done.get(key(code))
        if not d:
            new[code] = rels
            continue
        x = next((x for x in d if x['phien'] == batch), None) if key(code) in cx_account or key(code) in choose else None
        if key(code) in choose and x is None:
            choose_other.append(f'{code} (đã OCR ở phiên {", ".join(dict.fromkeys([y["phien"] for y in d]))})')
        if x is not None:
            dossier_2 = _read_json(td['DOSSIER'] / x['thu_muc'] / x['json'][0])
            if not isinstance(dossier_2, dict):
                print(f'   ⚠ {code}: không đọc được JSON kết quả cũ ({x["thu_muc"]}/{x["json"][0]}) — chưa OCR lại hồ sơ này (Ép chạy lại để OCR '
                      'lại cả đơn vị)')
                continue
            if page_pending(dossier_2) or key(code) in choose:
                redo[code], dossier_old[code], tm_old[code] = rels, dossier_2, x['thu_muc']   # OCR lại với PDF hiện có trong nguồn: không so "PDF khác"
                if key(code) in choose and key(code) not in cx_account:
                    choose_again.append(code)
                continue
            done_2[code] = dossier_2
        set_result[code] = d
        other = file_other_map_done_ocr(rels, d, source)
        if other:
            replace[code] = other
    by_session = {}
    for code, d in set_result.items():
        by_session.setdefault(', '.join(dict.fromkeys([x['phien'] for x in d])), []).append(code)
    for p, mas in by_session.items():
        print(f'   • {len(mas)} hồ sơ đã OCR ở phiên {p} — bỏ qua: {", ".join(mas[:30])}' + (f' … (+{len(mas) - 30})' if len(mas) > 30 else ''))
    for code, other in replace.items():
        print(f'   ⚠ {code} đã OCR ở phiên {set_result[code][0]["phien"]} nhưng nguồn có PDF khác bản đã OCR ({", ".join(other)}) — bỏ qua, '
              'chưa OCR lại; muốn OCR lại cả đơn vị: "Ép chạy lại" (--ghi-de)')
    if done_2:
        print(f'   • {len(done_2)} hồ sơ đã OCR lại xong ở lần chạy trước (dừng trước khi ghi tổng kết) — không OCR lại: '
              + ', '.join(list(done_2)[:30]) + (f' … (+{len(done_2) - 30})' if len(done_2) > 30 else ''))
    pending_again = [code for code in redo if code not in choose_again]
    if pending_again:
        print(f'   • {len(pending_again)} hồ sơ chưa OCR xong ở phiên {batch} (còn trang chưa OCR được) — OCR lại cả hồ sơ: '
              + ', '.join(f'{code} ({cx_account[key(code)]} trang' + (f', đã OCR lại {n} lần' if (n := (again_account.get(key(code)) or {}).get('lan')) else '')
                          + ')' for code in pending_again[:30]) + (f' … (+{len(pending_again) - 30})' if len(pending_again) > 30 else ''))
    if choose_again:
        print(f'   • {len(choose_again)} hồ sơ chọn OCR lại (--ocr-lai) — OCR lại cả hồ sơ với PDF hiện có trong nguồn: ' + ', '.join(choose_again))
    if args.ocr_lai:
        missing = [m for k, m in choose.items() if k not in {key(x) for x in dossier} and k not in {key(x) for x in done_set}]
        make_set = [m for k, m in choose.items() if k in {key(x) for x in done_set}]
        for receive, items in (('đã OCR ở phiên khác — không OCR lại vào phiên này (Ép chạy lại để OCR lại cả đơn vị)', choose_other),
                         ('không có trong thư mục nguồn của đơn vị', missing), ('có trong danh sách đã làm (Biểu 1) — thêm --ke-ca-da-lam', make_set)):
            if items:
                print(f'   ⚠ --ocr-lai: {len(items)} hồ sơ {receive}: {", ".join(items)}')
    print(f'   → {len(new)} hồ sơ chưa OCR' + (f': {", ".join(list(new)[:30])}' + (' …' if len(new) > 30 else '') if new else ''))

    old = config.old_ocr_result(td)
    has_session = bool(old) or any(x['phien'] == batch for items in done.values() for x in items)
    if not new and not redo and (args.ghi_de or not has_session):
        if muc0 and td['BATCH'].exists():
            print(f'   Danh sách đầy đủ cảnh báo ở [0]: {write_side_report_only_detail(td, muc0, criteria_de0)}')
        elif muc0:                                        # phiên chưa có thư mục: không tạo chỉ để ghi file — in đủ ở đây
            print('   Cảnh báo ở [0] (đầy đủ):\n' + '\n'.join(f'     {m[0]}: {m[1]}' for m in muc0))
        print('\n' + '=' * 80)
        print('✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR' + (' — nguồn trống, không dời kết quả cũ' if args.ghi_de and not dossier and not done_set else '')
              + f' (đơn vị {unit}; tải hồ sơ vào {source} rồi chạy lại)'
              + (f'; {len(replace)} hồ sơ đã OCR có PDF khác bản đã OCR bị bỏ qua — muốn OCR lại: Ép chạy lại (--ghi-de)' if replace else '')
              + (f'; {len(done_set)} hồ sơ đã làm ({data.name}) không OCR' if done_set else ''))
        print('=' * 80)
        return
    engine = choose_engine(args.engine, env, check_network=not args.skip_ocr) if new or redo else args.engine
    if args.ghi_de and old:
        try:
            old_dir = convert_result_old(td, old)
        except OSError as e:
            raise SystemExit(f'✗ --ghi-de: {e}')
        print(f'   ⚠ --ghi-de: kết quả OCR cũ ({", ".join(x.name for x in old)}) đã chuyển vào {old_dir.name}/ — xóa tay khi chắc không cần')

    # Số ID dòng đầu của MỌI hồ sơ sắp OCR (mới hay OCR lại — R4-2) = số lớn nhất đã dùng cho mã đó + 1: ID máy đọc '<Mã>#<n>' đang có
    # trong các bảng rà soát của phiên (đọc TRƯỚC khi dời / OCR), total_result 'ocr_lai'.id_cuoi, JSON cũ của hồ sơ OCR lại; không có gì thì
    # 1. total_result thiếu (Dừng sau khi dời ho_so/<Mã>/ cũ vào _cu_ mà trước khi ghi JSON; hồ sơ tạm ra khỏi manifest) cũng không đánh số
    # lại từ #1 trùng dòng cũ còn trong bảng — trước đây hàm nối bỏ hết dòng mới trùng ID, bảng giữ dòng "Chưa OCR xong" cũ.
    number_max = {}
    if (new or redo) and not args.ghi_de:              # --ghi-de đã dời mọi bảng rà soát của phiên
        for x in config.review_tables(out_dir):
            try:
                ids = review.review_ids(x)
            except PermissionError as e:
                raise SystemExit(f'✗ Không đọc được bảng rà soát {x.name} ({e}) — đóng file trong Excel rồi bấm OCR mới lần nữa; chưa '
                                 'OCR gì') from None
            for i in ids:
                if n := _number_id(i):
                    customer = key(i.rsplit('#', 1)[0])
                    number_max[customer] = max(number_max.get(customer, 0), n)
    id_first = {}
    for code in {**new, **redo}:
        dossier_2 = dossier_old.get(code) or {}
        id_first[key(code)] = max([number_max.get(key(code), 0), int((again_account.get(key(code)) or {}).get('id_cuoi') or 0)]
                               + [_number_id(r.get('_id')) or n for n, r in enumerate(dossier_2.get('rows') or [], dossier_2.get('id_dau') or 1)]) + 1
    if redo:
        hour = datetime.now().strftime('%Y%m%d_%H%M%S')
        for n in range(2, 100):                           # hai lần chạy trong cùng một giây: không dời đè thư mục _cu_ vừa tạo
            if not (td['BATCH'] / f'_cu_{hour}').exists():
                break
            hour = f'{hour.split("-")[0]}-{n}'
        target = td['BATCH'] / f'_cu_{hour}' / 'ho_so'
        for code in list(redo):
            try:
                target.mkdir(parents=True, exist_ok=True)
                os.replace(td['DOSSIER'] / tm_old[code], target / tm_old[code])
            except OSError as e:
                print(f'   ⚠ {code}: không dời được ho_so/{tm_old[code]}/ cũ ({e}) — chưa OCR lại hồ sơ này; đóng file đang mở rồi bấm OCR mới '
                      'lần nữa')
                del redo[code], dossier_old[code]
        if redo:
            print(f'   Kết quả cũ của {len(redo)} hồ sơ OCR lại dời vào dot/{batch}/_cu_{hour}/ho_so/ (không xóa)')
        else:
            for p in (target, target.parent):
                try:
                    p.rmdir()
                except OSError:
                    pass

    need = {**new, **redo}
    choose = [rel for rels in need.values() for rel in rels]
    for code in redo:                                    # kết quả cũ đã dời: không còn JSON của chúng ở ho_so/ của phiên
        done[key(code)] = [x for x in done[key(code)] if x['phien'] != batch]

    out_dir.mkdir(parents=True, exist_ok=True)
    if muc0:
        print(f'   Danh sách đầy đủ cảnh báo ở [0]: {write_side_report_only_detail(td, muc0, criteria_de0)}')
    entries, groups = [], {}
    if choose:
        print(f'\n[2] Tiếp nhận {len(new)} hồ sơ chưa OCR' + (f' + {len(redo)} hồ sơ OCR lại' if redo else '')
              + f' → {td["DOSSIER"]} (mỗi hồ sơ một thư mục, cạnh hồ sơ đã có)')
        _, entries = ingest.ingest_supplement(source, td['DOSSIER'], choose)
        groups = ingest.group_by_dossier(entries)
        n_ok = sum(1 for e in entries if e.trang_thai == 'ok')
        print(f'   PDF hợp lệ: {n_ok} → {len(groups)} hồ sơ ({sum(1 for g in groups.values() if g["GCN"] and g["GT"])} đủ GCN+GT)'
              f'; bỏ qua: {sum(1 for e in entries if e.trang_thai == "bo_qua")}; lỗi: {sum(1 for e in entries if e.trang_thai == "loi")}')
        for ln in gather_side_report(intake_summary(entries)):  # gom theo loại; bản đầy đủ ở manifest → tab của bảng rà soát
            print(ln)
        if intake_summary(entries):
            print('   (danh sách đầy đủ: sheet "File bỏ qua - cảnh báo" của bảng rà soát)')
    workers = max(1, args.workers)
    cx_new = {}                                           # hồ sơ lần này còn trang chưa OCR được → total_result 'ho_so_chua_xong'
    if groups:
        rows, stats, dossier_error, t0, t1 = ocr_dossiers(groups, td['DOSSIER'], out_dir, args.skip_ocr, engine, workers, by_unit=True,
                                                       item='3', id_first={m: id_first[key(m)] for m in groups if key(m) in id_first},
                                                       pending=cx_new)
    else:
        t0 = t1 = datetime.now()
        rows, stats, dossier_error = [], {'ho_so': 0, **{x: 0 for x in PAGE_KEYS}}, {}

    print(f'\n[4] Gộp manifest.json + tong_ket.json của phiên {batch}')
    mf_old = _read_json(td['MANIFEST']) if td['MANIFEST'].exists() else None
    account_old = _read_json(td['SUMMARY']) if td['SUMMARY'].exists() else None
    source_set = [ingest.ManifestEntry(ten_file=rel, duong_dan='', trang_thai='bo_qua', ly_do=f'{why} (trong thư mục đơn vị, không tiếp nhận)')
                for rel, why in wrong]
    source_set += [ingest.ManifestEntry(ten_file=rel, duong_dan='', trang_thai='bo_qua',
                                      ly_do='ZIP trong thư mục đơn vị không được đọc — tải ZIP qua giao diện hoặc giải nén') for rel in zips]
    source_set += [ingest.ManifestEntry(ten_file=rel, duong_dan='', ma_ho_so=code, trang_thai='bo_qua',
                                      ly_do=f'Hồ sơ đã OCR ở phiên {set_result[code][0]["phien"]}; file khác bản đã OCR — chưa OCR lại '
                                            '(Ép chạy lại để OCR lại cả đơn vị)') for code, rels in replace.items() for rel in rels]
    js = _json_session(out_dir)
    again_g = [m for m in groups if key(m) in {key(x) for x in redo}]           # hồ sơ OCR lại lần này
    run_info = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'ho_so_moi': len(groups) - len(again_g), 'ho_so_loi': len(dossier_error),
           'da_ocr_bo_qua': len(set_result), 'file_khac_bo_qua': len(replace), 'ghi_de': bool(args.ghi_de)}
    if again_g:
        run_info['ho_so_ocr_lai'] = len(again_g)
    mf = merge_manifest(mf_old, entries, source_set, batch, unit, source, env, set_code={key(m) for m in redo})
    mf['thu_muc'] = str(td['DOSSIER'])
    has_mf = {config.dossier_code_key(m) for m in ingest.group_by_dossier(_from_dict(mf['files']))}
    load, rows_fill, dossier_fill = {}, [], []
    for customer, (folder, read) in js.items():
        if customer not in has_mf:
            dossier_2 = read()
            if dossier_2:
                dossier_fill.append(dossier_2)
                mf['files'] += ingest.manifest_to_dicts(_item_from_json(dossier_2, folder))
                load[customer] = _row_from_json(dossier_2)
                rows_fill += load[customer]
    if dossier_fill:
        run_info['bu_tu_json'] = len(dossier_fill)
        print(f'   ⚠ {len(dossier_fill)} hồ sơ có JSON mà manifest chưa có (lần trước ngắt giữa chừng) — bù từ JSON: '
              + ', '.join(h['ma_ho_so'] for h in dossier_fill[:10]) + ('…' if len(dossier_fill) > 10 else ''))
    make = bool(groups or dossier_fill)
    if make:
        mf['lan_chay'].append(run_info)
    entries_all = _from_dict(mf['files'])
    groups_all = ingest.group_by_dossier(entries_all)
    st = dict(stats)
    for x, v in count_page_json(dossier_fill).items():
        st[x] = st.get(x, 0) + v
    llm_time = llm_ocr.add_counters({}, stats.get('llm'))      # số đếm lời gọi model của lần chạy này + của hồ sơ bù (lần trước ngắt giữa chừng)
    for dossier_2 in dossier_fill:
        llm_ocr.add_counters(llm_time, dossier_2.get('llm'))
    if llm_time:
        st['llm'] = run_info['llm'] = llm_time
    cx_new.update({dossier['ma_ho_so']: n for dossier in dossier_fill if (n := page_pending(dossier))})
    # Hồ sơ OCR lại lần này (chưa OCR xong; hoặc bảng / total_result còn dòng máy đọc cũ của mã — lần OCR lại trước lỗi hẳn hay bị Dừng sau khi
    # dời _cu_) và hồ sơ đã OCR lại xong ở lần trước bị ngắt (R4-3): ID dòng đầu / lớn nhất đã dùng — dòng cũ (số < id_dau) xét ở [5]
    again_k, ol_new = {key(m) for m in redo}, {}
    for m in groups:
        d0 = id_first.get(key(m), 1)
        if key(m) in again_k or key(m) in again_account or d0 > 1:
            ol_new[m] = {'id_dau': d0, 'id_cuoi': max([d0 - 1] + [_number_id(r['_id']) for r in rows if r['_ma_ho_so'] == m])}
    for m, dossier_2 in done_2.items():
        d0 = int(dossier_2.get('id_dau') or 1)
        ol_new[m] = {'id_dau': d0, 'id_cuoi': max([d0 - 1] + [_number_id(r.get('_id')) for r in dossier_2.get('rows') or []])}
    g_k = {key(m) for m in groups}
    add = {'don_vi': unit}
    if done_set:                                         # hồ sơ của nguồn không OCR vì đã làm (Biểu 1): {mã: [dòng trong file]}
        add['da_lam_bo_qua'] = {'file': data.name, 'ho_so': {code: [d['dong'] for d in items] for code, items in done_set.items()}}
    account = merge_total_result(account_old, batch, entries_all, groups_all, rows + rows_fill, st, env, t0, t1, dossier_error, set(groups),
                      run_info if make else None, add, pending_new=cx_new,
                      dossier_redo=[dossier for m, dossier in dossier_old.items() if key(m) in g_k], ocr_again_new=ol_new, done_from_json=done_2)
    write_json(td['MANIFEST'], mf)
    write_json(td['SUMMARY'], account)
    print(f'   ✓ {len(groups_all)} hồ sơ trong phiên (thêm {len(groups)}' + (f', bù {len(dossier_fill)}' if dossier_fill else '') + ')')

    print('\n[5] Nối dòng vào bảng rà soát của phiên (giữ nguyên dòng cũ và mọi chỉnh sửa)')
    # Dòng chờ '<Mã>#0' đặt Loại bỏ: MỌI hồ sơ đã có JSON ở phiên này (không chỉ hồ sơ lỗi ghi trong total_result cũ — lần OCR lại thành
    # công mà nối bảng hỏng thì total_result đã bỏ mã đó, rà soát RV-8); mỗi bảng chỉ nhận mã thật có dòng '#0' trong bảng đó
    has_json = [m for m in groups_all if config.dossier_code_key(m) in js and m not in dossier_error]
    note_lb = f'Đã OCR lại lúc {t1:%H:%M %d/%m/%Y}: xem các dòng máy đọc mới của hồ sơ'
    error_remaining = {m: v for m, v in (account.get('ho_so_loi') or {}).items() if m in groups_all and m not in dossier_error}
    for_old = [r for m, v in error_remaining.items() for r in _row_dossier_error(m, groups_all[m], v, by_unit=True)]
    run_key = {config.dossier_code_key(r['_ma_ho_so']) for r in rows}
    skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                'canh_bao': ' | '.join(e.canh_bao)} for e in entries_all if e.trang_thai != 'ok' or e.canh_bao]
    counts = {code: (len(d['GCN']), len(d['GT'])) for code, d in groups_all.items()}
    # Hồ sơ đã OCR lại (total_result 'ocr_lai') có JSON hiện hành: dòng máy đọc của lần OCR trước = ID số < id_dau. Không chỉ hồ sơ OCR lại lần
    # này: lần OCR lại xong mà nối bảng hỏng (như RV-8) thì bảng chỉ còn dòng cũ → lần sau bù dòng mới từ JSON; dòng cũ khi đó không còn
    # giá trị máy đọc để so (JSON cũ đọc ở lượt trước) → giữ + ⚠ (R4-1), không đoán là chưa ai sửa
    error_k = {key(m) for m in dossier_error}
    again_show = {key(m): int(v.get('id_dau') or 1) for m, v in (account.get('ocr_lai') or {}).items() if key(m) in js and key(m) not in error_k}
    # Dòng của lần OCR lại đã nối xong ở một lần chạy trước: bảng còn dòng của hồ sơ mà hết dòng mới là người kiểm đã xóa → không bù
    # (22/11/2026: 67 dòng đã xóa của phiên ocr_tam_kieu sống lại sau một lần OCR mới)
    done_content = {key(m) for m, v in (account.get('ocr_lai') or {}).items() if v.get('da_noi')}
    machine_old = {r['_id']: r for dossier in dossier_old.values() for r in _row_from_json(dossier)}

    def row_old(ids, new_k):
        """Dòng máy đọc của lần OCR trước của hồ sơ đã OCR lại có trong bảng, chỉ hồ sơ có dòng mới vào bảng lượt này (moi_k: OCR lần này
        hoặc bù từ JSON — hồ sơ đã xong từ trước không đọc lại bảng mỗi lần) → {ID: dòng máy đọc cũ (JSON cũ đọc lần này) | None — không
        còn giá trị máy đọc để so: dòng của lần OCR trước nữa, lần trước bị ngắt / nối bảng hỏng → hàm nối giữ dòng đó}."""
        return {i: machine_old.get(i) for i in ids
                if 0 < _number_id(i) < again_show.get(key(i.rsplit('#', 1)[0]), 0) and key(i.rsplit('#', 1)[0]) in new_k}

    def need_add(ids):
        """Dòng cần có trong một bảng: dòng lần này + dòng chờ của hồ sơ lỗi chưa thử lại + dòng của hồ sơ có JSON mà bảng chưa có dòng
        máy đọc nào của JSON hiện hành (lần trước ngắt trước khi nối; hồ sơ OCR lại chỉ còn dòng của lần trước mà chưa da_noi) — ID đã có
        thì hàm nối tự bỏ. → (dòng, [khóa mã hồ sơ bù])."""
        has = {key(m) for m in review.code_with_machine_row(ids, min_row_fn=lambda m: again_show.get(key(m), 1))}
        has |= done_content & {key(m) for m in review.code_with_machine_row(ids)}
        fill = []
        for customer, (_, read) in js.items():
            if customer in has or customer in run_key:
                continue
            if customer not in load:
                dossier = read()
                load[customer] = _row_from_json(dossier) if dossier else []
            if load[customer]:
                fill.append(customer)
        return _arrange_row(rows + [r for customer in fill for r in load[customer]] + for_old), fill

    error_table = []
    table = config.review_tables(out_dir)
    if not table:
        add, _ = need_add(set())
        content = write_review(out_dir, add, entries_all, groups_all)
        print(f'   ✓ Bảng rà soát mới {len(add)} dòng: {content}')
    for x in table:
        name_2 = x.name
        try:
            ids = review.review_ids(x)
            add, fill = need_add(ids)
            for_kind_set = [m for m in has_json if review.id_for_error(m) in ids]
            dc = row_old(ids, run_key | set(fill))
            n, n_lb, keep = review.append_review(x, add, skipped, counts, for_kind_set, note_lb, backup_dir=td['REVIEW_BACKUP'], old_rows=dc)
        except (PermissionError, review.ReviewChanged) as e:
            error_table.append(f'{name_2}: {e}')
            print(f'   ✗ {name_2}: chưa nối được ({e}) — đóng file trong Excel rồi bấm OCR mới lần nữa (chỉ nối dòng còn thiếu)')
            continue
        print(f'   ✓ {name_2}: thêm {n} dòng' + (f' (bù {len(fill)} hồ sơ có JSON mà bảng chưa có dòng)' if fill else '')
              + (f'; {n_lb} dòng "Chưa OCR xong" cũ đặt Loại bỏ (hồ sơ đã OCR lại)' if n_lb else ''))
        keep = sorted(keep, key=lambda i: (i.rsplit('#', 1)[0], _number_id(i)))
        if keep:
            print(f'   ⚠ {name_2}: {len(keep)} dòng cũ của hồ sơ OCR lại đã có người rà soát (đổi trạng thái / sửa giá trị / ghi chú) '
                  f'hoặc không còn giá trị máy đọc cũ để so — giữ nguyên: {", ".join(keep[:10])}{"…" if len(keep) > 10 else ""}; xem cả '
                  'dòng cũ lẫn dòng máy đọc mới của hồ sơ, đặt Loại bỏ cho dòng không dùng')
    if again_show and not error_table:
        for m, v in account['ocr_lai'].items():
            if key(m) in again_show:
                v['da_noi'] = True
        write_json(td['SUMMARY'], account)

    print('\n' + '=' * 80)
    print(f'✅ HOÀN THÀNH OCR ĐƠN VỊ {unit.upper()}: {len(groups) - len(again_g)} hồ sơ mới'
          + (f', {len(again_g)} hồ sơ OCR lại' if again_g else '') + (f' — {len(dossier_error)} HỒ SƠ LỖI, CHƯA OCR' if dossier_error else '')
          + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'📁 {out_dir}')
    if again_g:                                             # RV-4: trang luôn lỗi thì mỗi lần bấm đều thử lại — nói rõ đã thử mấy lần
        remaining = [m for m in again_g if m in cx_new]
        error_again = [m for m in again_g if m in dossier_error]
        print(f'   OCR lại {len(again_g)} hồ sơ chưa OCR xong: {len(again_g) - len(remaining) - len(error_again)} xong hẳn'
              + (f', {len(remaining)} vẫn còn trang chưa OCR được (' + '; '.join(f'{m}: {cx_new[m]} trang, đã OCR lại {account["ocr_lai"][m]["lan"]} lần'
                                                                          for m in remaining[:10]) + ('; …' if len(remaining) > 10 else '')
                 + ') — lần sau bấm OCR mới sẽ thử lại' if remaining else '')
              + (f', {len(error_again)} lỗi khi OCR (dòng ✗)' if error_again else ''))
    print(f'   Bỏ qua {len(set_result)} hồ sơ đã OCR' + (f' ({len(replace)} có file khác bản đã OCR)' if replace else '')
          + f'; phiên {batch} có {len(groups_all)} hồ sơ, {account["dong_sau_tach"]} dòng người–thửa')
    if groups:
        print(f'⏱ OCR {len(groups)} hồ sơ trong {(t1 - t0).total_seconds() / 60:.1f} phút ({t0:%H:%M:%S} → {t1:%H:%M:%S}, {workers} hồ sơ '
              f'chạy cùng lúc); trang OK {stats["trang_ok"]} (LLM {stats["trang_llm"]}), lỗi {stats["trang_loi"]}'
              + (f'; CHƯA OCR {stats["trang_chua_ocr"]} trang' + (f' ({cause_summary(stats["nguyen_nhan"])})' if stats.get('nguyen_nhan') else '')
                 if stats['trang_chua_ocr'] else '')
              + (f'; KHÔNG GỬI MODEL {stats["trang_chan"]} trang (config.LLM_SEND_ALLOWED)' if stats.get('trang_chan') else ''))
    print('   Bước tiếp: trang Rà soát OCR (phiên ' + batch + '), đối chiếu ảnh trong ho_so/<Mã>/, sửa giá trị và đặt "Đã kiểm"; tải thêm hồ sơ '
          'thì bấm OCR mới lần nữa — chỉ hồ sơ chưa OCR / chưa OCR xong được làm')
    print('=' * 80)
    if error_table:
        raise SystemExit(f'✗ Chưa nối được dòng vào {len(error_table)} bảng rà soát ({"; ".join(error_table)}) — kết quả OCR đã lưu; đóng Excel rồi '
                         'bấm OCR mới lần nữa: hồ sơ đã OCR không làm lại, chỉ nối dòng còn thiếu')
    if dossier_error:
        items = list(dossier_error)
        then = [m for m in items if dossier_error[m] == POOL_BREAK]
        way = ('Sửa / xin lại file PDF (thay trong thư mục hồ sơ của đơn vị)' if not then else
                f'{len(then)} hồ sơ rơi vì tiến trình con bị ngắt (thiếu RAM / lỗi bản địa, thường không phải lỗi file): giảm "Hồ sơ xử lý '
                'song song" (--workers)' + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(then) < len(items) else ''))
        use = [m for m in items if dossier_error[m] == STOP_EARLY]
        if use:
            way = (f'{len(use)} hồ sơ chưa OCR vì Bước 4 ngừng sớm (tài khoản trong 9router mất đăng nhập): {WAY_STOP_EARLY}'
                    + ('; hồ sơ còn lại: sửa / xin lại file PDF' if len(use) < len(items) else ''))
        raise SystemExit(f'✗ {len(items)} hồ sơ lỗi khi OCR ({", ".join(items[:8])}{"…" if len(items) > 8 else ""}) — xem dòng ✗ ở trên; bảng rà soát '
                         f'có một dòng "Chưa OCR xong" cho mỗi hồ sơ này, các hồ sơ khác rà soát được ngay. {way} rồi bấm OCR mới lần '
                         'nữa: hồ sơ chưa có kết quả được OCR lại, dòng "Chưa OCR xong" tự đặt Loại bỏ')


# ------------------------------------------------------------------------------------------- OCR đơn ĐKĐĐ chưa có GCN (--loai ddk, 05/11/2026)
ROOT_FOLDER_DKDD = '_goc'                         # trong <Mã>/ của nguồn đơn: file quét gốc trước khi tách trang đơn / CCCD
FOLDER_TEMP_DKDD = '_tam_ddk'                     # trong ho_so/ của phiên: ảnh trang OCR lần đầu (xóa sau khi tách PDF)


def _dossier_dkdd_inside_source(source):
    """{tên thư mục con: [file đơn / CCCD (Path)]} của thư mục đơn vị: mỗi thư mục con cấp 1 là một hồ sơ (bỏ tên bắt đầu '_' / '.');
    file là PDF hoặc ảnh (ingest.is_image), bỏ _goc/ (file gốc đã tách), _anh_da_ghep/ (ảnh đã ghép), file ẩn / khóa Office."""
    out = {}
    if not Path(source).is_dir():
        return out
    for d in sorted(p for p in Path(source).iterdir() if p.is_dir() and not p.name.startswith(('_', '.'))):
        fs = [p for p in sorted(d.rglob('*'), key=lambda x: [t.casefold() for t in x.relative_to(d).parts])
              if p.is_file() and not p.name.startswith(('.', '~$'))
              and not ({ROOT_FOLDER_DKDD, ingest.MERGED_IMAGE_FOLDER, ingest.SKIPPED_FOLDERS} & set(p.relative_to(d).parts))
              and (p.suffix.lower() == '.pdf' or ingest.is_image(p.name))]
        out[d.name] = fs
    return out


def _code_dkdd_of(name):
    """Thư mục đã mang mã của luồng đơn (CHUACOGIAY_… hoặc mã tạm DDK_CHUA_RO_…) → so với hồ sơ đã OCR; tên tùy ý → chưa OCR."""
    return don_dkdd.is_ddk_code(name) or name.startswith(don_dkdd.TEMP_CODE_PREFIX)


def _set_name_no_title(target):
    """Đường dẫn chưa có: dich, dich (2), dich (3)…"""
    target = Path(target)
    if not target.exists():
        return target
    for n in range(2, 1000):
        x = target.with_name(f'{target.stem} ({n}){target.suffix}')
        if not x.exists():
            return x
    raise OSError(f'Quá nhiều file trùng tên {target.name}')


def _page_new(pdf_new, tr):
    """PageRead của PDF vừa tách (không OCR lại, không lưu ảnh): kích cỡ trang dựng ở thư mục tạm; văn bản / góc xoay / trạng thái lấy
    từ trang gốc đã OCR (tr: [(PDF gốc, PageRead)] cùng thứ tự)."""
    with tempfile.TemporaryDirectory(prefix='gtdd_anh_', ignore_cleanup_errors=True) as temp:
        rendered = extract.render_pdf(pdf_new, temp, save=False)
    out = []
    for (p_no, img, w, h), (_, pr) in zip(rendered, tr):
        out.append(extract.PageRead(file=Path(pdf_new).name, page=p_no, image=Path(img).name, width=w, height=h, rotation=pr.rotation,
                                    engine=pr.engine, status=pr.status, error=pr.error, text=pr.text, mean_conf=pr.mean_conf,
                                    text_focus=getattr(pr, 'text_focus', '') or ''))
    return out


@_count_llm
def _ocr_one_dossier_dkdd(name, files, source, td, engine, skip_ocr, commune_code, number_path, llm_counter=None):
    """Một thư mục hồ sơ đơn → (mã, dòng rà soát, thống kê trang, mục manifest, groups). Trình tự: ảnh → PDF (ingest._merge_pdf) → OCR
    mọi trang (extract.read_pdf, ảnh tạm ở ho_so/_tam_ddk/) → nhận trang đơn / CCCD theo nội dung → đọc tờ/thửa → mã → tách
    "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" trong thư mục nguồn, file gốc vào _goc/, đổi tên thư mục → tiếp nhận vào ho_so/<Mã>/
    (ingest.ingest_supplement) → <Mã>.json như process_ho_so (văn bản OCR dùng lại, không gọi LLM lần hai; không lưu ảnh trang).
    llm_counter (_count_llm): số đếm lời gọi model của hồ sơ → thống kê 'llm' và JSON hồ sơ 'llm' (_complete_dossier_dkdd)."""
    source, d = Path(source), Path(source) / name
    stats = {k: 0 for k in PAGE_KEYS}
    t_start = time.time()
    image = sorted([f for f in files if ingest.is_image(f.name)], key=lambda f: ingest._natural_order(f.name))
    pdfs = [f for f in files if f.suffix.lower() == '.pdf']
    note = []
    if image:
        target = _set_name_no_title(d / 'anh_ghep.pdf')
        temp = d / f'.{target.name}.part'
        n = ingest._merge_pdf(image, temp)
        os.replace(temp, target)
        (d / ingest.MERGED_IMAGE_FOLDER).mkdir(exist_ok=True)
        for a in image:
            os.replace(a, _set_name_no_title(d / ingest.MERGED_IMAGE_FOLDER / a.name))
        print(f'   · {name}: ghép {len(image)} ảnh → {target.name} ({n} trang)', flush=True)
        pdfs.append(target)
    if not pdfs:
        raise ValueError('thư mục không có PDF hay ảnh nào')
    temp_dir = td['DOSSIER'] / FOLDER_TEMP_DKDD / ingest.dossier_folder_name(name)
    temp_dir.mkdir(parents=True, exist_ok=True)
    print(f'   · {name}: {len(pdfs)} file, đang đọc…', flush=True)
    page = []                                        # [(PDF gốc, PageRead)] theo thứ tự file rồi trang
    for pdf in sorted(pdfs, key=lambda f: ingest._natural_order(f.name)):
        if skip_ocr:
            pages = [extract.PageRead(file=pdf.name, page=p, image=img, width=w, height=h, status='thieu_engine', engine='none',
                                      error='bỏ qua OCR theo tham số') for p, img, w, h in extract.render_pdf(pdf, temp_dir)]
        else:
            pages = extract.read_pdf(pdf, temp_dir, lang=config.TESSERACT_LANG_GCN, alt_lang=config.TESSERACT_LANG_GCN_ALT, engine=engine,
                                     image_type='don')
        page += [(pdf, pr) for pr in pages]
    if llm_counter:
        stats['llm'] = llm_counter
    form_tr, gt_tr, cur = [], [], None                 # trang không rõ (lỗi, trống) đi theo trang rõ liền trước; chưa có → trang đơn
    for pdf, pr in page:
        lt = don_dkdd.page_type(pr.text) if pr.status == 'ok' else ''
        if lt == 'DON':
            cur = form_tr
        elif lt == 'GT':
            cur = gt_tr
        elif cur is None:
            cur = form_tr
        cur.append((pdf, pr))
    try:
        return _complete_dossier_dkdd(name, d, pdfs, form_tr, gt_tr, source, td, commune_code, number_path, note, stats, t_start)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _complete_dossier_dkdd(name, d, pdfs, form_tr, gt_tr, source, td, commune_code, number_path, note, stats, t_start):
    """Phần sau OCR của một hồ sơ đơn (dùng chung với --phan-tich-lai, 06/11/2026): đọc tờ/thửa trên trang đơn don_tr → mã (không đọc được
    → mã tạm; thư mục đã mang mã tạm thì giữ) → tách "<Mã> - GCN.pdf" / "<Mã> - GT.pdf" từ pdfs trong thư mục nguồn d (pdfs vào _goc/),
    đổi tên thư mục → tiếp nhận vào ho_so/<Mã>/, dựng ảnh trang, <Mã>.json. → (mã, dòng, thống kê, mục manifest, groups)."""
    don0 = don_dkdd.parse_application_pages([pr for _, pr in form_tr])
    code = don_dkdd.code_from_application(commune_code, don0)                       # thửa đầu có đủ tờ + thửa (bảng có thể bỏ trống ô Tờ)
    if not code:
        code = name if name.startswith(don_dkdd.TEMP_CODE_PREFIX) else don_dkdd.temp_code(name)
    else:
        target_tm = source / ingest.dossier_folder_name(code)
        if target_tm.exists() and target_tm.resolve() != d.resolve():
            old = code
            code = _set_name_no_title(target_tm).name
            note.append(f'Trùng tờ-thửa với hồ sơ {old} đã có (thư mục {target_tm.name}): mã hồ sơ đặt "{code}" — kiểm tra hai hồ sơ, '
                           'đặt Loại bỏ cho hồ sơ không dùng')
    name_tm = ingest.dossier_folder_name(code)
    # Tách PDF theo loại trang ngay trong thư mục nguồn (ghi .part rồi mới dời file gốc để tên đích trùng tên gốc không đè nhau)
    part = {}
    for kind, tr in (('GCN', form_tr), ('GT', gt_tr)):
        if tr:
            part[kind] = (d / f'.{name_tm} - {kind}.pdf.part', d / f'{name_tm} - {kind}.pdf')
            don_dkdd.write_page_pdf([(pdf, pr.page) for pdf, pr in tr], part[kind][0])
    root = d / ROOT_FOLDER_DKDD
    root.mkdir(exist_ok=True)
    for pdf in pdfs:
        os.replace(pdf, _set_name_no_title(root / pdf.name))
    for kind, (p_temp, p_target) in part.items():
        os.replace(p_temp, p_target)
    if d.name != name_tm:
        if (source / name_tm).exists():
            note.append(f'Không đổi được tên thư mục "{d.name}" thành "{name_tm}" (đã có thư mục cùng tên): giữ tên cũ')
        else:
            os.replace(d, source / name_tm)
            d = source / name_tm
    rels = [f'{d.name}/{p_target.name}' for _, p_target in part.values()]
    _, entries = ingest.ingest_supplement(source, td['DOSSIER'], rels)
    groups = ingest.group_by_dossier(entries)
    docs = groups.get(code) or {'GCN': [], 'GT': []}
    if not groups:
        raise ValueError('không tiếp nhận được PDF đã tách: ' + '; '.join(f'{e.ten_file}: {e.ly_do}' for e in entries if e.ly_do))
    pages_dir = ingest.result_dossier_folder(td['BATCH'], code)        # = ho_so/<Mã>/ của phiên (cạnh bản sao PDF)
    pages_dir.mkdir(parents=True, exist_ok=True)
    dossier = {'ma_ho_so': code, 'loai_ho_so': don_dkdd.DOSSIER_TYPE, 'ma_xa': commune_code, 'thu_muc_nguon': d.name, 'documents': [], 'people': [],
             'certificate': None, 'don': None, 'rows': [], 'issues': []}
    if stats.get('llm'):                                           # số đếm lời gọi model của hồ sơ (lượt OCR; phân tích lại giữ số cũ)
        dossier['llm'] = stats['llm']
    error_page, gt_cards, gt_pages_n, form_pages = [], [], 0, []
    for kind, tr in (('GCN', form_tr), ('GT', gt_tr)):
        e = (docs.get(kind) or [None])[0]
        if not tr or e is None:
            continue
        pages = _page_new(td['DOSSIER'] / e.duong_dan, tr)
        for pr in pages:
            stats[KEY_PAGE.get(pr.status, 'trang_loi')] += 1
            if pr.status == 'ok' and pr.engine != 'text-layer':
                stats['trang_tesseract' if pr.engine.startswith('tesseract') else 'trang_llm'] += 1
            if pr.engine == 'text-layer':
                stats['trang_text_layer'] += 1
            if llm_ocr.is_quota_error(pr.error):
                stats['trang_het_han_muc'] += 1
            if pr.status == 'loi':
                stats['trang_chua_ocr'] += 1
                error_page.append(pr.error or '')
        dossier['documents'].append({
            'file': e.ten_file, 'loai': kind, 'sha256': e.sha256, 'ghi_chu_ten': e.ghi_chu_ten,
            'pages': [{'page': p.page, 'image': p.image, 'engine': p.engine, 'status': p.status, 'rotation': p.rotation,
                       'mean_conf': p.mean_conf, 'error': p.error, 'text': p.text, 'text_alt': None, 'text_focus': p.text_focus or None}
                      for p in pages]})
        if kind == 'GT':
            gt_pages_n = len(pages)
            for pr in pages:
                gt_cards += extract.parse_id_doc_page(pr)
        else:
            form_pages = pages
    if error_page:
        print(row_error_dossier(code, error_page, sum(len(x['pages']) for x in dossier['documents'])), flush=True)
        stats['nguyen_nhan'] = dict(Counter(llm_ocr.cause(x) for x in error_page))
    files = {'GCN': [e.ten_file for e in docs['GCN']], 'GT': [e.ten_file for e in docs['GT']], '_gt_pages': gt_pages_n}
    rows = _result_dkdd(dossier, code, form_pages, gt_cards, files, note, commune_code, number_path, pages_dir)
    stats['giay'] = round(time.time() - t_start, 1)
    return code, rows, stats, entries, groups


def _result_dkdd(dossier, code, form_pages, gt_cards, files, note, commune_code, number_path, pages_dir):
    """Đọc trường đơn (trên trang đã đánh số theo PDF đã tách — nguồn ô trỏ đúng file / trang), ghép thẻ CCCD, dựng dòng rà soát, ghi
    <Mã>.json vào pages_dir. ghi_chu: ghi chú thêm vào mọi dòng (trùng tờ-thửa, không đổi được tên thư mục). → rows."""
    form = don_dkdd.parse_application_pages(form_pages)
    persons, orphans = extract.merge_cards(gt_cards)
    rows, issues = don_dkdd.build_application_rows(code, form, persons, orphans, files, commune_code)
    match_number = don_dkdd.compare_register(rows, number_path)
    for n, r in enumerate(rows, 1):
        r['_id'] = f'{code}#{n}'
        r['_issues'] += note
        r['_phan_loai'] = validate.classify(r)
    _error_note(dossier['documents'], rows, issues, True)
    dossier.update({'people': persons, 'gt_orphans': orphans, 'don': form, 'rows': rows, 'issues': issues + note, 'khop_so': match_number})
    write_json(pages_dir / f'{safe_stem(code)}.json', review.deep_clean(extract.to_jsonable(dossier)))
    return rows


NOTE_KEEP_DKDD = ('Trùng tờ-thửa với hồ sơ', 'Không đổi được tên thư mục')     # ghi chú đặt lúc tách hồ sơ, --phan-tich-lai giữ lại


def reparse_dkdd(td):
    """--phan-tich-lai cho phiên đơn ĐKĐĐ (06/11/2026, sau lượt đơn quét thật đầu tiên 93/99 hồ sơ ra mã tạm vì bộ đọc đòi dấu ";"): đọc
    lại tờ/thửa, thẻ CCCD, dòng rà soát từ văn bản đã OCR trong JSON — không gọi LLM. Hồ sơ mà tờ-thửa đọc ra mã KHÁC mã đang có (mã tạm
    nay đọc được; tờ/thửa đọc khác) → tách lại PDF trong thư mục nguồn theo mã mới (PDF đã tách cũ vào _goc/), đổi tên thư mục nguồn,
    ho_so/<mã cũ>/ của phiên dời vào _cu_phan_tich_lai_<giờ>/ho_so/, mục manifest của mã cũ thay bằng mục mới (_complete_dossier_dkdd —
    trùng tờ-thửa với hồ sơ đã có vẫn ra " (2)"); hồ sơ giữ mã (kể cả vẫn mã tạm) chỉ ghi lại JSON. Bảng rà soát mới như reparse_batch
    (bảng cũ không đổi; dòng của mã cũ mang ID cũ nên bảng cũ không dùng tiếp được cho hồ sơ đổi mã). tong_ket.json không tính lại.
    → (bảng, số dòng, {'doi': [(mã cũ, mã mới)], 'tam': [mã tạm còn lại], 'loi': {mã: lý do}})."""
    mf = _read_json(td['MANIFEST']) or {}
    source = Path(mf.get('nguon') or '')
    if not source.is_dir():
        raise SystemExit(f'✗ --phan-tich-lai: không thấy thư mục nguồn đơn của phiên ({source}) — manifest.json ghi "nguon"')
    commune_code = (_read_json(td['SUMMARY']) or {}).get('ma_xa') or config.read_commune_code()
    number_path = config.require_locality()['TRACKING_PATH']
    old_dir = td['BATCH'] / f'_cu_phan_tich_lai_{datetime.now().strftime("%Y%m%d_%H%M%S")}' / 'ho_so'
    rows_all, entries_new, set_code, change, temp, error = [], [], set(), [], [], {}
    for p in ingest.find_dossier_json(td['BATCH']):
        dossier = _read_json(p)
        if not dossier or dossier.get('loai_ho_so') != don_dkdd.DOSSIER_TYPE:
            continue
        code_old = dossier['ma_ho_so']
        name = dossier.get('thu_muc_nguon') or ''
        d = source / name
        form_tr, gt_tr, pdfs, missing = [], [], [], ''
        for read in dossier['documents']:
            pdf = d / read['file']
            if not pdf.is_file():
                missing = f'không thấy {pdf}'
                break
            pdfs.append(pdf)
            for pg in read['pages']:
                pr = extract.PageRead(file=read['file'], page=pg['page'], image=pg.get('image', ''), rotation=pg.get('rotation', 0),
                                      engine=pg.get('engine', ''), status=pg.get('status', ''), error=pg.get('error', ''),
                                      text=unicodedata.normalize('NFC', pg.get('text') or ''), mean_conf=pg.get('mean_conf') or 0.0)
                pr.text_focus = unicodedata.normalize('NFC', pg.get('text_focus') or '')
                (form_tr if read['loai'] == 'GCN' else gt_tr).append((pdf, pr))
        if missing or not d.is_dir():
            error[code_old] = missing or f'không thấy thư mục nguồn {d}'
            print(f'   ✗ {code_old}: {error[code_old]} — giữ nguyên', flush=True)
            continue
        code_new = don_dkdd.code_from_application(commune_code, don_dkdd.parse_application_pages([pr for _, pr in form_tr]))
        if not code_new or don_dkdd.split_code(code_new) == don_dkdd.split_code(code_old):
            note = [x for x in dossier.get('issues') or [] if x.startswith(NOTE_KEEP_DKDD)]
            files = {'GCN': [x['file'] for x in dossier['documents'] if x['loai'] == 'GCN'],
                     'GT': [x['file'] for x in dossier['documents'] if x['loai'] == 'GT'], '_gt_pages': len(gt_tr)}
            gt_cards = [c for _, pr in gt_tr for c in extract.parse_id_doc_page(pr)]
            rows = _result_dkdd(dossier, code_old, [pr for _, pr in form_tr], gt_cards, files, note, commune_code, number_path, p.parent)
            if code_old.startswith(don_dkdd.TEMP_CODE_PREFIX):
                temp.append(code_old)
            print(f'   • {code_old}: {len(rows)} dòng thửa (giữ mã)', flush=True)
        else:
            old_dir.mkdir(parents=True, exist_ok=True)
            os.replace(p.parent, old_dir / p.parent.name)
            stats = {k: 0 for k in PAGE_KEYS}
            if dossier.get('llm'):
                stats['llm'] = dossier['llm']
            try:
                code, rows, _, entries, _ = _complete_dossier_dkdd(name, d, pdfs, form_tr, gt_tr, source, td, commune_code, number_path, [], stats, time.time())
            except Exception as e:  # noqa: BLE001 — một hồ sơ tách lại lỗi (PDF không tách được, file đang mở) không dừng cả lượt (11/11/2026)
                os.replace(old_dir / p.parent.name, p.parent)          # trả kết quả cũ về ho_so/: manifest + bảng mới vẫn có hồ sơ này
                error[code_old] = f'không tách lại được ({type(e).__name__}: {e})'
                print(f'   ✗ {code_old}: {error[code_old]} — giữ nguyên mã cũ', flush=True)
                continue
            set_code.add(config.dossier_code_key(code_old))
            entries_new += entries
            change.append((code_old, code))
            print(f'   • {code_old} → {code}: {len(rows)} dòng thửa (tách lại PDF, đổi tên thư mục)', flush=True)
        rows_all += rows
    rows_all.sort(key=lambda r: (r['_ma_ho_so'], int(r['_id'].rsplit('#', 1)[1])))
    run_info = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'loai': don_dkdd.DOSSIER_TYPE, 'phan_tich_lai': True, 'doi_ma': len(change)}
    mf = merge_manifest(mf, entries_new, [], mf.get('dot') or td['BATCH'].name, mf.get('don_vi') or '', source, mf.get('moi_truong'), run_info=run_info,
                      set_code=set_code)
    mf['thu_muc'], mf['loai'] = str(td['DOSSIER']), don_dkdd.DOSSIER_TYPE
    write_json(td['MANIFEST'], mf)
    entries_all = _from_dict(mf['files'])
    target = config.review_table(td['BATCH'])
    if target.exists():
        target = td['BATCH'] / f'ra_soat_moi_{datetime.now().strftime("%Y%m%d_%H%M%S")}.xlsx'
    target = write_review(td['BATCH'], rows_all, entries_all, ingest.group_by_dossier(entries_all), target)
    return target, len(rows_all), {'doi': change, 'tam': temp, 'loi': error}


def ocr_dkdd_form(args, td, env):
    """--loai ddk (docstring đầu file): [0] liệt kê thư mục hồ sơ trong dau_vao/bieu_mau_da_ky/<thôn>/, [1] bỏ thư mục đã mang mã và đã
    có JSON ở phiên nào của địa bàn (config.ocr_done_dossier; --ghi-de làm lại hết), [2] từng hồ sơ: OCR, nhận trang, đặt mã, tách PDF, đổi
    tên thư mục, JSON (_ocr_one_dossier_dkdd — một hồ sơ lỗi không dừng lượt, thư mục giữ tên cũ để lần sau làm lại), [3] gộp manifest +
    tong_ket, [4] nối dòng vào bảng rà soát của phiên ddk_<thôn>."""
    commune_code = config.read_commune_code()
    if not commune_code:
        raise SystemExit('✗ Địa bàn chưa khai mã xã (mã đơn vị hành chính cấp xã, 5 chữ số — Cẩm Lý 07519): '
                         f'{config.declared_locality_sentence("ma_xa")}, rồi chạy lại — mã hồ sơ CHUACOGIAY_<mã xã>_<tờ>_<thửa> cần mã này')
    unit, batch, out_dir = args.don_vi, args.dot, td['BATCH']
    source = Path(args.source) if args.source else config.dkdd_source_folder(unit)
    owner_session = config.other_unit_of_session(td, unit)
    if owner_session:
        raise SystemExit(f'✗ Phiên {batch} đang là phiên của đơn vị "{owner_session}" — đơn vị "{unit}" ra cùng mã phiên (tên chỉ khác dấu / ký '
                         f'tự): dừng, không OCR. Đổi tên một thôn cho khác chữ ({config.declared_locality_sentence("thon")}), hoặc --dot <mã phiên khác>')
    print(f'   Đơn vị: {unit} — đơn ĐKĐĐ + CCCD ở {source}; mã xã {commune_code}')
    print('\n[0] Liệt kê hồ sơ đơn trong thư mục đơn vị (mỗi hồ sơ một thư mục con)')
    if source.is_file():
        raise SystemExit('✗ --loai ddk: nguồn phải là thư mục của đơn vị, mỗi hồ sơ một thư mục con')
    stop = _dossier_dkdd_inside_source(source)
    then = [p.name for p in source.iterdir() if p.is_file() and not p.name.startswith(('.', '~$'))] if source.is_dir() else []
    if then:
        print(f'   ⚠ {len(then)} file nằm rời ngay trong thư mục đơn vị, không thuộc hồ sơ nào — bỏ qua: {_examples(then)} (mỗi hồ sơ một thư mục con)')
    width = [t for t, fs in stop.items() if not fs]
    if width:
        print(f'   ⚠ {len(width)} thư mục không có PDF / ảnh — bỏ qua: {_examples(width)}')
    dossier = {t: fs for t, fs in stop.items() if fs}
    print(f'   Nguồn có {len(dossier)} thư mục hồ sơ ({sum(len(v) for v in dossier.values())} file)')

    print('\n[1] Đối chiếu với hồ sơ đã OCR của địa bàn (mọi phiên)')
    key = config.dossier_code_key
    has_code = [t for t in dossier if _code_dkdd_of(t)]
    done = {} if args.ghi_de or not has_code else config.ocr_done_dossier(only_code=has_code)
    if args.ghi_de:
        print('   --ghi-de (Ép chạy lại): OCR lại MỌI hồ sơ của đơn vị')
    set_result = {t: done[key(t)] for t in has_code if key(t) in done}
    new = {t: fs for t, fs in dossier.items() if t not in set_result}
    by_session = {}
    for t, d in set_result.items():
        by_session.setdefault(', '.join(dict.fromkeys([x['phien'] for x in d])), []).append(t)
    for p, mas in by_session.items():
        print(f'   • {len(mas)} hồ sơ đã OCR ở phiên {p} — bỏ qua: {_examples(mas, 30)}')
    print(f'   → {len(new)} hồ sơ chưa OCR' + (f': {_examples(list(new), 30)}' if new else ''))
    if not new:
        print('\n' + '=' * 80)
        print(f'✅ KHÔNG CÓ HỒ SƠ MỚI CẦN OCR (đơn vị {unit}; đặt mỗi hồ sơ đơn + CCCD vào một thư mục con trong {source} rồi chạy lại)')
        print('=' * 80)
        return
    engine = choose_engine(args.engine, env, check_network=not args.skip_ocr)
    old = config.old_ocr_result(td)
    if args.ghi_de and old:
        try:
            old_dir = convert_result_old(td, old)
        except OSError as e:
            raise SystemExit(f'✗ --ghi-de: {e}')
        print(f'   ⚠ --ghi-de: kết quả OCR cũ ({", ".join(x.name for x in old)}) đã chuyển vào {old_dir.name}/ — xóa tay khi chắc không cần')
    out_dir.mkdir(parents=True, exist_ok=True)
    td['DOSSIER'].mkdir(parents=True, exist_ok=True)
    number_path = config.require_locality()['TRACKING_PATH']

    print(f'\n[2] OCR {len(new)} hồ sơ đơn — nhận trang đơn / CCCD theo nội dung, đặt mã CHUACOGIAY_{commune_code}_<tờ>_<thửa>, tách PDF trong nguồn')
    t0 = datetime.now()
    rows_all, entries_all, groups_all, dossier_error, cx_new, code_temp, center = [], [], {}, {}, {}, [], []
    stats = {'ho_so': 0, **{k: 0 for k in PAGE_KEYS}}
    nn_total, llm_total = Counter(), {}
    for i, (name, fs) in enumerate(new.items(), 1):
        try:
            code, rows, st, entries, groups = _ocr_one_dossier_dkdd(name, fs, source, td, engine, args.skip_ocr, commune_code, number_path)
        except Exception as e:  # noqa: BLE001 — một hồ sơ lỗi không dừng cả lượt; thư mục giữ tên cũ, lần sau làm lại
            llm_ocr.add_counters(llm_total, getattr(e, 'llm', None))
            dossier_error[name] = f'{type(e).__name__}: {e}'
            print(f'   ✗ [{i}/{len(new)}] {name}: lỗi khi OCR — {dossier_error[name]}', flush=True)
            continue
        paper = st.pop('giay', 0.0)
        nn_total.update(st.pop('nguyen_nhan', None) or {})
        llm_ocr.add_counters(llm_total, st.pop('llm', None))
        if st.get('trang_loi', 0) + st.get('trang_thieu_engine', 0):
            cx_new[code] = st.get('trang_loi', 0) + st.get('trang_thieu_engine', 0)
        for k, v in st.items():
            stats[k] += v
        stats['ho_so'] += 1
        rows_all += rows
        entries_all += entries
        groups_all.update(groups)
        if code.startswith(don_dkdd.TEMP_CODE_PREFIX):
            code_temp.append(code)
        if don_dkdd.is_ddk_code(code) and code.endswith(')'):
            center.append(code)
        n_issue = len({x for r in rows for x in r['_issues']})
        print(f'   • [{i}/{len(new)}] {name}' + (f' → {code}' if code != name else '') + f': {len(rows)} dòng thửa; vấn đề: {n_issue}'
              f'  ({paper:.0f} s, tổng {(datetime.now() - t0).total_seconds() / 60:.1f} phút)', flush=True)
    t1 = datetime.now()
    stats['nguyen_nhan'] = dict(nn_total)
    if llm_total:
        stats['llm'] = llm_total
        print(row_total_llm(llm_total, len(new), stats['trang_llm']), flush=True)
    rows_all.sort(key=lambda r: (r['_ma_ho_so'], int(r['_id'].rsplit('#', 1)[1])))

    print(f'\n[3] Gộp manifest.json + tong_ket.json của phiên {batch}')
    mf_old = _read_json(td['MANIFEST']) if td['MANIFEST'].exists() else None
    account_old = _read_json(td['SUMMARY']) if td['SUMMARY'].exists() else None
    run_info = {'thoi_gian': datetime.now().isoformat(timespec='seconds'), 'loai': don_dkdd.DOSSIER_TYPE, 'ho_so_moi': len(groups_all),
           'ho_so_loi': len(dossier_error), 'da_ocr_bo_qua': len(set_result), 'ghi_de': bool(args.ghi_de)}
    if llm_total:
        run_info['llm'] = llm_total
    if not (groups_all or llm_total):          # lượt mọi hồ sơ đều lỗi vẫn ghi mục lan_chay khi đã gọi model (cộng 'llm' theo ngày từ lan_chay không thiếu)
        run_info = None
    mf = merge_manifest(mf_old, entries_all, [], batch, unit, source, env, run_info=run_info)
    mf['thu_muc'], mf['loai'] = str(td['DOSSIER']), don_dkdd.DOSSIER_TYPE
    entries_all_2 = _from_dict(mf['files'])
    groups_all_2 = ingest.group_by_dossier(entries_all_2)
    account = merge_total_result(account_old, batch, entries_all_2, groups_all_2, rows_all, stats, env, t0, t1, dossier_error, set(groups_all),
                      run_info, {'don_vi': unit, 'loai': don_dkdd.DOSSIER_TYPE, 'ma_xa': commune_code}, pending_new=cx_new)
    write_json(td['MANIFEST'], mf)
    write_json(td['SUMMARY'], account)
    print(f'   ✓ {len(groups_all_2)} hồ sơ trong phiên (thêm {len(groups_all)})')

    print('\n[4] Nối dòng vào bảng rà soát của phiên (giữ nguyên dòng cũ và mọi chỉnh sửa)')
    skipped = [{'ma_ho_so': e.ma_ho_so, 'ten_file': e.ten_file, 'trang_thai': e.trang_thai, 'ly_do': e.ly_do,
                'canh_bao': ' | '.join(e.canh_bao)} for e in entries_all_2 if e.trang_thai != 'ok' or e.canh_bao]
    counts = {code: (len(d['GCN']), len(d['GT'])) for code, d in groups_all_2.items()}
    table = config.review_tables(out_dir)
    error_table = []
    if not table:
        content = write_review(out_dir, rows_all, entries_all_2, groups_all_2)
        print(f'   ✓ Bảng rà soát mới {len(rows_all)} dòng: {content}')
    for x in table:
        try:
            n, *_ = review.append_review(x, rows_all, skipped, counts, backup_dir=td['REVIEW_BACKUP'])
        except (PermissionError, review.ReviewChanged) as e:
            error_table.append(f'{x.name}: {e}')
            print(f'   ✗ {x.name}: chưa nối được ({e}) — đóng file trong Excel rồi bấm OCR mới lần nữa (chỉ nối dòng còn thiếu)')
            continue
        print(f'   ✓ {x.name}: thêm {n} dòng')

    print('\n' + '=' * 80)
    print(f'✅ HOÀN THÀNH OCR ĐƠN ĐKĐĐ ĐƠN VỊ {unit.upper()}: {len(groups_all)} hồ sơ mới'
          + (f' — {len(dossier_error)} HỒ SƠ LỖI, CHƯA OCR' if dossier_error else '') + ' (kết quả cần người đối chiếu ảnh trước khi xuất báo cáo)')
    print(f'📁 {out_dir}')
    if code_temp:
        print(f'   ⚠ {len(code_temp)} hồ sơ chưa đọc được tờ / thửa trên đơn (mã tạm, C trống): {_examples(code_temp, 20)} — ở trang Rà soát điền T/U '
              'rồi Lưu, C tự thành CHUACOGIAY_…; thư mục nguồn mang mã tạm (tên cũ nằm trong mã)')
    if center:
        print(f'   ⚠ {len(center)} hồ sơ trùng tờ-thửa với hồ sơ đã có: {_examples(center, 20)} — kiểm tra, đặt Loại bỏ cho hồ sơ không dùng')
    print(f'   Bỏ qua {len(set_result)} hồ sơ đã OCR; phiên {batch} có {len(groups_all_2)} hồ sơ, {account["dong_sau_tach"]} dòng người–thửa')
    if groups_all:
        print(f'⏱ OCR {len(groups_all)} hồ sơ trong {(t1 - t0).total_seconds() / 60:.1f} phút ({t0:%H:%M:%S} → {t1:%H:%M:%S}); trang OK '
              f'{stats["trang_ok"]} (LLM {stats["trang_llm"]}, text layer {stats["trang_text_layer"]}), lỗi {stats["trang_loi"]}'
              + (f'; CHƯA OCR {stats["trang_chua_ocr"]} trang ({cause_summary(nn_total)})' if stats['trang_chua_ocr'] else '')
              + (f'; KHÔNG GỬI MODEL {stats["trang_chan"]} trang (config.LLM_SEND_ALLOWED)' if stats.get('trang_chan') else ''))
    print(f'   Bước tiếp: trang Rà soát OCR (phiên {batch}) — đối chiếu ảnh đơn và CCCD, sửa T/U nếu máy đọc sai (C đổi theo), đặt "Đã kiểm"; '
          'Bước 5 xuất BIEU 01 (Loại 5) kèm thư mục hồ sơ <C>-GCN.pdf / <C>-GT.pdf')
    print('=' * 80)
    if error_table:
        raise SystemExit(f'✗ Chưa nối được dòng vào {len(error_table)} bảng rà soát ({"; ".join(error_table)}) — kết quả OCR đã lưu; đóng Excel rồi '
                         'bấm OCR mới lần nữa')
    if dossier_error:
        raise SystemExit(f'✗ {len(dossier_error)} hồ sơ lỗi khi OCR ({_examples(list(dossier_error), 8)}) — xem dòng ✗ ở trên; thư mục giữ tên cũ, sửa / '
                         'xin lại file rồi bấm OCR mới lần nữa')


if __name__ == '__main__':
    main()
