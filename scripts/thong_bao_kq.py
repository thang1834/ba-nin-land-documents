"""
Thông báo kết quả đăng ký đất đai hàng loạt — Bước 5 --thong-bao (16/11/2026, người dùng: "Có, thêm vào Bước 5").

Mỗi hồ sơ đơn ĐKĐĐ chưa có GCN (dòng đơn — ocr/don_dkdd.la_dong_ddk) có dòng trong BIEU 01 của báo cáo vừa xuất được một THÔNG BÁO KẾT
QUẢ ĐĂNG KÝ ĐẤT ĐAI, dựng bằng đúng hàm của trang Nhập đơn (ui/core/don_dang_ky.tao_thong_bao — nội dung xác nhận, nơi nhận mặc định như
trang đó). Mọi thông báo gộp MỘT file Word để in (mỗi thông báo một trang mới): ThongBao_KetQua_<phần sau BaoCao_ThuThap_OCR_ của tên báo
cáo>.docx cạnh file báo cáo. Hồ sơ GCN (đã có giấy chứng nhận) không có thông báo.

Dữ liệu của từng hồ sơ:
  - đơn đã lưu ở trang Nhập đơn (sổ đơn data/<địa bàn>/nhap_don/<ngày>/<id>/don.json, cùng mã hồ sơ) → đúng các ô đã in trên đơn người
    dân ký (mẫu đơn, năm sinh, giấy tờ nộp kèm, diện tích chung, thời hạn, nguồn gốc…); ngày đăng ký trong nội dung xác nhận = ngày lưu đơn;
  - không có (đơn giấy quét) → các dòng của hồ sơ trong báo cáo (giá trị đã rà soát): H, năm của J, I, L; mỗi dòng một thửa T/U, X, AA,
    Z, AB + thời điểm / thời hạn máy đọc trên đơn; một dòng có ONT/ODT → mẫu đất ở, một dòng khác → nông nghiệp 1 thửa, nhiều dòng →
    nhiều thửa (bảng các thửa).

Số thông báo (<số>/TB-ĐKĐĐ) đánh tự động theo thứ tự hồ sơ trong BIEU 01, mỗi năm (năm của ngày thông báo) đếm riêng, tiếp sau số lớn
nhất đã cấp của năm đó; --tb-so-dau cho số bắt đầu (số nào đã cấp thì bỏ qua, không cấp trùng). Sổ số đã cấp:
data/<địa bàn>/thong_bao/so_thong_bao.json {'cap': [{'nam', 'so', 'ma', 'phien', 'ngay', 'tep', 'luc'}]} — ghi sau khi file Word đã lưu.
Hồ sơ đã có số (xuất lại) giữ số và ngày cũ. Máy chủ trung tâm dựng lại sổ này từ các báo cáo đã cất (trung_tam/bo_chay.py).
"""

import json
import re
import sys
from copy import deepcopy
from datetime import date, datetime
from pathlib import Path

import config
from ocr import don_dkdd, validate

FILE_SO = 'so_thong_bao.json'
TIEN_TO_BAO_CAO = 'BaoCao_ThuThap_OCR_'
TIEN_TO = 'ThongBao_KetQua_'


def duong_dan(dd=None):
    """Sổ số thông báo đã cấp của địa bàn (dd: config.duong_dan / can_dia_ban; None = địa bàn đang chọn)."""
    return Path((dd or config.can_dia_ban())['DIA_BAN_DIR']) / 'thong_bao' / FILE_SO


def _core():
    """ui/core/don_dang_ky (dựng thông báo) + so_don (sổ đơn đã lưu) — như bao_cao_ngay._tien_do."""
    ui = str(Path(config.PROJECT_ROOT) / 'ui')
    if ui not in sys.path:
        sys.path.insert(0, ui)
    from core import don_dang_ky, so_don
    return don_dang_ky, so_don


