"""Bộ chạy con của máy thợ cho Đổi tên theo mã GCN (trung_tam/tho.py gọi bằng tiến trình con — dừng được cả cây khi mất việc). Dùng lại
nguyên lõi scripts/doi_ten_gcn.py như trang Đổi tên theo mã GCN trên máy (ui/api/routers/doi_ten_gcn.py): bộ nhớ đọc mã nằm ở
data/_he_thong/doi_ten/ của chính máy thợ, nên kế hoạch tính lại lúc đổi khớp đúng lần đọc (và khớp trang Đổi tên trên máy đó).

  python -X utf8 -m trung_tam.tho_doi_ten doc --thu-muc <thư mục> --ra <file JSON> [--llm] [--song-song N] [--gcn] [--doc-lai]
      đọc mã các PDF chưa đọc ("[i/N] <tên>" mỗi file xong; --doc-lai: Đọc lại từ đầu — bỏ kết quả máy đọc đã nhớ trước, giữ mã đã
      duyệt), rồi ghi {nhat_ky, llm_hong, so_luong: {goi_y, toi_da} (số luồng đọc song song của máy này), machine_sentence (dòng cấu hình máy
      thợ — dt.machine_sentence), read_warning (dt.read_warning: không ghi được nhật ký, model OCR không trả lời, không đọc song song được),
      …trang_thai()}
  python -X utf8 -m trung_tam.tho_doi_ten doi --thu-muc <thư mục> --ra <file JSON> --sua <file JSON> [--gcn]
      tính lại kế hoạch với sửa của người dùng ({khóa dòng: {ma?, doi?}}) rồi đổi tên → {ket_qua: [[tên cũ, tên mới, lỗi]], nhat_ky,
      canh_bao, thanh_cong, loi: [câu từng file hỏng] (dt.rename_result_sentence — cùng câu với trang trên máy), …trang_thai() SAU khi đổi}.
      Không có dòng nào để đổi → mã thoát 2 kèm câu ✗.
trang_thai(): {ke_hoach (dòng plan() theo thứ tự tên — mang đủ khóa BASE_FIELDS nên máy chủ tính lại được theo ô sửa bằng dt.recalculate,
không cần thư mục), thu_tu (khóa dòng theo thứ tự hiện trên bảng — dt.table_order: dòng cần xem lên trên), trung_da_co (tên đang có
trong _trung), read_journal (kết quả đọc từng file), tom_tat_doc (dt.read_journal_summary), nhat_ky_doi_ten {dong (MAX_LOG_LINES dòng
mới nhất), row_count, so_lan}}. Dừng giữa lúc đọc (việc bị hủy → máy thợ dừng cả cây tiến trình): bộ nhớ đọc mã ghi sau TỪNG file nên
phần đã đọc được giữ, lần Đọc mã sau chỉ đọc phần còn lại.

Bản Rust (28/11/2026, mặc định tắt): BANIN_LENH_RUST có `doi-ten-gcn` + BANIN_LENH_RUST_TEP (scripts/lenh_rust.py) thì main chạy
`banin doi-ten-gcn <cùng tham số>` (rust/crates/banin/src/doi_ten_gcn/: `doc` không --llm — RapidOCR + pdfium Rust —, `doi`); lệnh
nhường (mã lenh_rust.CODE_YIELD — --llm, dạng chưa chắc trùng — trước khi ghi gì) thì chạy tiếp bản Python này; mã lenh_rust.CODE_YIELD_NEXT (bản
Rust đã đọc một phần rồi gặp dạng lạ giữa lượt) thì bản Python đọc nốt phần còn lại — bỏ --doc-lai, phần đã đọc nằm trong bộ nhớ."""

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MAX_LOG_LINES = 500                    # số dòng nhật ký đổi tên gửi lên máy chủ (mới nhất trước) — cả nhật ký vẫn nằm trong thư mục


def _scripts():
    path = str(PROJECT_ROOT / 'scripts')
    if path not in sys.path:
        sys.path.insert(0, path)


def _dt():
    _scripts()
    import doi_ten_gcn
    return doi_ten_gcn


def sua_sach(edits, existing_names):
    """Như ui/api/routers/doi_ten_gcn.sua_sach: chỉ khóa dòng của file đang có, chỉ hai trường ma / doi."""
    cleaned = {}
    for key, edit in (edits or {}).items():
        if not isinstance(edit, dict) or (key not in existing_names and key.rpartition('|')[0] not in existing_names):
            continue
        kept = {field: edit[field] for field in ('ma', 'doi') if edit.get(field) is not None}
        if kept:
            cleaned[key] = kept
    return cleaned


