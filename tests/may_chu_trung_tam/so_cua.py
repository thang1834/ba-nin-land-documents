"""So cửa Rust (rust/crates/may_chu) với máy chủ Python: gọi cùng yêu cầu vào hai địa chỉ, so mã trả lời, header đáng kể và thân (JSON so
đúng kiểu số / chuỗi / null và thứ tự khóa — trùng từng byte khi bỏ khoảng trắng và cách viết số của JSONB). Chỉ in tuyến và chỗ lệch, không
in giá trị — dùng được với dữ liệu thật.

    python -X utf8 tests/may_chu_trung_tam/so_cua.py --python http://127.0.0.1:8601 --rust http://127.0.0.1:8600 --phien <file> [--lan 3]

<file>: chuỗi phiên đăng nhập, một dòng. Tự lấy địa bàn / việc / phiên / đơn… qua API rồi gọi mọi tuyến đã chuyển và các dạng tham số lạ.
Thoát 1 khi có chỗ lệch. Test dùng: test_cua_rust.py."""

import argparse
import json
import re
import sys
from pathlib import Path

import httpx

# header khác nhau vì mỗi bản tự viết JSON / tự ghi giờ, hoặc chỉ cửa mới có; mã yêu cầu mỗi bản tự sinh khi người gọi không gửi — so()
# kiểm riêng (_lech_ma)
HEADER_MA = 'x-request-id'
MA_HOP_LE = re.compile(r'[A-Za-z0-9._-]{1,64}')     # = trung_tam/quan_sat.VALID_REQUEST_ID
# x-banin-anh-don: cửa gắn khi tuyến nạp ảnh Nhập đơn chạy bản Rust (tuyen_ghi::HEADER_ANH_DON — cờ cho trang web), bản Python không có
# x-banin-tuyen: Python gắn mọi trả lời (quan_sat.GanMaYeuCau — "<METHOD> <tuyến>"), cửa Rust luôn gỡ vì là header nội bộ
# (may_chu::xu_ly) — hai bên không bao giờ giống nhau, không phải nội dung trả lời nên bỏ qua khi so.
BO_HEADER = {'date', 'server', 'content-length', 'connection', 'keep-alive', 'transfer-encoding', 'x-banin-cua', 'x-banin-anh-don',
             'x-banin-tuyen', HEADER_MA}
