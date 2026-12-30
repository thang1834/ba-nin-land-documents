"""
Thông báo kết quả đăng ký đất đai hàng loạt — Bước 5 --thong-bao (16/11/2026, người dùng: "Có, thêm vào Bước 5").

Mỗi hồ sơ đơn ĐKĐĐ chưa có GCN (dòng đơn — ocr/don_dkdd.is_ddk_row) có dòng trong BIEU 01 của báo cáo vừa xuất được một THÔNG BÁO KẾT
QUẢ ĐĂNG KÝ ĐẤT ĐAI, dựng bằng đúng hàm của trang Nhập đơn (ui/core/don_dang_ky.create_notice — nội dung xác nhận, nơi nhận mặc định như
trang đó). Mọi thông báo gộp MỘT file Word để in (mỗi thông báo một trang mới): ThongBao_KetQua_<phần sau BaoCao_ThuThap_OCR_ của tên báo
cáo>.docx cạnh file báo cáo. Hồ sơ GCN (đã có giấy chứng nhận) không có thông báo.

Dữ liệu của từng hồ sơ:
  - đơn đã lưu ở trang Nhập đơn (sổ đơn data/<địa bàn>/nhap_don/<ngày>/<id>/don.json, cùng mã hồ sơ) → đúng các ô đã in trên đơn người
    dân ký (mẫu đơn, năm sinh, giấy tờ nộp kèm, diện tích chung, thời hạn, nguồn gốc…); ngày đăng ký trong nội dung xác nhận = ngày lưu đơn;
  - không có (đơn giấy quét) → các dòng của hồ sơ trong báo cáo (giá trị đã rà soát): H, năm của J, I, L; mỗi dòng một thửa T/U, X, AA,
    Z, AB + thời điểm / thời hạn máy đọc trên đơn; một dòng có ONT/ODT → mẫu đất ở, một dòng khác → nông nghiệp 1 thửa, nhiều dòng →
    nhiều thửa (bảng các thửa). 18/11/2026 (225 / 961 dòng đơn của báo cáo cả xã trống Z, gần hết trống thời hạn → thông báo in ô trống):
    Z trống → mã loại đất của thửa (V/W, không có thì T/U) trong danh sách phân loại Bước 1 của địa bàn (như trang Nhập đơn điền sẵn);
    thời hạn máy không đọc được → theo đúng công thức cột AD của mẫu báo cáo: ONT / ODT "Lâu dài", loại khác đến ngày DEADLINE_AGRICULTURE_PROFESSION.

Trình bày: mỗi thông báo vừa một trang A4 khi được (don_dang_ky.create_notice co chữ dần), bảng nhiều thửa thì hai trang; file Word gộp
mỗi thông báo một section bắt đầu ở trang lẻ (gop) — in hai mặt không thông báo nào nằm ở mặt sau tờ của người khác.

Số thông báo (<số>/TB-ĐKĐĐ) đánh tự động theo thứ tự hồ sơ trong BIEU 01, mỗi năm (năm của ngày thông báo) đếm riêng, tiếp sau số lớn
nhất đã cấp của năm đó; --tb-so-dau cho số bắt đầu (số nào đã cấp thì bỏ qua, không cấp trùng). Sổ số đã cấp:
data/<địa bàn>/thong_bao/so_thong_bao.json {'cap': [{'nam', 'so', 'ma', 'phien', 'ngay', 'tep', 'luc'}]} — ghi sau khi file Word đã lưu.
Hồ sơ đã có số (xuất lại) giữ số và ngày cũ. Máy chủ trung tâm dựng lại sổ này từ các báo cáo đã cất (trung_tam/bo_chay.py).

Bản Rust (`banin thong-bao`, rust/crates/banin/src/thong_bao.rs; docs/ke-hoach-rust.md GĐ3): BANIN_LENH_RUST có `thong-bao` và
BANIN_LENH_RUST_TEP trỏ nhị phân (scripts/lenh_rust.py) thì xuat() đưa các dòng qua file JSON cho lệnh đó làm trọn phần trên (cùng dòng in,
file Word, sổ số, tóm tắt); lệnh nhường (mã lenh_rust.CODE_YIELD — chưa in, chưa ghi gì) hay lỗi, hoặc dòng có kiểu không chắc trùng → làm
bằng Python như cũ. Mặc định tắt.
"""

