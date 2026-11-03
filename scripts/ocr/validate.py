"""
Đối chiếu GT ↔ GCN trong từng hồ sơ, dựng dòng người–thửa có căn cứ tài liệu và danh sách vấn đề.

Nguyên tắc:
- Một dòng theo cặp người–thửa mà tài liệu hỗ trợ; không nhân mọi người GT với mọi thửa.
- Người trên GCN thiếu GT giữ phần đọc được; người chỉ có GT chưa rõ quan hệ vẫn ghi riêng và
  đánh dấu DoiChieu, không suy diễn quan hệ.
- Không tự đồng nhất mã hồ sơ với số phát hành; không lấy ngày biến động làm ngày cấp.
- Đủ C/D/I/J chỉ là tiêu chí đủ trường, không xác nhận nội dung đúng pháp lý.
"""

import re
import unicodedata
from datetime import date

from ocr import dia_chi
from ocr.extract import fold, norm_name

# Bộ cột loại đất / diện tích trong báo cáo: chỉ một bên có giá trị → "Xem lại thông tin" (chốt 23/10/2026)
CAP_LOAI_DAT = (('Z', 'AA'), ('AE', 'AF'), ('AJ', 'AK'))

# Biến động chuyển quyền: người nhận ở dòng cuối cùng là chủ hiện tại; chủ ghi trước đó là chủ cũ
TRANSFER_RE = re.compile(r'tang\s*cho|thua\s*ke|chuyen\s*nhuong|chuyen\s*quyen|nhan\s*chuyen|tai\s*san\s*rieng')


def _pick(cands, prefer=None):
    """Chọn ứng viên: ưu tiên hàm prefer, sau đó độ tin cậy cao nhất. Trả (ứng viên, ghi chú)."""
    if not cands:
        return None, ''
    pool = [c for c in cands if prefer(c)] if prefer else []
    pool = pool or cands
    best = max(pool, key=lambda c: ((c.get('src') or {}).get('conf') or 0))
    note = ''
    values = {str(c.get('value')) for c in cands if c.get('value')}
    if len(values) > 1:
        note = f'Nhiều giá trị đọc được: {sorted(values)}; chọn {best.get("value")}'
    return best, note


def _ngay_cap(cert):
    """Ngày cấp: ưu tiên ngày không nằm trong phần biến động và có ngữ cảnh chữ ký/địa danh."""
    cands = [c for c in cert['ngay_cap'] if c.get('value')]
    if not cands:
        return None, 'Không đọc được ngày cấp (dạng ngày…tháng…năm)'
    amend_dates = {b.get('value') for b in cert['bien_dong'] if b.get('value')}
    cands = [c for c in cands if c['value'] not in amend_dates] or cands
    best, note = _pick(cands, prefer=lambda c: ', ngày' in (c.get('ngu_canh') or '') or 'Việt Yên' in (c.get('ngu_canh') or ''))
    return best, note


def _pick_serial(cert, ma_ho_so):
    cands = [c for c in cert['so_phat_hanh'] if not c.get('cu')]
    old = [c for c in cert['so_phat_hanh'] if c.get('cu')]
    if not cands:
        if old:
            return None, ('Không đọc được số phát hành của giấy này; chỉ thấy số GCN cũ trong ghi chú cấp đổi/tách thửa: '
                          + ', '.join(c['value'] for c in old) + ' — không dùng, xem ảnh để điền C')
        return None, 'Không đọc được số phát hành'
    match = [c for c in cands if c.get('khop_ma_ho_so')]
    if match:
        return match[0], ''
    best, note = _pick(cands)
    return best, (note + '; ' if note else '') + f'Số phát hành đọc được "{best.get("value")}" KHÁC mã hồ sơ "{ma_ho_so}"'


def _pick_so_vao_so(cert):
    # Số vào sổ in máy có tiền tố chữ ("CH 04490", "H01838"); chuỗi toàn số thường là chữ viết tay đọc sai → không dùng
    cands = [c for c in cert['so_vao_so'] if not c.get('cu') and re.search(r'[A-Z]', str(c.get('value') or ''))]
    doubtful = [c for c in cert['so_vao_so'] if not c.get('cu') and c not in cands]
    old = [c for c in cert['so_vao_so'] if c.get('cu')]
    if not cands and doubtful:
        return None, ('Số vào sổ đọc được "' + ', '.join(c['value'] for c in doubtful)
                      + '" không có tiền tố chữ (có thể viết tay đọc sai) — không dùng, xem ảnh để điền E')
    if not cands:
        if old:
            return None, ('Số vào sổ chỉ đọc được của GCN cũ (ghi chú cấp đổi/tách thửa): ' + ', '.join(c['value'] for c in old)
                          + ' — không dùng; số của giấy này thường viết tay ở trang 2, xem ảnh để điền E')
        return None, 'Không đọc được số vào sổ (thường viết tay/đóng dấu ở trang 2): xem ảnh để điền E'
    return _pick(cands)