CUNG_HOST = {'Host': 'so-cua.test'}                  # Python ghi Host vào Location: hai bên phải nhận cùng một tên
KHOA_CO_THU_TU = {'thon_cu'}
LOAI_ID = ('phien_ocr', 'don', 'don_mo', 'tiep_nhan', 'tn_trang', 'theo_doi', 'nhat_ky', 'ra_soat_dong')
_BD = [f'?tim={t}' for t in ('g%E1%BB%91c', 'GOC+dau', '%25', '/', '_', '%20%20')]
# biến thể tham số của tuyến theo địa bàn — gọi ở địa bàn đầu; mỗi tuyến thêm một lần không tham số ở mọi địa bàn
THEO_DIA_BAN = {
    'lich-su': ['?loai=theo_doi&ma=1_1', '?loai=theo_doi&ma=1_1&tab=THEO+D%C3%95I', '?loai=theo_doi&ma=1_1&tab=x&truoc_id=999999', '?loai=quy_chu&ma=1_1',
                '?loai=don&ma=CHUACOGIAY_07519_1_1', '?loai=don&ma=x&don_id=1', '?loai=don&ma=', '?loai=khac&ma=1', '?ma=1', '?loai=don&ma=x&don_id=y'],
    'tien-do': [], 'tien-do/theo-thoi-gian': ['?ky=thang', '?ky=tuan&x=1', '?ky=x', '?ky=', '?ky=tuan&ky=thang'],
    'da-lam': [], 'ban-giao': [], 'quan-tri-ban-do/bo': [], 'quan-tri-ban-do/bo/file': ['?ma=cam_ly', '?ma=vu_xa', '?ma=khong', '?ma=', '?ma=' + 'x' * 61,
                                                                                  '?ma=a&ma=b'],
    'viec-ton': [], 'don-mo': [], 'don/chua-ky': [], 'tiep-nhan/bo-sung': [], 'tripod': [], 'cau-hinh-app': [],
    'nhap-don/doi-chieu-chu': ['?x=1'],
    'bao-cao-ngay/trang-thai': ['?x=1'], 'bao-cao-ngay/bao-cao': [],
    'nhap-don/mac-dinh': ['?thon=Alpha', '?thon=', '?thon=a&thon=b', '?thon=' + 'x' * 121],
    'so-theo-doi': [*_BD, '?gcn=%C4%90%C3%A3+n%E1%BB%99p', '?don=Ch%C6%B0a+n%E1%BB%99p&gcn=(t%E1%BA%A5t+c%E1%BA%A3)', '?gcn=x',
                    '?gcn=%C4%90%C3%A3+n%E1%BB%99p&don=%C4%90%C3%A3+n%E1%BB%99p&hoac=1', '?gcn=%C4%90%C3%A3+n%E1%BB%99p&don=%C4%90%C3%A3+n%E1%BB%99p', '?canh_bao=true',
                    '?gioi_han=2&bo_qua=1', '?gioi_han=0', '?gioi_han=501', '?bo_qua=-1', '?giam=true', '?sap=STT&giam=1', '?sap=Di%E1%BB%87n+t%C3%ADch',
                    '?sap=Di%E1%BB%87n+t%C3%ADch&giam=true&gioi_han=3', '?sap=Ki%E1%BB%83m+tra', '?sap=Th%C3%B4ng+tin+ch%E1%BB%A7&giam=true', '?sap=khong-co',
                    '?sap=S%E1%BB%91+t%E1%BB%9D+b%E1%BA%A3n+%C4%91%E1%BB%93&bo_qua=2&gioi_han=2&canh_bao=1', '?theo=thon', '?theo=thon_cu', '?theo=thon&thon=Zeta',
                    '?theo=thon&thon=Alpha&sap=STT&giam=1', '?theo=thon_cu&thon=Zulu', '?theo=thon_cu&thon=Ch%C6%B0a+g%C3%A1n+th%C3%B4n+c%C5%A9', '?theo=thon&thon=khong',
                    '?theo=thon&thon=Ch%C6%B0a+g%C3%A1n+th%C3%B4n&tab=H%E1%BB%92+S%C6%A0+OCR', '?thon=Zeta', '?theo=x', '?tab=x', '?tab=H%E1%BB%92+S%C6%A0+OCR',
                    '?sap=' + 'x' * 201],
    'tiep-nhan': ['?ngay=hom-nay', '?ngay=2026-11-03', '?ngay=2026-11-03&cua_toi=true', '?ngay=2026-11-03&nguoi=1', '?ngay=2026-11-03&nguoi=0', '?ngay=20261103', '?ngay=x',
                  '?ngay=2026-02-30', '?ngay=', '?ngay=2026-11-03&nguoi=x', '?nguoi=-1'],
    'tiep-nhan/tim': ['?tu=ab', '?tu=A+b+1', '?tu=%25', '?tu=_', '?tu=', '?tu=%20&nguoi=1', '?tu=' + 'x' * 61],
    'don': ['?ngay=2026-11-03', '?ngay=', '?ngay=2026-11-03&nguoi=1', '?ngay=2026-11-03&nguoi=0', '?ngay=2026-W45-2', '?ngay=hom-nay', '?nguoi=x'],
    'don/tim': ['?tu=chuaco', '?tu=%E1%BA%A4+b', '?tu=%25', '?tu=%5F', '?tu=%5C', '?tu=', '?tu=chuaco&nguoi=0', '?tu=' + 'x' * 61],  # % _ \\ là chữ thật (#1031)
    'tim': ['?q=ab', '?q=AA+1', '?q=1%2F1', '?q=nguy%E1%BB%85n', '?q=%25_', '?q=a', '?q=', '?q=' + 'x' * 101, '?q=a&q=bc'],
    # kiểm trùng xuyên trang (tuyen/kiem_trung.rs): không tham số / khóa sai → 422, cccd trong địa chỉ → 422, dạng lạ → Python
    'kiem-trung': ['?ma=AB+1', '?to_thua=1%2F1&ma=a1', '?ma=x&to_thua=t%E1%BB%9D+12+th%E1%BB%ADa+3&bo_qua_don=1&bo_qua_tn=2', '?cccd=1', '?cccd',
                   '?ma=%20', '?to_thua=abc', '?bo_qua_don=0', '?ma=a&ma=b', '?ma=' + 'x' * 101, '?ma=%C2%B2'],
    # Bước 5 "(cả xã)" và bàn giao lên Drive (tuyen/ban_giao.rs)
    'bao-cao-gom': ['?x=1'], 'ban-giao-drive': [],
    'ho-so-quet': ['?don_vi=Zeta', '?don_vi=Zeta&loai=ddk', '?don_vi=khong&loai=x', '?loai=ddk'],
    'tep': ['?tien_to=dau_vao/', '?tien_to=dau_vao/ban_do/a%25', '?tien_to=_'],
    'buoc-1/ngu-canh': ['?moi=dau_vao/excel/TDP%20Alpha_1.xlsx', '?moi=', '?moi=a%5Cb.xlsx', '?moi=' + 'x' * 601, '?moi=a&moi=b'],
    'ocr/tinh-trang': ['?don_vi=Zeta', '?don_vi=Zeta&loai=ddk', '?don_vi=Zeta&ghi_de=true&ke_ca_da_lam=1', '?don_vi=Zeta&ocr_lai=a,b',
                       '?don_vi=a/b', '?don_vi=Zeta&loai=x', '?don_vi=Zeta&ghi_de=x'],
}