import json
import logging
import os
import re
import subprocess
import sys
import tempfile
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import config
import lenh_rust
import loi_rust_tep
from ocr import don_dkdd, validate

FILE_NUMBER = 'so_thong_bao.json'
DEADLINE_AGRICULTURE_PROFESSION = '15/10/2063'           # = cột AD (Thời hạn sử dụng) của mẫu BaoCao_ThuThap_OCR: loại đất khác ONT / ODT "Đến hết 15/10/2063"
PREFIX_REPORT = 'BaoCao_ThuThap_OCR_'
PREFIX = 'ThongBao_KetQua_'


def paths(dd=None):
    """Sổ số thông báo đã cấp của địa bàn (dd: config.paths / require_locality; None = địa bàn đang chọn)."""
    return Path((dd or config.require_locality())['LOCALITY_DIR']) / 'thong_bao' / FILE_NUMBER


def _core():
    """ui/core/don_dang_ky (dựng thông báo) + so_don (sổ đơn đã lưu) — như bao_cao_ngay._progress."""
    ui = str(Path(config.PROJECT_ROOT) / 'ui')
    if ui not in sys.path:
        sys.path.insert(0, ui)
    from core import don_dang_ky, so_don
    return don_dang_ky, so_don


def read_number(p):
    """Sổ số đã cấp → [mục]; chưa có → []; hỏng → ValueError (câu cho người dùng): không đoán số khi không đọc được sổ."""
    p = Path(p)
    if not p.exists():
        return []
    try:
        issued = json.loads(p.read_text(encoding='utf-8')).get('cap')
        if not isinstance(issued, list):
            raise ValueError('thiếu danh sách "cap"')
        return [c for c in issued if isinstance(c, dict) and isinstance(c.get('so'), int) and isinstance(c.get('nam'), int)]
    except (OSError, ValueError, AttributeError) as e:
        raise ValueError(f'Không đọc được sổ số thông báo {p.name} ({type(e).__name__}: {e}) — sửa hoặc đổi tên file đó '
                         '(đổi tên thì số đếm lại từ 1, xem số đã cấp trong file cũ để nhập ô Số bắt đầu)') from None


def assign_numbers(ledger, record_ids, date, number_first=None):
    """Số cho các hồ sơ cac_ma (theo thứ tự) → ({mã: mục sổ}, [mục mới cấp], [số bỏ qua vì đã cấp]). Hồ sơ đã có trong sổ → mục cũ
    (giữ số + ngày). Mới: năm = năm của ngay; bắt đầu so_dau hoặc số lớn nhất đã cấp của năm + 1; số đã cấp của năm thì bỏ qua."""
    by_record = {}
    for c in ledger:
        by_record[config.dossier_code_key(c.get('ma') or '')] = c                          # mục sau cùng của một mã thắng
    used = {c['so'] for c in ledger if c['nam'] == date.year}
    next_number = number_first if number_first else max(used, default=0) + 1
    out, new_entries, skipped = {}, [], []
    for record_id in record_ids:
        existing = by_record.get(config.dossier_code_key(record_id))
        if existing is not None:
            out[record_id] = existing
            continue
        while next_number in used:
            skipped.append(next_number)
            next_number += 1
        out[record_id] = {'nam': date.year, 'so': next_number, 'ma': record_id, 'ngay': date.isoformat()}
        new_entries.append(out[record_id])
        used.add(next_number)
        next_number += 1
    return out, new_entries, skipped


def saved_forms(root):
    """Sổ đơn đã lưu của trang Nhập đơn (data/<địa bàn>/nhap_don/) → {khóa mã hồ sơ: bản ghi don.json còn hiệu lực, mới nhất}."""
    _, SD = _core()
    out = {}
    for f in sorted(Path(root).glob(f'*/*/{SD.RECORD_FILE}')) if root else []:
        try:
            r = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(r, dict) or r.get('trang_thai') != SD.SAVED or not r.get('ma'):
            continue
        k = config.dossier_code_key(r['ma'])
        if k not in out or str(r.get('cap_nhat_luc') or r.get('tao_luc') or '') >= str(out[k].get('cap_nhat_luc') or out[k].get('tao_luc') or ''):
            out[k] = r
    return out


