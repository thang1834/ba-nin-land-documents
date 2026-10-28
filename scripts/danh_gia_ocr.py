"""
Chấm điểm một phiên OCR (Bước 4) theo BỘ CHUẨN — "học từ những lần thất bại": mỗi lần đổi model, đổi prompt hay sửa quy tắc đọc,
chạy lại phiên rồi chấm, để biết chính xác trường nào tốt lên/xấu đi thay vì nhìn bằng mắt.

Bộ chuẩn là JSON {mã hồ sơ: {"gcn": {C, D, E, T, U, Z, AA, AE, AF}, "nguoi": [{H, I, J, K, L}]}}:
  --tao-chuan-tu-ra-soat <ra_soat.xlsx>   lấy các dòng "Đã kiểm" của người rà soát (nguồn đúng nhất)
  --tao-chuan-tu-dot <mã phiên>             lấy kết quả một phiên đã được đối chiếu ảnh (bộ chuẩn tạm)
  --dot <mã phiên> [--chuan <file.json>]    chấm phiên theo bộ chuẩn (mặc định data/chuan/bo_chuan.json)

So sánh: trường GCN lấy ở dòng đầu của hồ sơ; người ghép theo số CCCD (I), không có thì theo tên; H so không phân biệt
hoa/thường/dấu, L so sau khi bỏ dấu và ký tự không phải chữ số. Kết quả in ra màn hình và ghi data/<địa bàn>/dot/<mã phiên>/danh_gia/<mã phiên>.md.

Kho Drive (KHO_BACKEND=drive): chấm qua bộ chạy — chay_tren_kho.py --buoc danh_gia kéo bộ chuẩn chuan/bo_chuan.json của kho và JSON
hồ sơ của phiên về vùng tạm (bộ chuẩn mặc định nằm dưới gốc dữ liệu nên đọc đúng bản kéo về), đẩy danh_gia/ lên; --chuan kho:<file trong
địa bàn> chấm theo bộ chuẩn riêng thay cho bộ chuẩn chung. Tạo bộ chuẩn (--tao-chuan-tu-…) chưa chạy trên kho: chuan/ dùng chung cả kho,
người làm chỉ có quyền xem.

Ví dụ:
  python -X utf8 scripts/danh_gia_ocr.py --tao-chuan-tu-dot dot_2026-10-22
  python -X utf8 scripts/danh_gia_ocr.py --dot dot_2026-10-22-1
  python -X utf8 scripts/chay_tren_kho.py --buoc danh_gia --dot dot_2026-10-22-1 -- danh_gia_ocr.py --dot dot_2026-10-22-1
"""

import argparse
import json
import re
import sys
import unicodedata
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config  # noqa: E402
from ocr import review  # noqa: E402
from ocr.extract import norm_name, strip_accents  # noqa: E402

GCN_FIELDS = ['C', 'D', 'E', 'T', 'U', 'Z', 'AA', 'AE', 'AF']
NGUOI_FIELDS = ['H', 'J', 'K', 'L']
CHUAN_MAC_DINH = config.BO_CHUAN_JSON


def _s(v):
    """Chuẩn hóa giá trị để so: ngày → ISO, số → bỏ .0, chuỗi → NFC + strip (bộ chuẩn gõ tay dấu tổ hợp vẫn so được)."""
    if v is None:
        return ''
    if isinstance(v, (date, datetime)):
        return v.strftime('%Y-%m-%d')
    if isinstance(v, float):
        return f'{v:g}'
    s = unicodedata.normalize('NFC', str(v)).strip()
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}T.*', s):
        return s[:10]
    if re.fullmatch(r'\d+\.0', s):
        return s[:-2]
    return s


def _eq(field, a, b):
    a, b = _s(a), _s(b)
    if field == 'H':
        return norm_name(a) == norm_name(b)
    if field == 'L':                       # địa chỉ: bản ngắn ("TDP Đông") nằm trong bản dài là coi như khớp
        na, nb = (re.sub(r'[^a-z0-9]', '', strip_accents(x).lower()) for x in (a, b))
        return bool(na) and bool(nb) and (na in nb or nb in na)
    if field in ('T', 'U'):
        return a.lstrip('0') == b.lstrip('0')
    return a == b