# tuyến phát tệp (rust/crates/may_chu/src/tep/) không cần id: trang đầu, bản web, bản app, gói mã — test đủ ở test_cua_rust_tep.py
CAC_TUYEN_TEP = ['/', '/lam-viec', '/lam-viec/', '/lam-viec/ra_soat_ocr', '/lam-viec/assets/khong-co.js', '/api/v1/ban-app/windows-x86_64',
                 '/api/v1/ban-app/android-apk', '/api/v1/ban-app/windows-x86_64/bo-cai', '/api/v1/ban-app/android-apk/bo-cai', '/api/v1/goi-ma/BaNin',
                 '/api/v1/tho/ban-rust']


def cac_tuyen(dia_ban, viec, ids=None):
    """Đường dẫn + truy vấn của mọi tuyến đã chuyển, kèm dạng lạ mà cửa phải nhường Python. ids: {loại: [id]} của các bản ghi khác."""
    ids = {k: [*(ids or {}).get(k, ()), 0, 999999999] for k in LOAI_ID}
    ds = ['/api/v1/web/ban', '/api/v1/web/cau-hinh', '/api/v1/toi', '/api/v1/quan-tri/nguoi-dung', '/api/v1/quan-tri/thiet-bi',
          '/api/v1/quan-tri/thiet-bi?nguoi_dung_id=1', '/api/v1/quan-tri/thiet-bi?nguoi_dung_id=', '/api/v1/quan-tri/thiet-bi?nguoi_dung_id=x',
          '/api/v1/quan-tri/so-do',     # số đo theo tiến trình (so-do): hai bên đếm riêng nên chỉ so phần ổn định (so())
          '/api/v1/dia-ban', '/api/v1/dia-ban?x=1&x=2',
          '/api/v1/nhat-ky', '/api/v1/nhat-ky?gioi_han=3', '/api/v1/nhat-ky?gioi_han=0', '/api/v1/nhat-ky?gioi_han=501',
          '/api/v1/nhat-ky?doi_tuong=viec&gioi_han=500', '/api/v1/nhat-ky?doi_tuong=', '/api/v1/nhat-ky?doi_tuong=%C4%91%C6%A1n+k%C3%BD',
          '/api/v1/nhat-ky?tu_luc=2020-01-01&den_luc=2099-01-01T00:00:00%2B07:00&gioi_han=5', '/api/v1/nhat-ky?truoc_id=999999999&nguoi_dung_id=1',
          '/api/v1/nhat-ky?hanh_dong=sua&nguon=tay', '/api/v1/nhat-ky?hanh_dong=&nguon=khac', '/api/v1/nhat-ky?luot=khong-co', '/api/v1/nhat-ky?luot=',
          '/api/v1/nhat-ky?tim=', '/api/v1/nhat-ky?tim=hs1%23', '/api/v1/nhat-ky?tim=%25', '/api/v1/nhat-ky?tim=_', '/api/v1/nhat-ky?tim=V%E1%BA%A4I&gioi_han=9',
          '/api/v1/nhat-ky?tim=a&tim=b', '/api/v1/nhat-ky?tim=s%E1%BB%ADa', '/api/v1/nhat-ky?tim=GMAIL', '/api/v1/nhat-ky?tim=M%C3%A1y+th%E1%BB%A3',
          '/api/v1/nhat-ky?thiet_bi_id=1', '/api/v1/nhat-ky?thiet_bi_id=', '/api/v1/nhat-ky?thiet_bi_id=x', '/api/v1/nhat-ky?trang=1',
          '/api/v1/nhat-ky?trang=2&gioi_han=3', '/api/v1/nhat-ky?trang=999&gioi_han=500', '/api/v1/nhat-ky?trang=1&tim=a&thiet_bi_id=1&truoc_id=999999999',
          '/api/v1/nhat-ky?trang=0', '/api/v1/nhat-ky?trang=1000001', '/api/v1/nhat-ky?trang=x', '/api/v1/nhat-ky?trang=', '/api/v1/nhat-ky/loc']
    for i in [*dia_ban, 0, 999999999]:
        ds += [f'/api/v1/dia-ban/{i}/thon', f'/api/v1/dia-ban/{i}/phien-ocr', f'/api/v1/dia-ban/{i}/ban-giao/ho-so',
               f'/api/v1/dia-ban/{i}/ban-giao/ho-so?bao_cao=dot/a/b%C3%A1o%20c%C3%A1o.xlsx', f'/api/v1/dia-ban/{i}/ban-giao/ho-so?bao_cao=',
               f'/api/v1/dia-ban/{i}/viec', f'/api/v1/dia-ban/{i}/viec?gon=true&gioi_han=200', f'/api/v1/dia-ban/{i}/viec?trang_thai=xong',
               f'/api/v1/dia-ban/{i}/viec?trang_thai=&gioi_han=0&gon=0', f'/api/v1/dia-ban/{i}/viec?trang_thai=sai', f'/api/v1/dia-ban/{i}/viec?gon=yes',
               f'/api/v1/dia-ban/{i}/viec?gioi_han=-3', f'/api/v1/dia-ban/{i}/viec?gioi_han=1&gioi_han=2', f'/api/v1/dia-ban/{i}/viec?gioi_han=abc',
               f'/api/v1/dia-ban/{i}/viec-ton', f'/api/v1/dia-ban/{i}/vbdlis/cau-hinh']     # cấu hình VBDLIS (tuyen/dia_ban.rs, #1001)
    ds += [f'/api/v1/viec/{i}' for i in [*viec, 0, 999999999, 'nhan', '%31', '-1', '+1', '1.0', '99999999999999999999']]
    ds += cac_tuyen_ban_do(dia_ban)
    for n, i in enumerate([*dia_ban, 0, 999999999]):
        for duong, bien_the in THEO_DIA_BAN.items():
            ds += [f'/api/v1/dia-ban/{i}/{duong}{b}' for b in ['', *(bien_the if n == 0 else bien_the[:1])]]
    for i in ids['phien_ocr']:
        ds += [f'/api/v1/phien-ocr/{i}/{x}' for x in (
            'lich-su', 'lich-su?bang=ra_soat.xlsx', 'lich-su?ma_ho_so=m', 'lich-su?ma_dong=m%231&bang=ra_soat.xlsx', 'lich-su?truoc_id=999999999', 'lich-su?truoc_id=5',
            'lich-su?truoc_id=x', 'o-da-sua', 'o-da-sua?bang=', 'o-da-sua?bang=ra_soat.xlsx', 'dong-da-xoa', 'dong-da-xoa?bang=ra_soat.xlsx', 'dong-da-xoa?bang=khac', 'bao-cao',
            'ban-giao', 'ban-giao?bang=zz.xlsx', 'ban-giao?bang=ra_soat.xlsx', 'ban-giao?bang=a&bang=b', 'ban-giao?bang=%00',
            'ra-soat', 'ra-soat?bang=zz.xlsx', 'ra-soat?bang=kh%C3%B4ng', 'ra-soat?bang=ra_soat.xlsx&bang=zz.xlsx', 'ra-soat?bang=%00', 'so-nen',
            'so-nen?bang=zz.xlsx',
            'chia-gop', 'chia-gop?bang=', 'chia-gop?bang=ra_soat.xlsx', 'chia-gop?bang=zz.xlsx', 'chia-gop?bang=khong', 'chia-gop?bang=%00')]     # tổng quan chia/gộp (tuyen/chia_gop.rs, nhóm A1)
    ds += [f'/api/v1/don/{i}' for i in ids['don']] + [f'/api/v1/don-mo/{i}' for i in ids['don_mo']] + [f'/api/v1/so-theo-doi/{i}/ho-so' for i in ids['theo_doi']]
    ds += [f'/api/v1/dia-ban/{i}/lich-su?loai=don&ma=x&don_id={d}' for i in dia_ban[:1] for d in ids['don']]
    ds += [f'/api/v1/tiep-nhan/{i}{x}' for i in ids['tiep_nhan'] for x in ('', '/nguon-gt', '/lich-su')] + [f'/api/v1/nhat-ky/{i}/chi-tiet' for i in ids['nhat_ky']]
    ds += [f'/api/v1/ra-soat-dong/{i}/trang-anh' for i in ids['ra_soat_dong']]     # ảnh trang Rà soát (tuyen/ra_soat_anh.rs)
    # ảnh trang (tuyến tệp, tep/tiep_nhan.rs): bản Rust chỉ phát ảnh nguyên byte, còn lại nhường
    ds += [f'/api/v1/tiep-nhan/{i}/trang/{t}/anh{q}' for i in ids['tiep_nhan'][:3] for t in ids['tn_trang'][:4] for q in ('', '?nan=false', '?canh=400')]
    ds += [f'/api/v1/viec/{i}/nhat-ky-truc-tiep{x}' for i in [*viec, 0] for x in ('', '?sau=1', '?sau=99', '?sau=-1')]
    ds += ['/api/v1/quan-tri/may-tho', '/api/v1/may-tho/doi-ten', '/api/v1/quan-tri-dia-ban/tong-quan', '/api/v1/may-tho/cua-toi']
    ds += ['/api/v1/tien-do/tong-quan', '/api/v1/tien-do/tong-quan?x=1']
    ds += ['/api/v1/nhap/dia-ban' + x for x in ('?ma=bac_ninh/cam_ly', '?ma=%20ha_noi/c%20', '?ma=hue/da_cat', '?ma=khac/e', '?ma=khong', '', '?ma=a&ma=b')]
    ds += [f'/api/v1/nhap/dia-ban/{i}/ban-do/quy-chu-sua' for i in [*dia_ban, 0, 999999999]]
    # luồng sự kiện: chỉ dạng đóng ngay (mot_lan) — không có tu thì bắt đầu từ sự kiện mới nhất (thân rỗng), dạng lạ Python trả lời
    ds += ['/api/v1/su-kien' + x for x in ('?mot_lan=1', '?mot_lan=true&tu=999999999', '?tu=x&mot_lan=1', '?mot_lan=yes')]
    ds += [f'/api/v1/may-tho/cua-toi?{x}' for x in ('ten_may=may-a', 'ten_may=MAY-B&cung_may=true', 'ten_may=may-b', 'ten_may=may-c', 'ten_may=khong-co&cung_may=1', 'cung_may=x')]
    ds += ['/api/v1/quan-tri-dia-ban/quy-doi-to' + x for x in ('', '?dia_ban=bac_ninh/cam_ly', '?dia_ban=%20hue/d%20', '?dia_ban=ha_noi/c', '?dia_ban=khong')]
    # truy vấn chậm (tuyen/so_do.rs): theo tổng / theo trung bình; ngoài 1–50, xep lạ, tham số lặp → Python viết 422
    ds += ['/api/v1/quan-tri/truy-van-cham' + x for x in ('', '?gioi_han=3', '?gioi_han=1&xep=tb', '?gioi_han=0', '?gioi_han=51',
                                                        '?gioi_han=x', '?xep=tb', '?xep=x', '?gioi_han=2&gioi_han=3', '?xep=tong&xep=tb')]
    ds += ['/api/v1/quan-tri-dia-ban/to' + x for x in ('', '?dia_ban=bac_ninh/cam_ly', '?dia_ban=%20hue/d%20', '?dia_ban=ha_noi/c', '?dia_ban=khong',
                                                     '?dia_ban=hue/da_cat', '?dia_ban=a&dia_ban=b')]
    ds += ['/api/v1/quan-tri-dia-ban/thon-moi-xa', '/api/v1/hoi-dap/huong-dan', '/api/v1/hoi-dap/huong-dan?x=1']
    ds += ['/api/v1/hoi-dap/cau-hoi' + x for x in ('', '?tim=', '?tim=b%E1%BA%A3n+%C4%91%E1%BB%93', '?tim=BAN++DO', '?tim=%20%C4%90%E1%BB%92NG%20',
                                                 '?tim=khongcocaunao', '?tim=bo%CC%81', '?tim=%C3%9F', '?tim=' + 'x' * 200, '?tim=' + 'x' * 201,
                                                 '?tim=a&tim=b', '?tim=%25', '?tim=%00')]
    ds += ['/api/v1/dia-ban/x/thon', '/api/v1/toi/', '/api/v1/khong-co', '/api/v1/suc-khoe']
    return ds