def _names_close(a, b):
    """Hai tên chuẩn hóa khác nhau đúng 1 ký tự (Võ/Vũ, Lỹ/Lý sau khi bỏ dấu: cùng chữ) hoặc hơn kém 1 ký tự:
    OCR đọc sai một chữ ở một trong hai giấy, vẫn ghép nhưng ghi chú xem ảnh."""
    a, b = norm_name(a), norm_name(b)
    if not a or not b or a == b or len(a) < 6:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    if abs(len(a) - len(b)) == 1:
        s, l = (a, b) if len(a) < len(b) else (b, a)
        return any(l[:i] + l[i + 1:] == s for i in range(len(l)))
    return False


def _current_owner_names(cert):
    """Tên người nhận ở dòng biến động chuyển quyền cuối cùng (tặng cho/thừa kế/chuyển nhượng); rỗng nếu không có."""
    for ev in reversed(cert.get('bien_dong', [])):
        if ev.get('ten') and TRANSFER_RE.search(fold(ev.get('noi_dung', ''))):
            return {norm_name(n) for n in (ev.get('ten_cuoi') or ev['ten'])}
    return set()


def _nguoi_nhan(cert):
    """Người nhận ở biến động chuyển quyền cuối cùng trên GCN → [(tên, số giấy tờ ghi trên GCN)]; rỗng nếu không có chuyển quyền.
    Số lấy từ người cùng tên trong phần biến động (số đính chính nếu có), không có thì từ số giấy tờ đọc được trong dòng biến động."""
    for ev in reversed(cert.get('bien_dong', []) if cert else []):
        if ev.get('ten') and TRANSFER_RE.search(fold(ev.get('noi_dung', ''))):
            names = ev.get('ten_cuoi') or ev['ten']
            so_ev = ev.get('so_giay_to') or []
            out = []
            for i, n in enumerate(dict.fromkeys(names)):
                o = next((o for o in cert['chu'] if o.get('trong_bien_dong') and norm_name(o['value']) == norm_name(n)), None)
                so = (o.get('so_giay_to_dinh_chinh') or o.get('so_giay_to')) if o else ''
                if not so and len(names) == len(so_ev):
                    so = so_ev[i]
                out.append((n, so or ''))
            return out
    return []


def _gioi_tinh_gcn(tien_to):
    """Giới tính theo danh xưng trên GCN ("Ông"/"Bà", "Hộ ông"/"Hộ bà"); "Hộ ông (bà)" hay không rõ → ''."""
    f = fold(tien_to or '')
    co_ong, co_ba = bool(re.search(r'\bong\b', f)), bool(re.search(r'\bba\b', f))
    return 'Nam' if co_ong and not co_ba else 'Nữ' if co_ba and not co_ong else ''


def _loai_dat_thua(parcel, muc_dich, md2, nguon_goc, thoi_han):
    """Z/AA/AE/AF/AB của một thửa. Bảng thửa ghi theo dòng (mẫu 2009 nhiều thửa: 'muc_dich' của thửa; bảng mẫu 2003: 'muc_dich_ds'
    các loại của thửa) → theo đúng thửa; còn lại dùng loại đất chung của GCN (mẫu 2024 "Loại đất: A 300,0; B 256,1")."""
    out = {'md1': muc_dich, 'md2': md2, 'AB': nguon_goc, '_thoi_han': thoi_han}
    if parcel and parcel.get('muc_dich_ds'):
        ds = parcel['muc_dich_ds']
        out['md1'], out['md2'] = ds[0], (ds[1] if len(ds) > 1 else None)
        out['du'] = ds[2:]
    elif parcel and parcel.get('muc_dich'):
        out['md1'], out['md2'] = dict(parcel['muc_dich'], dien_tich=None), None
        out['AB'] = (parcel.get('nguon_goc') or {}).get('value') or nguon_goc
        out['_thoi_han'] = (parcel.get('thoi_han') or {}).get('value') or thoi_han
    md1, md2_ = out['md1'], out['md2']
    out['Z'] = md1['ma'] if md1 else ''
    out['AA'] = (md1['dien_tich'] if md1 and md1.get('dien_tich') is not None
                 else parcel['dien_tich']['value'] if parcel and parcel['dien_tich']['value'] not in ('', None) else '')
    out['AE'] = md2_['ma'] if md2_ else ''
    out['AF'] = md2_['dien_tich'] if md2_ and md2_.get('dien_tich') is not None else ''
    return out