def data_form(r, valid_forms):
    """Bản ghi sổ đơn → (mẫu, dict ô đơn như create_notice nhận, chữ ngày đăng ký dd/mm/yyyy) hoặc None (mẫu lạ / thiếu dữ liệu)."""
    d = r.get('du_lieu')
    if r.get('mau') not in valid_forms or not isinstance(d, dict):
        return None
    d = dict(d)
    date_text = d.pop('thoi_diem_ngay', '')
    if date_text:                                    # ô Sử dụng từ thời điểm kiểu ngày (như nhap_don.chuan_bi)
        try:
            d['thoi_diem'] = date.fromisoformat(str(date_text))
        except ValueError:
            pass
    try:
        registration_date = date.fromisoformat(str(r.get('tao_luc') or '')[:10]).strftime('%d/%m/%Y')
    except ValueError:
        registration_date = ''
    return r['mau'], d, registration_date


def _text(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else str(v)


def land_kind_step1():
    """Danh sách phân loại Bước 1 của địa bàn (phiên mới nhất mỗi TDP, gộp như trang Bản đồ) → hàm (tờ, thửa) → mã loại đất ('' khi
    không có); không đọc được → hàm luôn trả ''. (Máy chủ trung tâm không có file Bước 1 → '')."""
    try:
        _core()
        from core import ban_do as BD, paths
        step1 = BD.load_step1_by_tdp([(tdp, BD.step1_path(items[0])) for tdp, items in paths.list_tdp(include_unassigned=True).items()])
    except Exception:  # noqa: BLE001 — thiếu / hỏng file Bước 1 chỉ làm mất phần điền thêm, không làm hỏng thông báo
        return lambda sheet, parcel: ''

    def lookup(sheet, parcel):
        sheet, parcel = _text(sheet).strip(), _text(parcel).strip()
        return str((step1.get(BD.parcel_key(sheet, parcel)) or {}).get('Mã loại đất') or '') if sheet and parcel else ''
    return lookup


def default_deadline(land_type):
    """Thời hạn khi đơn không ghi (máy không đọc được): như cột AD của mẫu báo cáo — có ONT / ODT → "Lâu dài", loại khác → DEADLINE_AGRICULTURE_PROFESSION,
    không có loại đất → ''."""
    record_id = [m.strip().upper() for m in str(land_type or '').split('+') if m.strip()]
    return '' if not record_id else 'Lâu dài' if any(m in validate.RESIDENTIAL_LAND for m in record_id) else DEADLINE_AGRICULTURE_PROFESSION


def fill_blank_fields(t, lookup_type, map_sheet_parcel=(None, None)):
    """Một thửa của thông báo (dict 'to', 'thua', 'loai_dat', 'thoi_han' — dòng bảng thửa hay đơn một thửa): loại đất trống → mã của thửa
    trong danh sách Bước 1 (tờ / thửa bản đồ địa chính `to_thua_bd` trước, rồi tờ / thửa của đơn); thời hạn trống → default_deadline. Sửa tại
    chỗ → 1 khi đã lấy loại đất từ Bước 1, không thì 0."""
    filled = 0
    if not _text(t.get('loai_dat')).strip() and lookup_type and _text(t.get('thua')).strip():
        t['loai_dat'] = lookup_type(*map_sheet_parcel) or lookup_type(t.get('to'), t.get('thua'))
        filled = int(bool(t['loai_dat']))
    if not _text(t.get('thoi_han')).strip() and _text(t.get('thua')).strip():
        t['thoi_han'] = default_deadline(t.get('loai_dat'))
    return filled


def row_data(rows_of_record, lookup_type=None):
    """Các dòng của MỘT hồ sơ đơn trong báo cáo (giá trị đã rà soát) → (mẫu, dict ô đơn, số thửa lấy loại đất từ Bước 1) — đơn giấy
    không có trong sổ đơn. tra_loai: land_kind_step1 (None: không điền thêm)."""
    r0 = rows_of_record[0]
    j = r0.get('J')
    birth_year = str(j.year) if isinstance(j, date) else (_text(j) if re.fullmatch(r'\d{4}', _text(j)) else '')
    i = _text(r0.get('I'))
    d = {'ho_ten': _text(r0.get('H')), 'nam_sinh': birth_year, 'cccd': '' if i == validate.DEAD_I else i, 'dia_chi': _text(r0.get('L')),
         'giay_to': ['CCCD'] if any(r.get('_file_gt') for r in rows_of_record) else []}
    parcel, filled = [], 0
    for r in rows_of_record:
        t = {'thua': _text(r.get('U')), 'to': _text(r.get('T')), 'dia_chi': _text(r.get('X')), 'dien_tich': _text(r.get('AA')).replace('.', ','),
             'loai_dat': _text(r.get('Z')).strip(), 'thoi_han': _text(r.get('_thoi_han')).strip(), 'nguon_goc': _text(r.get('AB'))}
        filled += fill_blank_fields(t, lookup_type, (r.get('V'), r.get('W')))
        parcel.append(t)
    if len(rows_of_record) > 1:
        d['cac_thua'] = parcel
        return 'nnN', d, filled
    t = parcel[0]
    d.update({'thua': t['thua'], 'to': t['to'], 'dia_chi_thua': t['dia_chi'], 'dien_tich': t['dien_tich'], 'loai_dat': t['loai_dat'],
              'thoi_diem': _text(r0.get('_thoi_diem')), 'thoi_han': t['thoi_han'], 'nguon_goc': t['nguon_goc']})
    residential = any(m.strip().upper() in validate.RESIDENTIAL_LAND for m in t['loai_dat'].split('+'))
    return ('dat_o' if residential else 'nn1'), d, filled


@loi_rust_tep.choose_merge()
def merge(docs):
    """Nhiều Document (cùng khổ / lề — create_notice) → một Document, mỗi thông báo một section bắt đầu ở TRANG LẺ (18/11/2026, người dùng
    in hai mặt): thông báo hai trang nằm trọn một tờ, thông báo sau luôn ở mặt trước tờ mới — Word / LibreOffice tự chèn trang trắng khi
    in, không thông báo nào in vào mặt sau tờ của người khác."""
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt
    first = docs[0]
    section = first.element.body.find(qn('w:sectPr'))
    section_type = section.find(qn('w:type'))
    if section_type is None:
        section_type = OxmlElement('w:type')
        section.insert(0, section_type)
    section_type.set(qn('w:val'), 'oddPage')
    for d in docs[1:]:
        p = first.add_paragraph()                                 # đoạn mang sectPr khép section của thông báo trước
        paragraph_format = p.paragraph_format
        paragraph_format.space_before = paragraph_format.space_after = Pt(0)
        paragraph_format.line_spacing = Pt(1)
        paragraph_format.keep_with_next = False
        section.addprevious(p._p)
        p._p.get_or_add_pPr().append(deepcopy(section))
        for element in list(d.element.body):
            if element.tag != qn('w:sectPr'):
                section.addprevious(deepcopy(element))
    return first


def filename(report):
    """Tên file thông báo theo tên báo cáo: BaoCao_ThuThap_OCR_<x>.xlsx → ThongBao_KetQua_<x>.docx."""
    return PREFIX + Path(report).stem.removeprefix(PREFIX_REPORT) + '.docx'


def _json_value(v):
    """Giá trị một dòng → JSON cho `banin thong-bao` (ngày: {'$ngay': 'YYYY-MM-DD'}); kiểu khác (datetime, tuple, số numpy…) → TypeError:
    làm bằng Python."""
    t = type(v)
    if v is None or t in (str, bool, int, float):
        return v
    if t is date:
        return {'$ngay': v.isoformat()}
    if t is list:
        return [_json_value(parsed) for parsed in v]
    if t is dict and all(type(k) is str for k in v) and '$ngay' not in v:
        return {k: _json_value(parsed) for k, parsed in v.items()}
    raise TypeError(t.__name__)


def _export_rust(rows, report, date, number_first, dd):
    """xuat() bằng `banin thong-bao` khi bật → (Path | None, tóm tắt); None = làm bằng Python (chưa bật, dd riêng, chưa chọn địa bàn, dòng
    kiểu lạ, lệnh nhường hay lỗi — các trường hợp này lệnh chưa in, chưa ghi gì)."""
    binary = lenh_rust.second_part('thong-bao')
    if not binary or dd is not None or not config.LOCALITY:
        return None
    try:                                # chữ không mã hóa UTF-8 được (nửa cặp surrogate) cũng làm bằng Python
        payload = json.dumps([_json_value(r) for r in rows], ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (TypeError, ValueError):
        return None
    # BANIN_GOC = gốc mẫu Word (config.TEMPLATE_ROOT, thường là PROJECT_ROOT): lệnh đọc mẫu đất ở từ <gốc>/data/templates như WORD_RESIDENTIAL_LAND
    env = {**os.environ, config.DATA_ROOT_ENV: str(config.DATA_ROOT), 'BANIN_GOC': str(config.TEMPLATE_ROOT)}
    try:
        with tempfile.TemporaryDirectory(prefix='banin_tb_') as temp_dir:
            rows_file, summary_file = Path(temp_dir) / 'dong.json', Path(temp_dir) / 'tom_tat.json'
            rows_file.write_bytes(payload)
            command = [binary, 'thong-bao', '--dong', str(rows_file), '--bao-cao', str(report), '--dia-ban', config.LOCALITY, '--tom-tat', str(summary_file)]
            command += ['--tb-ngay', date.isoformat()] if date else []
            command += ['--tb-so-dau', str(number_first)] if number_first is not None else []
            r = subprocess.run(command, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
            summary = json.loads(summary_file.read_text(encoding='utf-8')) if r.returncode == 0 else None
    except (OSError, ValueError):
        r, summary = None, None
    if r is None or r.returncode == lenh_rust.CODE_YIELD:
        return None
    if summary is None:
        last_line = (r.stderr.strip().splitlines() or [''])[-1][:200]
        logging.getLogger('lenh_rust').warning('banin thong-bao thoát mã %d (%s) — chạy bản Python', r.returncode, last_line)
        return None
    sys.stdout.write(r.stdout)
    return (Path(report).parent / filename(report) if summary['co_tep'] else None), summary['tom_tat']


def export(rows, report, date=None, number_first=None, dd=None):
    """Bước 5 [7]: thông báo kết quả cho hồ sơ đơn ĐKĐĐ có dòng trong `rows` (dòng BIEU 01, thứ tự STT) → file cạnh `bao_cao`; lỗi chỉ
    cảnh báo — báo cáo đã ghi. → (Path | None, tóm tắt cho _kiem.json). Bật bản Rust (BANIN_LENH_RUST=thong-bao) thì lệnh đó làm."""
    rust = _export_rust(rows, report, date, number_first, dd)
    if rust is not None:
        return rust
    print('\n[7] Thông báo kết quả đăng ký đất đai (hồ sơ đơn ĐKĐĐ chưa có GCN)...')
    date = date or datetime.now(timezone(timedelta(hours=7))).date()
    by_record = {}
    for r in rows:
        if don_dkdd.is_ddk_row(r):
            by_record.setdefault(r['_ma_ho_so'], []).append(r)
    if not by_record:
        print('   - báo cáo không có hồ sơ đơn ĐKĐĐ — không có thông báo (hồ sơ đã có GCN không cần thông báo kết quả đăng ký)')
        return None, {'ho_so': 0}
    dd = dd or config.require_locality()
    ledger_path = paths(dd)
    try:
        ledger = read_number(ledger_path)
    except ValueError as e:
        print(f'   ⚠ {e}; báo cáo vẫn đã ghi')
        return None, {'loi': str(e)}
    DD, _ = _core()
    saved = saved_forms(dd.get('FORM_ENTRY_DIR'))
    number, new_entries, skipped = assign_numbers(ledger, list(by_record), date, number_first)
    lookup_type = land_kind_step1()
    docs, from_saved, errors, ok, filled_types, still_blank = [], 0, [], set(), 0, []
    for record_id, rows_of_record in by_record.items():
        s = number[record_id]
        r = saved.get(config.dossier_code_key(record_id))
        parsed = data_form(r, DD.FORM_TYPES) if r else None
        if parsed:
            form, d, registration_date = parsed
            d = {**d, 'cac_thua': [dict(t) for t in d['cac_thua']]} if d.get('cac_thua') else d
            filled_types += sum(fill_blank_fields(t, lookup_type) for t in (d.get('cac_thua') if form == 'nnN' else [d]) or [])
        else:
            (form, d, filled), registration_date = row_data(rows_of_record, lookup_type), ''
            filled_types += filled
        if any(_text(t.get('thua')).strip() and not _text(t.get('loai_dat')).strip() for t in (d.get('cac_thua') if form == 'nnN' else [d]) or []):
            still_blank.append(f'{record_id} (số {s["so"]})')
        try:
            notice_date = date.fromisoformat(s['ngay'])
        except (TypeError, ValueError):
            notice_date = date
        try:
            docs.append(DD.create_notice(form, d, {'so': str(s['so']), 'ngay': notice_date, 'ngay_dk': registration_date}))
            ok.add(record_id)
            from_saved += bool(parsed)
        except Exception as e:  # noqa: BLE001 — một hồ sơ hỏng không làm mất thông báo của hồ sơ khác
            errors.append(f'{record_id}: {type(e).__name__}: {e}')
    if not docs:
        print('   ⚠ Không dựng được thông báo nào:')
        _print_details(errors)
        return None, {'ho_so': len(by_record), 'loi': errors}
    out = Path(report).parent / filename(report)
    try:
        merge(docs).save(out)
    except OSError as e:
        print(f'   ⚠ Không ghi được {out.name} ({type(e).__name__}: {e}) — file đang mở trong Word? Số chưa cấp; báo cáo vẫn đã ghi')
        return None, {'ho_so': len(by_record), 'loi': f'{type(e).__name__}: {e}'}
    issued_at = datetime.now().isoformat(timespec='seconds')
    session_of = {record_id: str(rows_of_record[0].get('_phien') or '') for record_id, rows_of_record in by_record.items()}
    issued = [{**c, 'phien': session_of.get(c['ma'], ''), 'tep': out.name, 'luc': issued_at} for c in new_entries if c['ma'] in ok]
    if issued:
        try:
            config.write_json(ledger_path, {'cap': ledger + issued})
        except OSError as e:
            print(f'   ⚠ Không ghi được sổ số {ledger_path.name} ({type(e).__name__}: {e}) — lần xuất sau có thể cấp lại các số này')
    reused = [number[m] for m in by_record if m in ok and number[m] not in new_entries]
    issued_numbers = sorted(c['so'] for c in issued)
    print(f'   ✓ {len(docs)} thông báo → {out.name}'
          + (f'; cấp mới số {_ranges(issued_numbers)}/{DD.NOTICE_NUMBER_SUFFIX} ngày {date.strftime("%d/%m/%Y")}' if issued else '')
          + (f'; {len(reused)} hồ sơ đã có số từ lần xuất trước — giữ số và ngày cũ' if reused else ''))
    print(f'   - {from_saved} hồ sơ lấy thông tin từ đơn đã lưu ở trang Nhập đơn, {len(docs) - from_saved} hồ sơ theo bảng rà soát (đơn giấy)')
    if filled_types:
        print(f'   - {filled_types} thửa trống loại đất (Z / ô Mục đích của đơn) → lấy mục đích theo danh sách phân loại Bước 1')
    if still_blank:
        print(f'   ⚠ {len(still_blank)} thông báo còn thửa trống mục đích sử dụng (không có loại đất, không có trong danh sách Bước 1) — điền '
              'Z trong bảng rà soát (đơn đã lưu: ô Mục đích ở trang Nhập đơn) rồi xuất lại:')
        _print_details(still_blank[:30] + ([f'… và {len(still_blank) - 30} thông báo khác'] if len(still_blank) > 30 else []))
    if skipped:
        print(f'   - bỏ qua số đã cấp trước: {_ranges(skipped)}')
    if errors:
        print(f'   ⚠ {len(errors)} hồ sơ không dựng được thông báo (không cấp số):')
        _print_details(errors)
    # giu_so (18/11/2026): số đã cấp ở lần xuất trước mà báo cáo này dùng lại — máy chủ dựng sổ số từ cap + giu_so của các báo cáo đã cất,
    # nên báo cáo cũ (nơi ghi cap) bị xóa hay không đẩy lên thì máy chủ vẫn biết các số này, không cấp trùng
    kept = [{k: c[k] for k in ('nam', 'so', 'ma', 'ngay', 'phien') if k in c} for c in reused]
    return out, {'tep': out.name, 'ho_so': len(docs), 'ngay': date.isoformat(), 'cap': issued, 'dung_lai': len(reused), 'giu_so': kept,
                 'tu_don_da_luu': from_saved, 'loai_dat_buoc_1': filled_types, 'con_trong_muc_dich': len(still_blank), 'loi': errors}


def _ranges(number):
    """[1, 2, 3, 7] → '1–3, 7'."""
    number, out = sorted(number), []
    for s in number:
        if out and s == out[-1][1] + 1:
            out[-1][1] = s
        else:
            out.append([s, s])
    return ', '.join(str(a) if a == b else f'{a}–{b}' for a, b in out)


def _print_details(rows_of_record):
    for d in rows_of_record:
        print(f'      ↳ {d}')