def cac_tuyen_ban_do(dia_ban):
    """Tuyến đọc của trang Bản đồ (routers/ban_do.py): đủ ở địa bàn đầu (bộ, tờ 2 cấp, so sánh, TDP, lỗi 422 / 409), vài tuyến ở các địa
    bàn còn lại (không có bộ, một bộ, không có quyền, không có)."""
    tdp1, tdp2 = 'TDP%20M%E1%BB%99t', 'tdp%20%20hai'                    # 'TDP Một', 'tdp  hai' (chuan_tdp khớp 'TDP Hai')
    day = ['tong-quan', 'tong-quan?x=1', 'to?so_to=1', 'to?so_to=%201%20&bo_phu=sau_qh', 'to?so_to=1&bo_phu=cam_ly', 'to?so_to=1&bo_phu=%20',
           'to?so_to=1&bo_phu=khong', 'to?so_to=99', 'to?so_to=10&bo_phu=sau_qh', 'to?so_to=A1', 'to?so_to=2', 'to', 'to?so_to=' + '1' * 31,
           f'to?so_to=1&tdp={tdp1}', f'to?so_to=1&tdp={tdp2}', 'to?so_to=1&tdp=kh%C3%B4ng', 'to?so_to=1&cach=la', 'to?so_to=1&so_to=2',
           'to?so_to=130&cach=hai_cap', 'to?so_to=130&cach=hai_cap&bo_phu=vu_xa', 'to?so_to=131&cach=hai_cap', 'to?so_to=177&cach=hai_cap',
           'to?so_to=1&cach=hai_cap&bo_phu=sau_qh', 'to?so_to=1&cach=hai_cap&tdp=' + tdp1, 'to?so_to=A1&cach=hai_cap', 'to?so_to=2&cach=hai_cap',
           'nhieu-to?so_to=1,2,10', 'nhieu-to?so_to=1,2,10', f'nhieu-to?so_to=%201,,2%20&tdp={tdp2}', 'nhieu-to?so_to=1,99', 'nhieu-to?so_to=',
           'nhieu-to?so_to=' + ','.join(['1'] * 41), 'nhieu-to?so_to=1,130,131,177,A1,2&cach=hai_cap', 'nhieu-to?so_to=131&cach=hai_cap',
           'nhieu-to?so_to=1&cach=x', 'nhieu-to', 'can-quy-chu', 'can-quy-chu?cach=hai_cap', f'can-quy-chu?tdp={tdp1}', 'can-quy-chu?cach=la',
           'tim-chu?q=nguyen', 'tim-chu?q=', 'tim-chu?q=%20', 'tim-chu?q=%C4%90%E1%BB%93NG', 'tim-chu?q=ngoai%20tam', 'tim-chu?q=quy%20chu',
           'tim-chu', 'tim-chu?q=' + 'a' * 101, 'thua?so_to=1&ma=1_1', 'thua?so_to=1&ma=%201_2%20', f'thua?so_to=1&ma=1_2&tdp={tdp2}',
           f'thua?so_to=1&ma=1_7&tdp={tdp2}', 'thua?so_to=1&ma=1_8', 'thua?so_to=1&ma=1_99', 'thua?so_to=1&ma=', 'thua?so_to=2&ma=2_9',
           'thua?so_to=130&ma=130_1&cach=hai_cap', 'thua?so_to=177&ma=177_1&cach=hai_cap', 'thua?so_to=1&ma=1_3&cach=la', 'thua?so_to=1',
           'thua?so_to=99&ma=99_1', 'dien-thoai', 'dien-thoai?cach=', 'dien-thoai?cach=&bo=sau_qh', 'dien-thoai?cach=hai_cap',
           'dien-thoai?cach=hai_cap&bo=vu_xa', 'dien-thoai?bo=khong', 'dien-thoai?cach=la', 'dien-thoai/to?so_to=1,130,A1',
           'dien-thoai/to?so_to=1,2&cach=', 'dien-thoai/to?so_to=1&cach=&bo=sau_qh', 'dien-thoai/to?so_to=999', 'dien-thoai/to?so_to=131',
           'dien-thoai/to']
    it = ['tong-quan', 'to?so_to=1', 'to?so_to=3', 'nhieu-to?so_to=3', 'can-quy-chu', 'tim-chu?q=a', 'thua?so_to=3&ma=3_1',
          'dien-thoai', 'dien-thoai/to?so_to=3', 'dien-thoai?cach=hai_cap']
    ds = [f'/api/v1/dia-ban/{dia_ban[0]}/ban-do/{d}' for d in day] if dia_ban else []
    return ds + [f'/api/v1/dia-ban/{i}/ban-do/{d}' for i in [*dia_ban[1:], 999999999] for d in it]