def _ghi_loai_dat(r, ld):
    """Ghi chú + nguồn ô cho Z/AE: mã quy đổi từ ký hiệu cũ → ô tô vàng (độ tin cậy thấp) + ghi chú; chưa có mã → ghi chú."""
    for col, md in (('Z', ld['md1']), ('AE', ld['md2'])):
        if not md:
            continue
        if md.get('quy_doi'):
            r['_fields_src'][col] = dict(md.get('src') or {}, conf=0)
            r['_issues'].append(f'Cột {col} = {md["ma"]} quy đổi từ ký hiệu cũ "{md["raw"]}" trên GCN — xem lại mã loại đất')
        elif not md.get('ma'):
            r['_issues'].append(f'Mục đích sử dụng ghi "{md["raw"]}": chưa có mã tương ứng, điền {col} theo quy định hiện hành')
    if ld.get('du'):
        r['_issues'].append(f'Thửa ghi {len(ld["du"]) + 2} loại đất; báo cáo chỉ có 2 cột loại đất, phần còn lại: '
                            + '; '.join(f'{m["raw"]} {m.get("dien_tich") or ""}'.strip() for m in ld['du']))


def _phap_nhan(owners):
    """Chỉ gán khi tài liệu nói rõ; không suy diễn vợ chồng/hộ gia đình từ tên."""
    if not owners:
        return '', '', ''
    if any(o.get('la_ho') for o in owners):
        return 'Hộ gia đình', 'Chủ hộ', ''
    if len(owners) == 1:
        return 'Cá nhân', 'Cá nhân', ''
    return '', '', f'GCN ghi {len(owners)} người; quan hệ (vợ chồng/đồng sử dụng) chưa rõ, để trống M/N'