def doc_so(p):
    """Sổ số đã cấp → [mục]; chưa có → []; hỏng → ValueError (câu cho người dùng): không đoán số khi không đọc được sổ."""
    p = Path(p)
    if not p.exists():
        return []
    try:
        cap = json.loads(p.read_text(encoding='utf-8')).get('cap')
        if not isinstance(cap, list):
            raise ValueError('thiếu danh sách "cap"')
        return [c for c in cap if isinstance(c, dict) and isinstance(c.get('so'), int) and isinstance(c.get('nam'), int)]
    except (OSError, ValueError, AttributeError) as e:
        raise ValueError(f'Không đọc được sổ số thông báo {p.name} ({type(e).__name__}: {e}) — sửa hoặc đổi tên file đó '
                         '(đổi tên thì số đếm lại từ 1, xem số đã cấp trong file cũ để nhập ô Số bắt đầu)') from None


def cap_so(so_ds, cac_ma, ngay, so_dau=None):
    """Số cho các hồ sơ cac_ma (theo thứ tự) → ({mã: mục sổ}, [mục mới cấp], [số bỏ qua vì đã cấp]). Hồ sơ đã có trong sổ → mục cũ
    (giữ số + ngày). Mới: năm = năm của ngay; bắt đầu so_dau hoặc số lớn nhất đã cấp của năm + 1; số đã cấp của năm thì bỏ qua."""
    da = {}
    for c in so_ds:
        da[config.khoa_ma_ho_so(c.get('ma') or '')] = c                          # mục sau cùng của một mã thắng
    dung = {c['so'] for c in so_ds if c['nam'] == ngay.year}
    tiep = so_dau if so_dau else max(dung, default=0) + 1
    out, moi, bo_qua = {}, [], []
    for ma in cac_ma:
        cu = da.get(config.khoa_ma_ho_so(ma))
        if cu is not None:
            out[ma] = cu
            continue
        while tiep in dung:
            bo_qua.append(tiep)
            tiep += 1
        out[ma] = {'nam': ngay.year, 'so': tiep, 'ma': ma, 'ngay': ngay.isoformat()}
        moi.append(out[ma])
        dung.add(tiep)
        tiep += 1
    return out, moi, bo_qua