def _chuan(v, khoa=None):
    """Giá trị JSON để so: kèm kiểu (1 khác 1.0 khác true), dict thường so không kể thứ tự."""
    if isinstance(v, dict):
        muc = [(k, _chuan(x, k)) for k, x in v.items()]
        return 'dict', tuple(muc if khoa in KHOA_CO_THU_TU else sorted(muc, key=lambda m: m[0]))
    if isinstance(v, list):
        return 'list', tuple(_chuan(x) for x in v)
    return type(v).__name__, v


def cho_lech(a, b, duong='$', khoa=None):
    if _chuan(a, khoa) == _chuan(b, khoa):
        return []
    if isinstance(a, dict) and isinstance(b, dict) and set(a) == set(b) and khoa not in KHOA_CO_THU_TU:
        return [x for k in a for x in cho_lech(a[k], b[k], f'{duong}.{k}', k)]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in cho_lech(p, q, f'{duong}[{i}]')]
    return [f'{duong} ({type(a).__name__} / {type(b).__name__})']


def _gan_giay(x, y):
    from datetime import datetime
    try:
        return abs((datetime.fromisoformat(x) - datetime.fromisoformat(y)).total_seconds()) <= 2
    except (TypeError, ValueError):
        return False


def _lech_ma(tl_py, tl_rs):
    """Header mã yêu cầu: mỗi bên đúng một header hợp lệ; người gọi gửi mã hợp lệ thì cả hai trả lại đúng mã đó."""
    ma = [t.headers.get_list(HEADER_MA) for t in (tl_py, tl_rs)]
    if any(len(m) != 1 or not MA_HOP_LE.fullmatch(m[0]) for m in ma):
        return [f'header {HEADER_MA}']
    gui = [t.request.headers.get(HEADER_MA) for t in (tl_py, tl_rs)]
    if gui[0] == gui[1] and gui[0] and MA_HOP_LE.fullmatch(gui[0]) and not ma[0][0] == ma[1][0] == gui[0]:
        return [f'header {HEADER_MA}']
    return []