def build_rows(ma_ho_so, gt_persons, gt_orphans, cert, files):
    """→ (rows, issues) cho một hồ sơ. rows là dict theo cột báo cáo (chữ cột Excel)."""
    # Lỗi trang + thiếu thửa từ extract; hai thông báo số phát hành/ngày cấp sẽ do hàm chọn ứng viên bên dưới ghi
    issues = [i for i in (cert.get('issues', []) if cert else [])
              if not i.startswith(('Không đọc được số phát hành', 'Không đọc được ngày cấp'))]
    gcn_file = ', '.join(files.get('GCN', []))
    gt_file = ', '.join(files.get('GT', []))

    serial = ngay = sv = None
    so_vao_so = ''
    parcels = []
    owners_initial, owners_amend = [], []
    dia_chi_thua = muc_dich = thoi_han = nguon_goc = ''
    md2 = None
    if cert:
        serial, n1 = _pick_serial(cert, ma_ho_so)
        ngay, n2 = _ngay_cap(cert)
        sv, n3 = _pick_so_vao_so(cert)
        so_vao_so = sv['value'] if sv else ''
        for n in (n1, n2, n3):
            if n:
                issues.append(n)
        parcels = cert['thua']
        owners_initial = [o for o in cert['chu'] if not o.get('trong_bien_dong')]
        owners_amend = [o for o in cert['chu'] if o.get('trong_bien_dong')]
        dc, _ = _pick(cert['dia_chi_thua'], prefer=lambda c: not c.get('suy_ra'))   # dòng "Địa chỉ thửa đất" thật đi trước
        dia_chi_thua = dc['value'] if dc else ''
        if dc and dc.get('suy_ra'):
            issues.append(f'Địa chỉ thửa suy ra từ dòng thôn in rời trên GCN mẫu 2003 ("{dc["value"]}"): xem lại ảnh')
        # Mẫu 2024 ghi "Loại đất: <loại 1> <DT1>; <loại 2> <DT2>" → loại/diện tích 1 vào Z/AA, loại 2 vào AE/AF
        md_list = [m for m in cert['muc_dich'] if m.get('dien_tich') is not None]
        if md_list:
            muc_dich, n4 = md_list[0], ''
            md2 = md_list[1] if len(md_list) > 1 else None
            if len(md_list) > 2 and not any(p.get('muc_dich_ds') for p in cert['thua']):   # bảng 2003: loại đất ghi theo thửa
                issues.append(f'GCN ghi {len(md_list)} loại đất; báo cáo chỉ có 2 cột loại đất, phần còn lại ghi ở DoiChieu: '
                              + '; '.join(m['raw'] for m in md_list[2:]))
        else:
            md, n4 = _pick(cert['muc_dich'], prefer=lambda c: bool(c.get('ma')))   # ưu tiên dòng đã ra mã (LUA, ODT...)
            muc_dich = md if md else None
        th, _ = _pick(cert['thoi_han'])
        thoi_han = th['value'] if th else ''
        ng, _ = _pick(cert['nguon_goc'])
        nguon_goc = ng['value'] if ng else ''
        if n4:
            issues.append('Mục đích sử dụng: ' + n4)
        if cert['bien_dong']:
            issues.append('Có ' + str(len(cert['bien_dong'])) + ' dòng biến động/đính chính: ' +
                          ' | '.join(f"{b.get('value') or b.get('raw')}: {b.get('noi_dung', '')[:120]}" for b in cert['bien_dong']))
        if len(cert['thua']) > 1:
            issues.append(f'GCN có {len(cert["thua"])} bộ thửa/tờ/diện tích đọc được (nhiều thửa hoặc thửa lịch sử): kiểm tra')
    else:
        issues.append('Không có file GCN hợp lệ trong hồ sơ')
    if not gt_persons:
        issues.append('Không có GT hợp lệ hoặc không đọc được thẻ nào')

    # Người: GT là nguồn định danh; GCN là nguồn quan hệ với thửa
    # Khớp GT ↔ GCN theo tên chuẩn hóa, hoặc theo số giấy tờ (CCCD 12 số / CMND 9 số = 9 số cuối CCCD)
    # vì tên trên GCN thường bị OCR méo ("Trin Dinh Cat") trong khi số đọc đúng.
    # Cùng tên ở mục cấp lần đầu và mục biến động: ưu tiên bản ở trang cấp (số giấy tờ in rõ hơn); số khác nhau thì cảnh báo
    gcn_names = {norm_name(o['value']): o for o in owners_amend + owners_initial}
    for o in owners_amend:
        base = gcn_names.get(norm_name(o['value']))
        if base is not None and base is not o and o.get('so_giay_to') and base.get('so_giay_to') \
                and o['so_giay_to'] != base['so_giay_to'] and o['so_giay_to'] != base.get('so_giay_to_dinh_chinh'):
            issues.append(f'"{o["value"]}": số giấy tờ ở phần biến động ({o["so_giay_to"]}) khác trang cấp ({base["so_giay_to"]}); dùng trang cấp, xem ảnh')
    gcn_numbers = {}
    for o in owners_initial + owners_amend:
        for n in (str(o.get('so_giay_to') or ''), str(o.get('so_giay_to_dinh_chinh') or '')):
            if n:
                gcn_numbers.setdefault(n, []).append(o)
    persons = []
    seen = set()
    for p in gt_persons:
        name = p['ho_ten']['value']
        key = norm_name(name)
        num = str(p.get('so_dinh_danh') or '')
        owner = gcn_names.get(key)
        how = 'tên'
        same_number = []
        if owner is None and num:
            same_number = gcn_numbers.get(num) or (gcn_numbers.get(num[-9:]) if len(num) == 12 else None) or []
            owner = same_number[0] if same_number else None
            how = 'số giấy tờ'
        if owner is None:
            near_name = next((o for k, o in gcn_names.items() if _names_close(k, key)), None)
            if near_name is not None:
                owner, how = near_name, 'tên gần giống'
        if owner is not None:
            rel = ('Chủ trên GCN' if how == 'tên' else 'Chủ trên GCN (khớp theo số giấy tờ, tên GCN đọc khác)' if how == 'số giấy tờ'
                   else f'Chủ trên GCN (tên GCN đọc là "{owner["value"]}", gần giống thẻ — xem ảnh)')
            seen.add(norm_name(owner['value']))
            # Cùng số giấy tờ (kể cả số đính chính) ở mục cấp lần đầu và mục biến động: cùng một người, dù tên bị cắt ("Tạ Thị")
            nums = {n for n in (num, owner.get('so_giay_to'), owner.get('so_giay_to_dinh_chinh')) if n}
            for o2 in owners_initial + owners_amend:
                if o2.get('so_giay_to') in nums or o2.get('so_giay_to_dinh_chinh') in nums:
                    seen.add(norm_name(o2['value']))
        else:
            rel = 'Chỉ có GT, chưa thấy tên trên GCN'
            # Số gần giống (lệch 1 chữ số) một chủ trên GCN: OCR có thể đọc sai 1 số ở một trong hai phía — chỉ gợi ý
            near = [(n, os_) for n, os_ in gcn_numbers.items() if len(n) == len(num) and num
                    and sum(a != b for a, b in zip(n, num)) == 1]
            if near:
                rel += '; số gần giống chủ GCN ' + ', '.join(f'{os_[0]["value"]} ({n})' for n, os_ in near) + ' — lệch 1 chữ số, xem ảnh'
        seen.add(key)
        persons.append({'from': 'GT', 'gt': p, 'gcn': owner, 'rel': rel})
    for key, o in gcn_names.items():
        if key and key not in seen:
            persons.append({'from': 'GCN', 'gt': None, 'gcn': o, 'rel': 'Trên GCN, thiếu GT'})
            seen.add(key)
    # Biến động chuyển quyền có người nhận đã khớp thẻ GT → chủ ghi trước đó (trang cấp, biến động cũ hơn) là chủ cũ:
    # không lập dòng cho họ (thẻ trong hồ sơ là của chủ hiện tại), chỉ ghi chú để người kiểm biết
    if cert:
        cur = _current_owner_names(cert)
        if cur and any(p['from'] == 'GT' and p['gcn'] and norm_name(p['gcn']['value']) in cur for p in persons):
            former = [p for p in persons if p['from'] == 'GCN' and norm_name(p['gcn']['value']) not in cur]
            if former:
                persons = [p for p in persons if p not in former]
                issues.append('Chủ cũ trên GCN (trước biến động chuyển quyền), không lập dòng: '
                              + ', '.join(dict.fromkeys(p['gcn']['value'] for p in former)))
    for o in gt_orphans:
        persons.append({'from': 'GT-khong-so', 'gt': None, 'gcn': None, 'rel': 'Thẻ không đọc được số định danh',
                        'orphan': o})
    pn, vai_tro, pn_note = _phap_nhan(owners_initial)
    if pn_note:
        issues.append(pn_note)
    if owners_amend and not any(p['from'] == 'GT' and p['gcn'] and p['gcn'].get('trong_bien_dong') for p in persons):
        issues.append('Biến động ghi người mới nhưng GT không có thẻ người đó: xác minh chủ hiện tại')

    # O/P (người sử dụng hiện tại, chốt 02/11/2026): GCN có biến động chuyển quyền → người nhận ghi trên GCN (tên + số giấy tờ ở phần
    # biến động); không có → họ tên và số CCCD trên thẻ GT của người ở dòng đó
    nhan = _nguoi_nhan(cert)
    rows = []
    targets = parcels or [None]
    for p in persons:
        gt = p['gt']
        gcn = p['gcn']
        if nhan:
            mine = [x for x in nhan if gcn is not None and norm_name(x[0]) == norm_name(gcn['value'])]
            ds = mine or nhan
            o_ten, o_so = '; '.join(n for n, _ in ds), '; '.join(s for _, s in ds if s)
        else:
            o_ten, o_so = (gt['ho_ten']['value'], gt['so_dinh_danh']) if gt else ('', '')
        for parcel in targets:
            ld = _loai_dat_thua(parcel, muc_dich, md2, nguon_goc, thoi_han)
            # H/I/J luôn theo GCN (chốt 03/11/2026): tên, số giấy tờ (số đính chính nếu có), ngày sinh — GCN chỉ ghi năm thì J là năm;
            # GCN không có / không ghi thì để trống, không lấy từ thẻ GT
            r = {
                'B': None, 'C': serial['value'] if serial else '', 'D': ngay['value'] if ngay and isinstance(ngay['value'], date) else '',
                'E': so_vao_so,
                'H': gcn['value'] if gcn else '',
                'I': (gcn.get('so_giay_to_dinh_chinh') or gcn.get('so_giay_to') or '') if gcn else '',
                'J': (gcn.get('ngay_sinh') or gcn.get('sinh_nam') or '') if gcn else '',
                'K': (gt['gioi_tinh']['value'] if gt else (_gioi_tinh_gcn(gcn.get('tien_to')) if gcn else '')),
                'L': (gt['thuong_tru']['value'] if gt else ''),
                'M': pn, 'N': vai_tro if pn else '',
                'O': o_ten, 'P': o_so,
                'T': parcel['so_to']['value'] if parcel else '',
                'U': parcel['so_thua']['value'] if parcel else '',
                'X': dia_chi_thua,
                'Z': ld['Z'], 'AA': ld['AA'], 'AB': ld['AB'], 'AE': ld['AE'], 'AF': ld['AF'],
                'AY': 'Loại 4',
                '_ma_ho_so': ma_ho_so, '_file_gcn': gcn_file, '_file_gt': gt_file, '_rel': p['rel'],
                '_so_trang': f"{len(cert['trang']) if cert else 0} / {sum(1 for _ in gt_persons) and files.get('_gt_pages', 0)}",
                '_thoi_han': ld['_thoi_han'],
                '_muc_dich_raw': ld['md1']['raw'] if ld['md1'] else '',
                '_sinh_nam_gcn': gcn.get('sinh_nam', '') if gcn else '',
                '_issues': [], '_fields_src': {},
            }
            if gcn:
                r['_fields_src']['H'] = gcn.get('src')
                if gcn.get('status') == 'mo':
                    r['_issues'].append('Cột H đọc mờ (độ tin cậy thấp), đối chiếu ảnh')
                if not r['I']:
                    r['_issues'].append('GCN không ghi / không đọc được số giấy tờ của người này: để trống I')
                if not r['J']:
                    r['_issues'].append('GCN không ghi / không đọc được năm sinh của người này: để trống J')
                elif not isinstance(r['J'], date):
                    r['_issues'].append(f'GCN chỉ ghi năm sinh: J ghi năm {r["J"]}')
            if gt:
                for k, fld in (('K', gt['gioi_tinh']), ('L', gt['thuong_tru'])):
                    r['_fields_src'][k] = fld.get('src')
                    if fld.get('status') == 'mo':
                        r['_issues'].append(f'Cột {k} đọc mờ (độ tin cậy thấp), đối chiếu ảnh')
                    if fld.get('status') == 'trong':
                        r['_issues'].append(f'Cột {k} trống: không đọc được trên GT')
                for iss in gt.get('issues', []):
                    r['_issues'].append(iss)
                if not gcn:
                    the = ', '.join(str(x) for x in (gt['ho_ten']['value'], gt['so_dinh_danh'],
                                                     gt['ngay_sinh']['value'].strftime('%d/%m/%Y') if isinstance(gt['ngay_sinh']['value'], date)
                                                     else gt['ngay_sinh']['raw']) if x)
                    r['_issues'].append(f'Người không có trên GCN: H/I/J (theo GCN) để trống; thẻ GT ghi {the or "(không đọc được)"}')
                elif r['I'] and gt['so_dinh_danh'] and r['I'] != gt['so_dinh_danh']:
                    r['_issues'].append(f'Số giấy tờ trên GCN ({r["I"]}) khác GT ({gt["so_dinh_danh"]}); nhập theo GCN')
                if gcn and not gt['gioi_tinh']['value'] and _gioi_tinh_gcn(gcn.get('tien_to')):
                    r['K'] = _gioi_tinh_gcn(gcn.get('tien_to'))
                    r['_issues'].append(f'Cột K suy từ danh xưng "{gcn.get("tien_to")}" trên GCN vì GT không đọc được giới tính')
            elif gcn and r['K']:
                r['_issues'].append(f'Cột K suy từ danh xưng "{gcn.get("tien_to")}" trên GCN (không có thẻ GT)')
            if nhan:
                if not r['P']:
                    r['_issues'].append('Biến động chuyển quyền không ghi/đọc được số giấy tờ người nhận: điền P theo GCN')
            elif not gt and gcn:
                r['_issues'].append('Không có thẻ GT của người này: O/P (người SD hiện tại theo GT) để trống')
            if p['rel'] != 'Chủ trên GCN':
                r['_issues'].append(p['rel'])
            if serial:
                r['_fields_src']['C'] = serial.get('src')
                if serial.get('status') == 'mo':
                    r['_issues'].append('Số phát hành đọc mờ')
            if ngay:
                r['_fields_src']['D'] = ngay.get('src')
            if sv:
                r['_fields_src']['E'] = sv.get('src')      # độ tin cậy thấp (đọc lại viết tay khác) → ô tô vàng
            if parcel:
                for k, fld in (('T', parcel['so_to']), ('U', parcel['so_thua']), ('AA', parcel['dien_tich'])):
                    r['_fields_src'][k] = fld.get('src')
                    if fld.get('raw') and fld.get('value') in ('', None):
                        r['_issues'].append(f'Cột {k}: đọc "{fld["raw"]}" nhưng không chuẩn hóa được, để trống')
            _ghi_loai_dat(r, ld)
            r['_issues'] += issues
            ap_dung_dia_chi_bddc(r)
            if r['_dia_chi_chua_2_cap']:
                r['_issues'].append('Địa chỉ thửa chưa chuyển được sang 2 cấp: ' + r['_dia_chi_chua_2_cap'])
            if r['_ly_do_vw']:
                r['_issues'].append(r['_ly_do_vw'])
            rows.append(r)
    if not persons:
        ld = _loai_dat_thua(parcels[0] if parcels else None, muc_dich, md2, nguon_goc, thoi_han)
        rows.append({'B': None, 'C': serial['value'] if serial else '', 'D': ngay['value'] if ngay and isinstance(ngay['value'], date) else '',
                     'E': so_vao_so, 'H': '', 'I': '', 'J': '', 'K': '', 'L': '', 'M': '', 'N': '',
                     'O': '; '.join(n for n, _ in nhan), 'P': '; '.join(s for _, s in nhan if s),
                     'T': parcels[0]['so_to']['value'] if parcels else '', 'U': parcels[0]['so_thua']['value'] if parcels else '',
                     'X': dia_chi_thua, 'Z': ld['Z'], 'AA': ld['AA'], 'AB': ld['AB'], 'AE': ld['AE'], 'AF': ld['AF'],
                     'AY': 'Loại 4', '_ma_ho_so': ma_ho_so, '_file_gcn': gcn_file, '_file_gt': gt_file,
                     '_rel': 'Không đọc được người nào', '_so_trang': '', '_thoi_han': ld['_thoi_han'], '_muc_dich_raw': '',
                     '_sinh_nam_gcn': '', '_issues': ['Không đọc được người nào từ GT/GCN'],
                     '_fields_src': {k: f.get('src') for k, f in (('C', serial), ('D', ngay), ('E', sv if cert else None)) if f}})
        _ghi_loai_dat(rows[-1], ld)
        rows[-1]['_issues'] += issues
        ap_dung_dia_chi_bddc(rows[-1])
        if rows[-1]['_ly_do_vw']:
            rows[-1]['_issues'].append(rows[-1]['_ly_do_vw'])
    return rows, issues