def rows_to_chuan(rows):
    """Danh sách dòng (dict theo chữ cột + _ma_ho_so) → bộ chuẩn."""
    out = {}
    for r in rows:
        ma = r.get('_ma_ho_so') or r.get('Mã hồ sơ')
        hs = out.setdefault(ma, {'gcn': {}, 'nguoi': []})
        if not hs['gcn']:
            hs['gcn'] = {k: _s(r.get(k)) for k in GCN_FIELDS}
        person = {k: _s(r.get(k)) for k in ['I'] + NGUOI_FIELDS}
        if person['I'] or person['H']:
            if not any(p['I'] == person['I'] and p['H'] == person['H'] for p in hs['nguoi']):
                hs['nguoi'].append(person)
    return out


def load_batch_rows(batch_id):
    from ocr import ingest
    d = config.thu_muc_dot(batch_id)['HO_SO']
    if not d.exists():
        raise SystemExit(f'✗ Không có phiên {batch_id} ({d})')
    rows = []
    for f in ingest.tim_json_ho_so(d.parent):
        rows += json.load(open(f, encoding='utf-8'))['rows']
    return rows


def cham(chuan, rows):
    """→ (bảng điểm theo trường, danh sách sai lệch, tổng kết hồ sơ)."""
    by_ma = {}
    for r in rows:
        by_ma.setdefault(r['_ma_ho_so'], []).append(r)
    diem = {k: {'dung': 0, 'sai': 0, 'thieu': 0} for k in GCN_FIELDS + NGUOI_FIELDS}
    lech, tong = [], {'ho_so': 0, 'thieu_ho_so': 0, 'nguoi_thieu': 0, 'dong_thua': 0}
    for ma, hs in chuan.items():
        tong['ho_so'] += 1
        got = by_ma.get(ma, [])
        if not got:
            tong['thieu_ho_so'] += 1
            lech.append((ma, '*', 'cả hồ sơ', '(không có dòng nào)'))
            continue
        for k in GCN_FIELDS:
            want, have = hs['gcn'].get(k, ''), _s(got[0].get(k))
            if not want:
                continue
            if _eq(k, want, have):
                diem[k]['dung'] += 1
            elif not have:
                diem[k]['thieu'] += 1
                lech.append((ma, k, want, '(trống)'))
            else:
                diem[k]['sai'] += 1
                lech.append((ma, k, want, have))
        matched = set()
        for p in hs['nguoi']:
            cand = [r for r in got if (p['I'] and _s(r.get('I')) == p['I']) or (not p['I'] and _eq('H', r.get('H'), p['H']))]
            if not cand:
                tong['nguoi_thieu'] += 1
                lech.append((ma, 'người', f"{p['H']} ({p['I']})", '(không có dòng)'))
                continue
            r = cand[0]
            matched.add(id(r))
            for k in NGUOI_FIELDS:
                want, have = p.get(k, ''), _s(r.get(k))
                if not want:
                    continue
                if _eq(k, want, have):
                    diem[k]['dung'] += 1
                elif not have:
                    diem[k]['thieu'] += 1
                    lech.append((ma, k, want, '(trống)'))
                else:
                    diem[k]['sai'] += 1
                    lech.append((ma, k, want, have))
        extra = {id(r) for r in got} - matched
        # mỗi người có thể nhiều dòng (nhiều thửa): chỉ đếm dòng thừa theo người không có trong chuẩn
        extra_people = {(_s(r.get('I')), norm_name(_s(r.get('H')))) for r in got if id(r) in extra}
        extra_people -= {(p['I'], norm_name(p['H'])) for p in hs['nguoi']}
        if extra_people:
            tong['dong_thua'] += len(extra_people)
            lech.append((ma, 'dòng thừa', '', ', '.join(f'{h} ({i})' for i, h in sorted(extra_people))))
    return diem, lech, tong


def bao_cao(batch_id, chuan_path, diem, lech, tong):
    tot = sum(v['dung'] + v['sai'] + v['thieu'] for v in diem.values())
    ok = sum(v['dung'] for v in diem.values())
    lines = [f'# Chấm điểm OCR phiên `{batch_id}` theo bộ chuẩn `{chuan_path.name}`', '',
             f'Hồ sơ trong chuẩn: {tong["ho_so"]}; thiếu hẳn: {tong["thieu_ho_so"]}; người thiếu dòng: {tong["nguoi_thieu"]}; '
             f'người thừa (không có trong chuẩn): {tong["dong_thua"]}', '',
             f'**Đúng {ok}/{tot} ô = {100 * ok / tot:.1f}%**' if tot else '**Không có ô nào để so**', '',
             '| Trường | Đúng | Sai | Trống |', '|---|---|---|---|']
    for k, v in diem.items():
        if v['dung'] + v['sai'] + v['thieu']:
            lines.append(f'| {k} | {v["dung"]} | {v["sai"]} | {v["thieu"]} |')
    if lech:
        lines += ['', '## Sai lệch', '', '| Hồ sơ | Trường | Chuẩn | Đọc được |', '|---|---|---|---|']
        lines += [f'| {ma} | {k} | {str(w)[:60]} | {str(h)[:60]} |' for ma, k, w, h in lech]
    return '\n'.join(lines)