def so(tl_py, tl_rs):
    """Chỗ lệch của hai trả lời httpx → danh sách câu ([] = trùng)."""
    lech = [f'mã {tl_py.status_code} / {tl_rs.status_code}'] if tl_py.status_code != tl_rs.status_code else []
    if tl_py.status_code == tl_rs.status_code == 500 and 'x-banin-cua' not in tl_rs.headers:
        return []                                    # lỗi không lường trước của Python, cửa chuyển nguyên: mã lỗi ngẫu nhiên mỗi lần
    h = [{k: v for k, v in t.headers.multi_items() if k not in BO_HEADER} for t in (tl_py, tl_rs)]
    lech += [f'header {k}' for k in sorted(set(h[0]) | set(h[1])) if h[0].get(k) != h[1].get(k)] + _lech_ma(tl_py, tl_rs)
    try:
        a, b = json.loads(tl_py.content), json.loads(tl_rs.content)
    except ValueError:
        return lech + (['thân'] if tl_py.content != tl_rs.content else [])
    if '/cau-hinh-app' in str(tl_py.request.url) and isinstance(a, dict) and isinstance(b, dict) and _gan_giay(a.get('tao_luc'), b.get('tao_luc')):
        b = {**b, 'tao_luc': a['tao_luc']}           # giờ tạo của mỗi bản: lệch nhau dưới 2 giây là cùng một lúc
    # Chỉ khi trả lời thành công mới có 6 khóa; lỗi (403/401) có thân lỗi như mọi tuyến khác — để so như thường ở dưới.
    if ('/quan-tri/so-do' in str(tl_py.request.url) and isinstance(a, dict) and isinstance(b, dict)
            and tl_py.status_code == tl_rs.status_code == 200):
        # số đo theo tiến trình: giờ khởi động, số đếm theo tuyến, bể kết nối / cổng của mỗi bản khác nhau — chỉ so hình dạng.
        # viec đếm từ CSDL chung nhưng là số sống: luồng nền của hai máy chủ thử (xử lý việc, hết hạn thuê) đổi trạng thái
        # việc giữa hai lần gọi py/rs là hai số lệch nhau — flake dau_vao_la[admin] Kiểm #679. Chỉ kiểm hình dạng của
        # viec (đủ khóa, số nguyên không âm) như các số đo tiến trình khác; tuyến viec/viec-ton riêng vẫn so đủ nội dung.
        if set(a) != {'tien_trinh', 'yeu_cau', 'tuyen', 'be_ket_noi', 'cong', 'viec'} or set(b) != set(a):
            return lech + ['so-do: thiếu khóa']
        def _dang_viec(v):
            return (isinstance(v, dict) and set(v) == {'cho', 'cho_lau_nhat_phut', 'dang_lam', 'qua_han_thue'}
                    and all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in v.values()))
        if not (_dang_viec(a['viec']) and _dang_viec(b['viec'])):
            return lech + ['so-do: viec sai dạng']
        if not (isinstance(a['tien_trinh'].get('tu_luc'), str) and isinstance(a['tien_trinh'].get('giay_chay'), (int, float))
                and isinstance(a['yeu_cau'].get('tong'), int) and isinstance(a['tuyen'], list)
                and all(set(d) == {'tuyen', 'so', 'loi_5xx', 'cham', 'tb_ms', 'lon_nhat_ms'} for d in a['tuyen'])
                and all(set(d) == {'tuyen', 'so', 'loi_5xx', 'cham', 'tb_ms', 'lon_nhat_ms'} for d in b['tuyen'])):
            return lech + ['so-do: sai dạng']
        return lech
    lech += cho_lech(a, b)
    # 426 và ket_qua rút gọn của việc: cùng nội dung, thứ tự khóa do mỗi bản tự xếp
    if not lech and tl_py.status_code != 426 and 'gon=' not in str(tl_py.request.url) and json.dumps(a) != json.dumps(b):
        lech.append('thứ tự khóa')
    return lech