def bang_quy_doi_to():
    """Bảng quy đổi tờ GCN → tờ BĐĐC của địa bàn đang chọn (config.QUY_DOI_TO; người dùng chốt 02/11/2026: "tờ < 55 cộng 100" chỉ
    của Việt Yên, mỗi địa bàn một bảng). Địa bàn chưa có bảng → None (V/W để người kiểm điền)."""
    import config
    return config.QUY_DOI_TO.get(getattr(config, 'DIA_BAN', None))

def _xa_cu(dia_chi_goc, bang):
    """Mục xã cũ của bảng có tên trong địa chỉ thửa máy đọc trên GCN (so sau fold, theo cả từ; ưu tiên tên đứng sau "xã" — thôn mới
    trùng tên xã cũ như "Thôn Vũ Xá, xã Cẩm Lý"). Không thấy, hoặc thấy hai xã khác nhau → None."""
    def k(s):
        return re.sub(r'[^a-z0-9]+', ' ', fold(unicodedata.normalize('NFC', str(s or '')))).strip()
    a = f' {k(dia_chi_goc)} '
    ds = bang.get('xa_cu') or []
    for mau in (' xa {} ', ' {} '):
        thay = [x for x in ds if mau.format(k(x['ten'])) in a]
        if thay:
            return thay[0] if len(thay) == 1 else None
    return None