def main():
    ap = argparse.ArgumentParser(description='Chấm điểm phiên OCR theo bộ chuẩn')
    ap.add_argument('--dot', '--phien', dest='dot', help='mã phiên Bước 4 cần chấm')
    ap.add_argument('--chuan', default=str(CHUAN_MAC_DINH),
                    help='file bộ chuẩn JSON (mặc định data/chuan/bo_chuan.json; qua bộ chạy kho: chuan/bo_chuan.json của kho, '
                         'hoặc kho:<file trong địa bàn> để chấm theo bộ chuẩn riêng)')
    ap.add_argument('--tao-chuan-tu-ra-soat', metavar='XLSX', help='tạo bộ chuẩn từ các dòng Đã kiểm của bảng rà soát')
    ap.add_argument('--tao-chuan-tu-dot', metavar='MA_PHIEN', help='tạo bộ chuẩn tạm từ kết quả một phiên đã đối chiếu ảnh')
    config.them_tham_so_dia_ban(ap)
    a = ap.parse_args()
    if a.dot or a.tao_chuan_tu_dot:
        config.ap_dung_dia_ban(a)
    chuan_path = Path(a.chuan)
    if a.tao_chuan_tu_ra_soat or a.tao_chuan_tu_dot:
        if a.tao_chuan_tu_ra_soat:
            rows = [r for r in review.read_review(a.tao_chuan_tu_ra_soat) if r['_trang_thai'] == review.STATUS_DA]
            nguon = f'{a.tao_chuan_tu_ra_soat} (dòng Đã kiểm)'
        else:
            rows = load_batch_rows(a.tao_chuan_tu_dot)
            nguon = f'phiên {a.tao_chuan_tu_dot} (chưa qua người kiểm — bộ chuẩn tạm)'
        chuan = rows_to_chuan(rows)
        if not chuan:
            raise SystemExit('✗ Không có dòng nào để làm bộ chuẩn (bảng rà soát chưa có dòng "Đã kiểm"?) — giữ nguyên bộ chuẩn cũ. '
                             'Mở trang Rà soát OCR, đối chiếu ảnh, đặt "Đã kiểm" cho từng dòng rồi chạy lại.')
        if chuan_path.exists():
            cu = {k: v for k, v in json.load(open(chuan_path, encoding='utf-8')).items() if not k.startswith('_')}
            mat = sorted(set(cu) - set(chuan))
            if mat:
                print(f'   ⚠ Bộ chuẩn mới không có {len(mat)} hồ sơ đang có trong bộ chuẩn cũ ({", ".join(mat[:5])}...): giữ lại các hồ sơ đó')
                for k in mat:
                    chuan[k] = cu[k]
        chuan_path.parent.mkdir(parents=True, exist_ok=True)
        json.dump({'_nguon': nguon, '_tao_luc': datetime.now().isoformat(timespec='seconds'), **chuan},
                  open(chuan_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print(f'✅ Bộ chuẩn {len(chuan)} hồ sơ, {sum(len(h["nguoi"]) for h in chuan.values())} người → {chuan_path}\n   nguồn: {nguon}')
        return
    if not a.dot:
        ap.error('cần --dot <mã phiên> hoặc --tao-chuan-tu-...')
    if not chuan_path.exists():
        raise SystemExit(f'✗ Chưa có bộ chuẩn {chuan_path}: tạo bằng --tao-chuan-tu-ra-soat hoặc --tao-chuan-tu-dot')
    chuan = {k: v for k, v in json.load(open(chuan_path, encoding='utf-8')).items() if not k.startswith('_')}
    diem, lech, tong = cham(chuan, load_batch_rows(a.dot))
    md = bao_cao(a.dot, chuan_path, diem, lech, tong)
    out = config.thu_muc_dot(a.dot)['DANH_GIA'] / f'{a.dot}.md'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding='utf-8')
    print(md)
    print(f'\n📄 {out}')


if __name__ == '__main__':
    main()
