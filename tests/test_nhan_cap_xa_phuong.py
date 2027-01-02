"""Khoá #1677: nhãn xã/phường + thôn/TDP không hard-code ở các chỗ đã rà (28/12/2026).

Xã → cả xã/thôn, phường → cả phường/TDP, đặc khu → cả đặc khu + thôn / TDP, chưa biết → cả xã + thôn / TDP. Giao diện qua
chuCaXa/chuThon (cap-don-vi), câu lỗi máy chủ qua cap_dia_ban (Python) và loi::thon (Rust).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _doc(p):
    return (ROOT / p).read_text(encoding='utf-8')


def test_nhan_cap_khong_hard_code():
    import config

    # máy chủ đặt nhãn "(cả …)" của biểu đồ/Tiến độ theo cấp — khớp chuCaXa (cap-don-vi) và loi::thon::chu_ca_xa
    assert [config.whole_commune_owner(c) for c in ('Xã', 'Phường', 'Đặc khu', '')] == \
        ['cả xã', 'cả phường', 'cả đặc khu', 'cả xã']
    assert "(cả đặc khu)" in _doc('ui/web/src/components/chung/bieu-do.ts')   # laCaXa nhận chuỗi tổng đặc khu

    # Sheet Sổ theo dõi phía Rust nhãn theo cấp như Python, không còn nhường phường / đặc khu (#1677)
    sheet_rs = _doc('rust/crates/kho_drive/src/sheet/so_theo_doi.rs')
    assert 'loi::thon::chu_ca_xa(cap_xa)' in sheet_rs and 'loi::thon::chu_thon(cap_xa)' in sheet_rs
    assert '"Cả xã (mỗi thửa một lần)".to_string()' not in sheet_rs and 'địa bàn phường / đặc khu' not in sheet_rs
    assert 'phường / đặc khu: Sheet chữ TDP' not in _doc('rust/crates/may_chu/src/tuyen_ghi/google_sheet.rs')

    # thư mục báo cáo không phiên trong cây kho Drive theo cấp ở cả hai bản, không hard-code "Cả xã" (#1677)
    muc_luc_py = _doc('trung_tam/muc_luc_drive.py')
    assert 'cap_dia_ban.commune_level' in muc_luc_py and 'whole_commune_owner' in muc_luc_py
    assert "('Cả xã',)" not in muc_luc_py
    muc_luc_rs = _doc('rust/crates/kho_drive/src/muc_luc.rs')
    assert 'loi::thon::chu_ca_xa(cap_xa)' in muc_luc_rs and '"Cả xã".into()' not in muc_luc_rs

    # nhãn mục báo cáo gom của day_len theo cấp địa bàn đang đẩy ở cả hai bản, không hard-code "báo cáo gom cả xã" (#1677)
    day_len_py = _doc('trung_tam/day_len.py')
    assert "combined_report_label(cfg, ma, dd['LOCALITY_PATH'])" in day_len_py
    assert 'whole_commune_owner(cfg.commune_level_name(ma, locality_path))' in day_len_py
    assert "'báo cáo gom cả xã', thu" not in day_len_py
    day_len_rs = _doc('rust/crates/banin/src/day_len/mod.rs')
    assert 'loi::thon::chu_ca_xa(c.cap_xa_tu_tep(&ts.ma, &dd.dia_ban))' in day_len_rs
    assert '"báo cáo gom cả xã"' not in day_len_rs
    # cấp đọc từ dia_ban.json của đúng cây đang đẩy (--goc): phường / đặc khu đổi nhãn, xã / chưa biết cấp giữ câu cũ
    import json
    import tempfile
    from trung_tam import day_len
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'dia_ban.json'
        nhan = []
        for xa_moi in ('Xã P', 'Phường P', 'Đặc khu P', 'P'):
            f.write_text(json.dumps({'dia_chi_2_cap': {'xa_moi': xa_moi}}, ensure_ascii=False), encoding='utf-8')
            nhan.append(day_len.combined_report_label(config, 'tinh_t/xa_p', f))
        assert nhan == ['báo cáo gom cả xã', 'báo cáo gom cả phường', 'báo cáo gom cả đặc khu', 'báo cáo gom cả xã']
        assert day_len.combined_report_label(config, 'tinh_t/xa_p', Path(d) / 'khong-co.json') == 'báo cáo gom cả xã'

    # dòng Lưu ý cuối tách theo thôn / thôn cũ ghi tổng theo cấp địa bàn ở cả hai bản + giao diện dịch dòng (#1677)
    tach_py = _doc('scripts/1_process_land_data.py')
    assert 'whole_commune_owner(config.commune_level_name(config.LOCALITY))' in tach_py and 'để ra tổng cả xã' not in tach_py
    tach_rs = _doc('rust/crates/buoc_1/src/tach.rs')
    assert 'chu_ca_xa(&v.cap_xa)' in tach_rs and 'để ra tổng cả xã' not in tach_rs
    assert 'cap_xa: c.cap_xa(c.dia_ban.as_deref().unwrap_or("")).to_string()' in _doc('rust/crates/banin/src/buoc_1.rs')
    nhan_viec = _doc('ui/web/src/components/may_tho/nhan-viec.ts')
    assert '(cả xã|cả phường|cả đặc khu)' in nhan_viec and "'cap.ca_dac_khu'" in nhan_viec

    # câu ghi chú phân khai của báo cáo ngày ghi chữ thôn theo cấp ở cả hai bản + giao diện dịch cả ba dạng (#1677)
    bcn_py = _doc('scripts/bao_cao_ngay.py')
    assert 't = config.village_owner(commune_level_name)' in bcn_py and 'chia theo thôn dựa trên tờ bản đồ của thôn' not in bcn_py
    assert 'person.commune_level_name()' in bcn_py
    bcn_rs = _doc('rust/crates/bao_cao_ngay/src/phu.rs')
    assert 'let t = chu_thon(cap_xa);' in bcn_rs and 'chia theo thôn dựa trên tờ bản đồ của thôn' not in bcn_rs
    assert 'c.cap_xa(&ng.dia_ban)' in _doc('rust/crates/banin/src/bao_cao_ngay.rs')
    assert '(thôn \\/ TDP|TDP|thôn)' in _doc('ui/web/src/components/tien_do/bao-cao-ngay.ts')
    # sheet LƯU Ý của báo cáo ngày ghi chữ thôn theo cấp ở cả hai bản + giao diện dịch cả ba dạng (#1677 refill0102f)
    assert 'note_group(notice_list, set_result, commune_level_name)' in bcn_py
    assert 'declared_locality_sentence("to", commune_level_name)' in bcn_py and 'Thửa ở tờ chưa gán thôn' not in bcn_py
    assert 'nhom_luu_y(tk, bo_qua, cau, cap_xa)' in bcn_rs and 'cau_khai_dia_ban_cap("to", cap_xa)' in bcn_rs
    assert 'Thửa ở tờ chưa gán thôn' not in bcn_rs and 'chu_thon_dau(cap_xa)' in bcn_rs
    assert 'dung_sheet_luu_y(&mut m, ngay, &sl.phan_khai, &sl.bo_qua, &cau, c.cap_xa(&ng.dia_ban))' in _doc('rust/crates/banin/src/bao_cao_ngay.rs')
    assert 'dung_sheet_luu_y(&mut m, ngay, &sl.phan_khai, &sl.bo_qua, &CAU, cap)' in _doc('rust/crates/may_chu/src/tuyen_ghi/bao_cao_ngay.rs')

    ngon = _doc('ui/web/src/ngon-ngu.ts')
    assert "'bdo.ca_xa'" not in ngon and "'td.bd_thon'" not in ngon
    assert "'bdo.thon_khong_to': '{thon} này" in ngon
    assert "'ocr4.cau_ddk': '{thon} có" in ngon

    ban_do = _doc('ui/web/src/pages/ban_do.vue')
    assert 'chuCaXa(capXa.value)' in ban_do and 'chuThon(capXa.value)' in ban_do

    assert 'chuThon(capXa)' in _doc('ui/web/src/components/may_tho/nhan-ocr4.ts')
    assert "v === 'Thôn' ? chuThon(capXa)" in _doc('ui/web/src/components/tien_do/nhan-tien-do.ts')
    assert "thon = 'thôn'" not in _doc('ui/web/src/api/trang-thai.ts')

    for p in ('trung_tam/routers/don_dkdd.py', 'trung_tam/routers/nhap_don.py', 'trung_tam/routers/nhap.py'):
        s = _doc(p)
        assert 'cap_dia_ban.hamlet' in s, p
        assert 'không có trong danh sách thôn' not in s, p

    for p in ('rust/crates/may_chu/src/tuyen_ghi/don.rs',
              'rust/crates/may_chu/src/tuyen_ghi/nhap_don_luu.rs',
              'rust/crates/may_chu/src/tuyen_ghi/nhap_don_may.rs'):
        s = _doc(p)
        assert 'loi::thon::chu_thon' in s, p
        assert 'không có trong danh sách thôn' not in s, p

    # bản đồ: thôn/TDP lạ + thửa thuộc thôn/TDP khác theo cấp ở cả hai bản, thẻ thửa + ô Bước 1 máy thợ không ghi cứng
    # "TDP"/"Tổ dân phố" (#1677 refill0102d)
    bd_py = _doc('trung_tam/ban_do.py')
    assert 'cap_dia_ban.first_hamlet(db)' in bd_py and 'other_hamlet_message(db' in bd_py
    assert 'Thửa thuộc TDP' not in bd_py and 'Thôn / TDP này không có' not in bd_py
    for p in ('rust/crates/may_chu/src/tuyen/ban_do.rs',
              'rust/crates/may_chu/src/tuyen_ghi/quy_chu.rs',
              'rust/crates/may_chu/src/tuyen_ghi/trang_thai_don.rs'):
        s = _doc(p)
        assert 'Thửa thuộc TDP' not in s and 'Thôn / TDP này không có' not in s, p
    assert 'cau_tdp_khac' in _doc('rust/crates/may_chu/src/tuyen_ghi/quy_chu.rs')
    assert 'chu_thon_dau(cap)' in _doc('rust/crates/may_chu/src/tuyen/ban_do.rs')
    the_thua = _doc('ui/web/src/components/chung/TheThua.vue')
    assert 'chuThonNho(capXaDangChon())' in the_thua and 'chuThon(capXaDangChon())' in the_thua
    assert 'tt.to_dan_pho' not in the_thua and 'tt.to_dan_pho' not in ngon
    assert "'tt.tdp_khac': 'Thửa thuộc {cap} {tdp}" in ngon
    assert 'chuThon(capXaDangChon())' in _doc('ui/web/src/components/may_tho/Buoc1TrungTam.vue')
    assert 'b1tt.to_dan_pho' not in ngon

    # thân việc báo cáo gom thiếu bảng rà soát: "bỏ {thôn/TDP} đó" theo cấp ở cả hai bản + giao diện dịch cả ba dạng
    # (#1677 refill0102e — tuyến bao-cao-gom đã theo cấp từ trước, thân việc nền còn ghi cứng "thôn")
    bo_chay_py = _doc('trung_tam/bo_chay.py')
    assert 'cap_dia_ban.hamlet(locality)' in bo_chay_py and 'bỏ thôn đó khỏi báo cáo gom' not in bo_chay_py
    bo_chay_rs = _doc('rust/crates/may_chu/src/viec_nen/bao_cao.rs')
    assert 'loi::thon::chu_thon(cap)' in bo_chay_rs and 'bỏ thôn đó khỏi báo cáo gom' not in bo_chay_rs
    assert '(thôn \\/ TDP|TDP|thôn)' in _doc('ui/web/src/components/may_tho/nhan-viec.ts')
    assert "'vmt.loi_phien_chua_bang': '{ten} chưa có bảng rà soát {bang} trên máy chủ — bỏ {thon} đó" in ngon
    from types import SimpleNamespace
    from trung_tam import bo_chay
    phien = [SimpleNamespace(id=1, ma='ocr_a', manifest={'x': 1}, tong_ket={'x': 1}),
             SimpleNamespace(id=2, ma='ocr_b', manifest={'x': 1}, tong_ket={'x': 1})]
    doc_bang_cu, bo_chay.RS.read_table = bo_chay.RS.read_table, lambda *a: []
    try:
        cau = []
        for xa_moi in ('Xã P', 'Phường P', 'Đặc khu P', 'P'):
            dia_ban = SimpleNamespace(ma='tinh_t/xa_p', cau_hinh={'dia_chi_2_cap': {'xa_moi': xa_moi}})
            try:
                bo_chay.sessions_table(None, phien, 'ra_soat.xlsx', dia_ban)
            except bo_chay.CannotRun as e:
                cau.append(str(e))
        assert cau == [f'Phiên ocr_a chưa có bảng rà soát ra_soat.xlsx trên máy chủ — bỏ {t} đó khỏi báo cáo gom.'
                       for t in ('thôn', 'TDP', 'thôn / TDP', 'thôn')]
    finally:
        bo_chay.RS.read_table = doc_bang_cu