def to_thua_bddc(t, u, dia_chi_goc='', bang=None):
    """Số hiệu tờ / thửa trên bản đồ địa chính (V/W) từ tờ / thửa ghi trên GCN (T/U) theo bảng quy đổi của địa bàn → (V, W, lý do để
    trống — '' khi tính được). Mỗi mục {to_tu, to_den, cong}: tờ GCN trong [to_tu, to_den] (số cũ) → tờ + cong; trong [to_tu + cong,
    to_den + cong] (GCN đã ghi số mới) → giữ. Có "xa_cu" (Cẩm Lý: Cẩm Lý cũ giữ số, Vũ Xá cũ + 129, Đan Hội cũ + 176 — bảng quy đổi
    tờ bản đồ của xã): chọn mục theo tên xã cũ trong địa chỉ thửa máy đọc trên GCN (dia_chi_goc); tờ đổi từ số cũ sang tờ có trong
    "to_doi_thua" (tờ đã đánh lại số thửa) → W trống, người kiểm tra bản đồ điền. Không có "xa_cu": dùng "mac_dinh" (Việt Yên: tờ < 55
    cộng 100, ngược lại giữ — quy tắc chốt 23/10/2026). Thửa giữ nguyên. Tờ không phải số, không rõ xã cũ, ngoài bảng → V/W trống."""
    t, u = str(t or '').strip(), str(u or '').strip()
    bang = bang_quy_doi_to() if bang is None else bang
    if not t.isdigit():
        return '', u, ''
    if not bang:
        return '', '', 'Địa bàn chưa có bảng quy đổi tờ (config.QUY_DOI_TO): điền tay V/W theo bản đồ địa chính'
    if bang.get('xa_cu'):
        xa = _xa_cu(dia_chi_goc, bang)
        if xa is None:
            return '', '', 'Không rõ xã cũ trong địa chỉ thửa trên GCN để quy đổi tờ: điền tay V/W theo bản đồ địa chính'
        muc = [xa]
    else:
        muc = bang.get('mac_dinh') or []
    so = int(t)
    for m in muc:
        tu, den, cong = int(m['to_tu']), int(m['to_den']), int(m.get('cong') or 0)
        if tu <= so <= den:
            v = str(so + cong)
            if cong and so + cong in set(m.get('to_doi_thua') or ()):
                return v, '', f'Tờ {v} đã đánh lại số thửa (bảng quy đổi tờ): thửa {u} trên GCN là số cũ, tra bản đồ điền tay W'
            return v, u, ''
        if tu + cong <= so <= den + cong:
            return str(so), u, ''
    ten = f' của {muc[0]["ten"]} cũ' if len(muc) == 1 and muc[0].get('ten') else ''
    return '', '', f'Tờ {t} trên GCN ngoài bảng quy đổi tờ{ten}: điền tay V/W theo bản đồ địa chính'


