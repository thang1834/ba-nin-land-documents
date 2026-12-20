"""
Tỷ lệ người sửa theo từng trường của bảng Rà soát OCR (CN-8 kế hoạch cải thiện, 01/12/2026) — số đo để đặt ngưỡng "cần xem" theo trường.

Đọc bảng `lich_su` của máy chủ trung tâm (trước / sau từng ô của ra_soat_dong, trigger CSDL ghi): giá trị máy đọc là lần ghi nguồn `ocr`
(máy thợ), lần sửa của người là nguồn `tay` (trang / app), `gop` (gộp bảng chia) và `khoi_phuc` (khôi phục từ Lịch sử); nguồn khác
(Nhập đơn, đẩy dữ liệu, việc nền, sửa thẳng CSDL) không tính. Chỉ dòng đang "Đã kiểm" mới vào số (dòng chưa kiểm chưa ai xem nên chưa
biết ô đúng hay sai); dòng không có lần máy đọc nào trong lich_su (dòng thêm tay, dòng nạp trước 23/11/2026) và dòng bị xóa (người xóa, gộp bảng chia xóa
dòng trùng) chỉ được đếm riêng.

Mỗi trường: số ô máy điền, số ô người sửa (giá trị cuối khác giá trị máy sau khi bỏ khoảng trắng thừa, chuẩn NFC; xóa ô cũng là sửa; đổi chỉ hoa / thường đếm riêng,
không vào số sửa),
tỷ lệ, số ô máy để trống mà người điền thêm. Trường chia ba nhóm: định danh (số phát hành, số vào sổ, ngày cấp, số giấy tờ, ngày sinh),
số (tờ, thửa, diện tích), chữ (còn lại). Máy đọc ghi đè một dòng (thêm lại cùng ID dòng) thì lần trước được chốt rồi tính lại từ đầu.

CHỈ IN SỐ TỔNG HỢP — không bao giờ in giá trị ô, họ tên, số giấy tờ, mã hồ sơ.

Chuỗi kết nối lấy từ biến môi trường TRUNG_TAM_DB_URL (dạng `postgresql+psycopg://…`); kết nối mở ở chế độ chỉ đọc
(default_transaction_read_only), chỉ chạy SELECT. Nên chạy trên bản sao CSDL thật.

Ví dụ (Git Bash, nạp biến trong cùng lệnh, không in giá trị):
  export TRUNG_TAM_DB_URL="$(grep '^TRUNG_TAM_DB_URL=' .secrets/trung_tam.env | tr -d '\\r' | cut -d= -f2-)"; python -X utf8 scripts/ty_le_sua.py
"""
import argparse
import json
import os
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

MACHINE_SOURCE = 'ocr'
HUMAN_SOURCES = ('tay', 'gop', 'khoi_phuc')
REVIEWED_STATUS = 'Đã kiểm'
IDENTITY_COLUMNS = ('C', 'D', 'E', 'I', 'J', 'P', 'AZ')
NUMERIC_COLUMNS = ('T', 'U', 'V', 'W', 'AA', 'AF', 'AK')
GROUP_LABELS = {'identity': 'định danh', 'numeric': 'số', 'text': 'chữ'}

HISTORY_QUERY = """
SELECT phien_ocr_id, nhom, ma, viec, nguon, truoc, sau FROM lich_su
WHERE bang = 'ra_soat_dong' AND ma IS NOT NULL
ORDER BY phien_ocr_id, nhom, ma, id"""


def column_group(column):
    """Group key ('identity' / 'numeric' / 'text') of a review column."""
    return 'identity' if column in IDENTITY_COLUMNS else 'numeric' if column in NUMERIC_COLUMNS else 'text'


def data_columns():
    """[(column, label)] human-editable review columns — Step 4 DATA_COLUMNS without machine '_…' columns."""
    from ocr import review
    return [(c, t) for c, t in review.DATA_COLUMNS if not c.startswith('_')]


def normalize_cell(v):
    """Cell value for comparison: every blank form -> None; text -> NFC with collapsed whitespace;
    anything else (date {"ngay": ...}, numbers) -> key-sorted JSON. The server stores a cleared cell by
    dropping the key, so history records None; other blank forms are only defensive."""
    if isinstance(v, dict) and set(v) == {'ngay'}:
        v = v['ngay']
    if v is None or v == '' or v == {} or v == []:
        return None
    if isinstance(v, str):
        s = ' '.join(unicodedata.normalize('NFC', v).split())
        return s or None
    return json.dumps(v, sort_keys=True, ensure_ascii=False)