def trang_thai(core, directory, gcn):
    """Phần kết quả cả hai lệnh cùng trả (xem docstring đầu file) — trang trên app dựng bảng, khối đổi tên và hai nhật ký từ đây."""
    memory = core.read_cache(directory)
    try:
        log = core.read_journal(directory)
    except OSError:
        log = []
    plan = core.plan(directory, memory, gcn=gcn)
    summary, entries = core.read_journal_rows(directory, memory)
    return {'ke_hoach': plan, 'thu_tu': core.table_order(plan), 'trung_da_co': sorted(core.name_in_duplicate(directory)),
            'nhat_ky_doc': entries, 'tom_tat_doc': core.read_journal_summary(summary),
            'nhat_ky_doi_ten': {'dong': log[:MAX_LOG_LINES], 'so_dong': len(log), 'so_lan': len({row['File nhật ký'] for row in log})}}


def main(argv=None):
    parser = argparse.ArgumentParser(prog='python -m trung_tam.tho_doi_ten')
    parser.add_argument('command', choices=('doc', 'doi'))
    parser.add_argument('--thu-muc', dest='directory', required=True)
    parser.add_argument('--ra', dest='output', required=True)
    parser.add_argument('--sua', dest='edits', default=None)
    parser.add_argument('--llm', action='store_true')
    parser.add_argument('--gcn', action='store_true')
    parser.add_argument('--song-song', dest='parallel', type=int, default=1)
    parser.add_argument('--doc-lai', dest='reread', action='store_true')
    argv = sys.argv[1:] if argv is None else list(argv)
    _scripts()
    import lenh_rust
    code = lenh_rust.run_command('doi-ten-gcn', argv, PROJECT_ROOT)
    if code == lenh_rust.CODE_YIELD_NEXT:          # bản Rust đã đọc một phần rồi nhường: đọc nốt, không đọc lại từ đầu
        argv = [item for item in argv if item != '--doc-lai']
    elif code is not None:
        return code
    args = parser.parse_args(argv)
    core = _dt()
    directory = Path(args.directory)
    if args.command == 'doc':
        def after(index, total, name, _level):
            print(f'   • [{index + 1}/{total}] {name}', flush=True)
        if args.reread:
            core.reread_from_start(directory)
        stats = {}
        _, llm_failed = core.read_folder(directory, llm=args.llm, after=after, parallel=args.parallel, notice_list=stats)
        machine, speed = core.machine_config(), core.read_speed()
        suggested, maximum = core.parallel_suggestion(machine, None, speed)
        result = {'nhat_ky': stats.get('nhat_ky'), 'llm_hong': llm_failed, 'so_luong': {'goi_y': suggested, 'toi_da': maximum},
              'cau_may': core.machine_sentence(machine, speed, suggested, maximum, owner='Máy thợ'), 'canh_bao_doc': core.read_warning(stats, llm_failed, 'Đọc mã'),
              **trang_thai(core, directory, args.gcn)}
        print(f'✅ Đọc xong {len(result["ke_hoach"])} dòng kế hoạch', flush=True)
    else:
        edits = json.loads(Path(args.edits).read_text(encoding='utf-8')) if args.edits else {}
        files = {item.name for item in core.list_pdf(directory)}
        plan = core.plan(directory, core.read_cache(directory), sua_sach(edits, files), args.gcn)
        if not any(row['doi'] for row in plan):
            print('✗ Chưa có file nào để đổi tên — tick dòng cần đổi hoặc sửa mã.', flush=True)
            return 2
        warning = ''
        try:
            results, log_name = core.rename(directory, plan)
        except core.RenamedNotFullyWritten as error:
            results, log_name, warning = error.result, error.name_nk, str(error)
        except (OSError, ValueError) as error:
            print(f'✗ Chưa đổi tên file nào — không ghi được vào thư mục này ({type(error).__name__}).', flush=True)
            return 1
        summary = core.rename_result_sentence(plan, results, log_name, warning)
        try:
            state = trang_thai(core, directory, args.gcn)
        except (OSError, ValueError):               # file ĐÃ đổi: không đọc lại được thư mục thì vẫn phải báo kết quả đổi (trang nhắc Đọc mã lại)
            state = {}
        result = {'ket_qua': [list(row) for row in results], 'nhat_ky': log_name, 'canh_bao': warning, 'thanh_cong': summary['thanh_cong'], 'loi': summary['loi'], **state}
        print(f'✅ Đã xử lý {sum(1 for row in results if not row[2])} / {len(results)} file', flush=True)
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, default=str), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