def ap_dung_dia_chi_bddc(row):
    """X → địa chỉ 2 cấp, B = mã xã theo phường (ocr/dia_chi.py); V/W từ T/U khi còn trống (to_thua_bddc — xã cũ lấy từ địa chỉ thửa
    máy đọc, giữ ở '_dia_chi_goc' trước khi chuyển 2 cấp; lý do không tính được ở '_ly_do_vw'). Gọi ở Bước 4 (dòng máy đọc) và gọi lại
    ở Bước 5 sau khi ghép giá trị người kiểm (X/T/U có thể đã sửa). Không chuyển được → X giữ địa chỉ đã bỏ nhãn, B trống, lý do ở
    '_dia_chi_chua_2_cap' để đưa vào Xem lại thông tin."""
    row.setdefault('_dia_chi_goc', row.get('X') or '')
    kq = dia_chi.chuan_hoa(row.get('X'))
    row['X'], row['B'] = kq['X'], kq['ma_xa']
    row['_dia_chi_chua_2_cap'] = '' if kq['ok'] else kq['ly_do']
    row['_ly_do_vw'] = ''
    if row.get('V') in ('', None) and row.get('W') in ('', None):
        row['V'], row['W'], row['_ly_do_vw'] = to_thua_bddc(row.get('T'), row.get('U'), row['_dia_chi_goc'])
    return row