def _lay_id(py, dia_ban, moi_loai=5):
    """Vài id mỗi loại bản ghi, lấy qua API của bản Python."""
    ids = {k: [] for k in LOAI_ID}
    ids['nhat_ky'] = [x['id'] for x in py.get(f'/api/v1/nhat-ky?gioi_han={moi_loai}').json()] if dia_ban else []
    for i in dia_ban:
        for k, d, khoa in (('phien_ocr', 'phien-ocr', None), ('theo_doi', f'so-theo-doi?gioi_han={moi_loai}', 'dong'), ('tiep_nhan', 'tiep-nhan', 'ho_so'),
                           ('don', 'don', 'ds')):
            v = py.get(f'/api/v1/dia-ban/{i}/{d}').json()
            ids[k] += [x['id'] for x in (v[khoa] if khoa else v)[:moi_loai]]
            if k == 'tiep_nhan':
                ids['tn_trang'] += [t['id'] for x in v[khoa][:moi_loai] for t in x['trang'][:2]]
    return ids


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--python', required=True)
    p.add_argument('--rust', required=True)
    p.add_argument('--phien', required=True, help='file chứa chuỗi phiên')
    p.add_argument('--lan', type=int, default=1)
    a = p.parse_args(argv)
    dau = {**CUNG_HOST, 'Authorization': 'Bearer ' + Path(a.phien).read_text('utf-8').strip()}
    hong = n = cua = 0
    with httpx.Client(base_url=a.python, headers=dau, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as py, httpx.Client(base_url=a.rust, headers=dau, timeout=60, limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=1.0)) as rs:
        db = [x['id'] for x in py.get('/api/v1/dia-ban').raise_for_status().json()]
        viec = [v['id'] for i in db for v in py.get(f'/api/v1/dia-ban/{i}/viec?gon=true&gioi_han=20').json()]
        ids = _lay_id(py, db)
        for _ in range(a.lan):
            for d in [*cac_tuyen(db, viec, ids), *CAC_TUYEN_TEP]:
                x, y = py.get(d), rs.get(d)
                n += 1
                cua += y.headers.get('x-banin-cua') == 'rust'
                if lech := so(x, y):
                    hong += 1
                    print(d.partition('?')[0], '·', ', '.join(lech[:8]))
    print(f'{n} yêu cầu, {cua} do bản Rust trả lời, {hong} lệch')
    return 1 if hong else 0


if __name__ == '__main__':
    sys.exit(main())