class EditCounter:
    """Streaming counter over lich_su rows ordered by (session, table, row id, id): one row's writes are
    adjacent, so only ONE row is kept in memory and finished when the next row starts, the machine
    overwrites it, or input ends (finish). Human-deleted rows are counted separately, never scored."""

    def __init__(self, columns):
        self.columns = list(columns)
        self.row_key = self.row = None      # current row: key (session, table, row id) and {'status', 'deleted', 'cells': {column: [machine, current]}}
        self.counts = {c: {'filled': 0, 'edited': 0, 'added': 0, 'case_only': 0} for c in self.columns}
        self.rows_counted = self.rows_unreviewed = self.rows_rejected = self.rows_without_machine = self.rows_deleted = 0

    def _finish_row(self, d):
        if not d['cells']:
            self.rows_without_machine += 1
            return
        if d['deleted']:
            self.rows_deleted += 1
            return
        if d['status'] != REVIEWED_STATUS:
            if d['status'] == 'Loại bỏ':
                self.rows_rejected += 1
            else:
                self.rows_unreviewed += 1
            return
        self.rows_counted += 1
        for c, (machine, current) in d['cells'].items():
            if machine is not None:
                self.counts[c]['filled'] += 1
                if current != machine:
                    case_only = current is not None and current.casefold() == machine.casefold()
                    self.counts[c]['case_only' if case_only else 'edited'] += 1
            elif current is not None:
                self.counts[c]['added'] += 1

    def _start_row(self, key):
        if self.row is not None:
            self._finish_row(self.row)
        self.row_key, self.row = key, {'status': '', 'deleted': False, 'cells': {}}
        return self.row

    def add(self, session_id, group, row_id, action, source, before, after):
        key = (session_id, group, row_id)
        after = after or {}
        d = self.row if key == self.row_key else self._start_row(key)
        if action == 'them' and source == MACHINE_SOURCE and d['cells']:
            d = self._start_row(key)                # machine overwrote the row: finish the previous pass, restart
        if action == 'xoa':
            d['deleted'] = source != MACHINE_SOURCE           # machine delete-then-reinsert (overwrite) is not a human deletion
            return
        if action == 'them':
            d['deleted'] = False                        # a deleted row was restored
        if 'trang_thai' in after or 'trang_thai' in (before or {}):
            d['status'] = after.get('trang_thai') or ''
        if source == MACHINE_SOURCE:
            changed = self.columns if action == 'them' else [c for c in self.columns if c in after or c in (before or {})]
            for c in changed:
                v = normalize_cell(after.get(c))
                d['cells'][c] = [v, v]
        elif source in HUMAN_SOURCES and action in ('sua', 'them'):
            for c in self.columns:
                if c in d['cells'] and (action == 'them' or c in after or c in (before or {})):
                    d['cells'][c][1] = normalize_cell(after.get(c))

    def finish(self):
        if self.row is not None:
            self._finish_row(self.row)
        self.row_key = self.row = None
        return self


def history_rows(connection):
    """lich_su writes for ra_soat_dong in order — SELECT only."""
    from sqlalchemy import text
    yield from connection.execute(text(HISTORY_QUERY).execution_options(stream_results=True, yield_per=2000))


def read_only_engine(url):
    """Engine whose every transaction is read-only, so a stray write is refused by PostgreSQL."""
    from sqlalchemy import create_engine
    return create_engine(url, connect_args={'options': '-c default_transaction_read_only=on'})


def count_edits(history, columns):
    counter = EditCounter([c for c, _ in columns])
    for r in history:
        counter.add(*r)
    return counter.finish()


def _rate(edited, filled):
    return f'{100 * edited / filled:.1f} %' if filled else '—'


def render_table(counter, columns):
    """Summary table lines (counts only, never cell values)."""
    lines = [f'Dòng Đã kiểm được tính: {counter.rows_counted}; bỏ qua: chưa kiểm {counter.rows_unreviewed}, loại bỏ {counter.rows_rejected}, '
          f'đã xóa {counter.rows_deleted}, không có lần máy đọc {counter.rows_without_machine}', '',
          f'{"Cột":<4} {"Trường":<36} {"Nhóm":<10} {"Máy điền":>9} {"Người sửa":>10} {"Tỷ lệ":>8} {"Người thêm":>11} {"Chỉ hoa/thường":>15}']
    totals = {n: {'filled': 0, 'edited': 0, 'added': 0, 'case_only': 0} for n in (*GROUP_LABELS, 'all')}
    for c, label in columns:
        s = counter.counts[c]
        for n in (column_group(c), 'all'):
            for k in s:
                totals[n][k] += s[k]
        lines.append(f'{c:<4} {label[:36]:<36} {GROUP_LABELS[column_group(c)]:<10} {s["filled"]:>9} {s["edited"]:>10} {_rate(s["edited"], s["filled"]):>8} '
                  f'{s["added"]:>11} {s["case_only"]:>15}')
    lines.append('')
    for n, s in totals.items():
        label = 'Tất cả' if n == 'all' else 'Nhóm ' + GROUP_LABELS[n]
        lines.append(f'{"":<4} {label:<36} {"":<10} {s["filled"]:>9} {s["edited"]:>10} {_rate(s["edited"], s["filled"]):>8} {s["added"]:>11} {s["case_only"]:>15}')
    return lines


def main(argv=None):
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args(argv)
    url = os.environ.get('TRUNG_TAM_DB_URL', '').strip()
    if not url:
        print('Chưa đặt biến môi trường TRUNG_TAM_DB_URL (chuỗi kết nối CSDL, nên là bản sao CSDL thật).', file=sys.stderr)
        return 2
    engine = None
    try:
        engine = read_only_engine(url)
        columns = data_columns()
        with engine.connect() as connection:
            counter = count_edits(history_rows(connection), columns)
    except Exception as e:      # any error: print only the exception class name — messages may contain the connection string
        error_type = type(getattr(e, 'orig', None) or e).__name__
        print(f'Không đọc được CSDL ({error_type}) — kiểm tra TRUNG_TAM_DB_URL (đúng cú pháp, đủ driver) và quyền đọc bảng lich_su.', file=sys.stderr)
        return 1
    finally:
        if engine is not None:
            engine.dispose()
    print('\n'.join(render_table(counter, columns)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