def _j_chi_nam(row):
    """J chỉ có năm sinh (GCN không ghi ngày tháng — chốt 03/11/2026): có giá trị nhưng chưa phải ngày đủ."""
    return row.get('J') not in ('', None) and not isinstance(row['J'], date)

def ly_do_xem_lai(row):
    """Lý do dòng vào sheet "Xem lại thông tin" thay vì "Đã quét hoàn chỉnh" (rỗng = hoàn chỉnh): thiếu C/D/I/J; thiếu địa chỉ
    thửa (X) hoặc chưa chuyển được sang 2 cấp; bộ loại đất/diện tích (Z/AA, AE/AF, AJ/AK) chỉ có một bên."""
    out = [f'Thiếu {k}' for k in ('C', 'D', 'I', 'J') if row.get(k) in ('', None)]
    if _j_chi_nam(row):
        out.append(f'J chỉ có năm sinh {row["J"]} (GCN không ghi ngày tháng)')
    if row.get('X') in ('', None):
        out.append('Thiếu địa chỉ thửa đất (X)')
    elif row.get('_dia_chi_chua_2_cap'):
        out.append(f'Địa chỉ thửa chưa chuyển được sang 2 cấp: {row["_dia_chi_chua_2_cap"]}')
    for a, b in CAP_LOAI_DAT:
        if (row.get(a) in ('', None)) != (row.get(b) in ('', None)):
            out.append(f'Chỉ có một trong hai cột {a}/{b} (loại đất / diện tích)')
    return out


def classify(row):
    """'Đủ C, D, I, J' hoặc 'Thiếu ...' — chỉ xét bốn cột, giá trị rỗng (J chỉ có năm sinh) coi là thiếu."""
    missing = [k for k in ('C', 'D', 'I', 'J') if row.get(k) in ('', None) or (k == 'J' and _j_chi_nam(row))]
    return 'Đủ C, D, I, J' if not missing else 'Thiếu ' + ', '.join(missing)