def don_da_luu(goc):
    """Sổ đơn đã lưu của trang Nhập đơn (data/<địa bàn>/nhap_don/) → {khóa mã hồ sơ: bản ghi don.json còn hiệu lực, mới nhất}."""
    _, SD = _core()
    out = {}
    for f in sorted(Path(goc).glob(f'*/*/{SD.TEP}')) if goc else []:
        try:
            r = json.loads(f.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(r, dict) or r.get('trang_thai') != SD.DA_LUU or not r.get('ma'):
            continue
        k = config.khoa_ma_ho_so(r['ma'])
        if k not in out or str(r.get('cap_nhat_luc') or r.get('tao_luc') or '') >= str(out[k].get('cap_nhat_luc') or out[k].get('tao_luc') or ''):
            out[k] = r
    return out


def du_lieu_don(r, mau_hop_le):
    """Bản ghi sổ đơn → (mẫu, dict ô đơn như tao_thong_bao nhận, chữ ngày đăng ký dd/mm/yyyy) hoặc None (mẫu lạ / thiếu dữ liệu)."""
    d = r.get('du_lieu')
    if r.get('mau') not in mau_hop_le or not isinstance(d, dict):
        return None
    d = dict(d)
    nd = d.pop('thoi_diem_ngay', '')
    if nd:                                    # ô Sử dụng từ thời điểm kiểu ngày (như nhap_don.chuan_bi)
        try:
            d['thoi_diem'] = date.fromisoformat(str(nd))
        except ValueError:
            pass
    try:
        ngay_dk = date.fromisoformat(str(r.get('tao_luc') or '')[:10]).strftime('%d/%m/%Y')
    except ValueError:
        ngay_dk = ''
    return r['mau'], d, ngay_dk


def _chu(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return v.strftime('%d/%m/%Y') if isinstance(v, date) else str(v)


def du_lieu_dong(dong):
    """Các dòng của MỘT hồ sơ đơn trong báo cáo (giá trị đã rà soát) → (mẫu, dict ô đơn) — đơn giấy không có trong sổ đơn."""
    r0 = dong[0]
    j = r0.get('J')
    nam = str(j.year) if isinstance(j, date) else (_chu(j) if re.fullmatch(r'\d{4}', _chu(j)) else '')
    d = {'ho_ten': _chu(r0.get('H')), 'nam_sinh': nam, 'cccd': _chu(r0.get('I')), 'dia_chi': _chu(r0.get('L')),
         'giay_to': ['CCCD'] if any(r.get('_file_gt') for r in dong) else []}
    thua = [{'thua': _chu(r.get('U')), 'to': _chu(r.get('T')), 'dia_chi': _chu(r.get('X')), 'dien_tich': _chu(r.get('AA')).replace('.', ','),
             'loai_dat': _chu(r.get('Z')), 'thoi_han': _chu(r.get('_thoi_han')), 'nguon_goc': _chu(r.get('AB'))} for r in dong]
    if len(dong) > 1:
        d['cac_thua'] = thua
        return 'nnN', d
    t = thua[0]
    d.update({'thua': t['thua'], 'to': t['to'], 'dia_chi_thua': t['dia_chi'], 'dien_tich': t['dien_tich'], 'loai_dat': t['loai_dat'],
              'thoi_diem': _chu(r0.get('_thoi_diem')), 'thoi_han': t['thoi_han'], 'nguon_goc': t['nguon_goc']})
    dat_o = any(m.strip().upper() in validate.DAT_O for m in t['loai_dat'].split('+'))
    return ('dat_o' if dat_o else 'nn1'), d


def gop(docs):
    """Nhiều Document (cùng khổ / lề — tao_thong_bao) → một Document: mỗi thông báo bắt đầu trang mới."""
    from docx.enum.text import WD_BREAK
    from docx.oxml.ns import qn
    from docx.shared import Pt
    dau = docs[0]
    sect = dau.element.body.find(qn('w:sectPr'))
    for d in docs[1:]:
        p = dau.add_paragraph()
        p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.line_spacing = Pt(1)                  # dòng chứa dấu ngắt trang gần như không chiếm chỗ ở trang sau
        p.add_run().add_break(WD_BREAK.PAGE)
        for el in list(d.element.body):
            if el.tag != qn('w:sectPr'):
                sect.addprevious(deepcopy(el))
    return dau


def ten_file(bao_cao):
    """Tên file thông báo theo tên báo cáo: BaoCao_ThuThap_OCR_<x>.xlsx → ThongBao_KetQua_<x>.docx."""
    return TIEN_TO + Path(bao_cao).stem.removeprefix(TIEN_TO_BAO_CAO) + '.docx'


def xuat(rows, bao_cao, ngay=None, so_dau=None, dd=None):
    """Bước 5 [7]: thông báo kết quả cho hồ sơ đơn ĐKĐĐ có dòng trong `rows` (dòng BIEU 01, thứ tự STT) → file cạnh `bao_cao`; lỗi chỉ
    cảnh báo — báo cáo đã ghi. → (Path | None, tóm tắt cho _kiem.json)."""
    print('\n[7] Thông báo kết quả đăng ký đất đai (hồ sơ đơn ĐKĐĐ chưa có GCN)...')
    ngay = ngay or date.today()
    theo_ma = {}
    for r in rows:
        if don_dkdd.la_dong_ddk(r):
            theo_ma.setdefault(r['_ma_ho_so'], []).append(r)
    if not theo_ma:
        print('   - báo cáo không có hồ sơ đơn ĐKĐĐ — không có thông báo (hồ sơ đã có GCN không cần thông báo kết quả đăng ký)')
        return None, {'ho_so': 0}
    dd = dd or config.can_dia_ban()
    so_path = duong_dan(dd)
    try:
        so_ds = doc_so(so_path)
    except ValueError as e:
        print(f'   ⚠ {e}; báo cáo vẫn đã ghi')
        return None, {'loi': str(e)}
    DD, _ = _core()
    da_luu = don_da_luu(dd.get('NHAP_DON_DIR'))
    so, moi, bo_qua = cap_so(so_ds, list(theo_ma), ngay, so_dau)
    docs, tu_don, loi, ok = [], 0, [], set()
    for ma, dong in theo_ma.items():
        s = so[ma]
        r = da_luu.get(config.khoa_ma_ho_so(ma))
        x = du_lieu_don(r, DD.MAU) if r else None
        if x:
            mau, d, ngay_dk = x
        else:
            (mau, d), ngay_dk = du_lieu_dong(dong), ''
        try:
            ngay_tb = date.fromisoformat(s['ngay'])
        except (TypeError, ValueError):
            ngay_tb = ngay
        try:
            docs.append(DD.tao_thong_bao(mau, d, {'so': str(s['so']), 'ngay': ngay_tb, 'ngay_dk': ngay_dk}))
            ok.add(ma)
            tu_don += bool(x)
        except Exception as e:  # noqa: BLE001 — một hồ sơ hỏng không làm mất thông báo của hồ sơ khác
            loi.append(f'{ma}: {type(e).__name__}: {e}')
    if not docs:
        print('   ⚠ Không dựng được thông báo nào:')
        _chi_tiet(loi)
        return None, {'ho_so': len(theo_ma), 'loi': loi}
    out = Path(bao_cao).parent / ten_file(bao_cao)
    try:
        gop(docs).save(out)
    except OSError as e:
        print(f'   ⚠ Không ghi được {out.name} ({type(e).__name__}: {e}) — file đang mở trong Word? Số chưa cấp; báo cáo vẫn đã ghi')
        return None, {'ho_so': len(theo_ma), 'loi': f'{type(e).__name__}: {e}'}
    luc = datetime.now().isoformat(timespec='seconds')
    phien = {ma: str(dong[0].get('_phien') or '') for ma, dong in theo_ma.items()}
    cap = [{**c, 'phien': phien.get(c['ma'], ''), 'tep': out.name, 'luc': luc} for c in moi if c['ma'] in ok]
    if cap:
        try:
            config.ghi_json(so_path, {'cap': so_ds + cap})
        except OSError as e:
            print(f'   ⚠ Không ghi được sổ số {so_path.name} ({type(e).__name__}: {e}) — lần xuất sau có thể cấp lại các số này')
    dung_lai = [so[m] for m in theo_ma if m in ok and so[m] not in moi]
    cac_so = sorted(c['so'] for c in cap)
    print(f'   ✓ {len(docs)} thông báo → {out.name}'
          + (f'; cấp mới số {_khoang(cac_so)}/{DD.SO_TB} ngày {ngay.strftime("%d/%m/%Y")}' if cap else '')
          + (f'; {len(dung_lai)} hồ sơ đã có số từ lần xuất trước — giữ số và ngày cũ' if dung_lai else ''))
    print(f'   - {tu_don} hồ sơ lấy thông tin từ đơn đã lưu ở trang Nhập đơn, {len(docs) - tu_don} hồ sơ theo bảng rà soát (đơn giấy)')
    if bo_qua:
        print(f'   - bỏ qua số đã cấp trước: {_khoang(bo_qua)}')
    if loi:
        print(f'   ⚠ {len(loi)} hồ sơ không dựng được thông báo (không cấp số):')
        _chi_tiet(loi)
    return out, {'tep': out.name, 'ho_so': len(docs), 'ngay': ngay.isoformat(), 'cap': cap, 'dung_lai': len(dung_lai),
                 'tu_don_da_luu': tu_don, 'loi': loi}


def _khoang(so):
    """[1, 2, 3, 7] → '1–3, 7'."""
    so, out = sorted(so), []
    for s in so:
        if out and s == out[-1][1] + 1:
            out[-1][1] = s
        else:
            out.append([s, s])
    return ', '.join(str(a) if a == b else f'{a}–{b}' for a, b in out)


def _chi_tiet(dong):
    for d in dong:
        print(f'      ↳ {d}')
