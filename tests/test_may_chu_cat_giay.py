"""Cắt theo tờ giấy cho trang GCN chụp từ điện thoại (scripts/may_chu/paper_cut.py) và nơi gọi ở kho_tam.add_page — ảnh dựng bằng
numpy: tờ giấy trắng có chữ trên nền tối, chụp nghiêng (phối cảnh)."""

import io
from datetime import datetime

import numpy as np
import pytest
from PIL import Image

cv2 = pytest.importorskip('cv2')

import config
from may_chu import cat_giay as CG
from may_chu import kho_tam

LUC = datetime(2026, 11, 9, 8, 12, 3)
TB = {'id': 'tb1a2b3c', 'ten': 'Điện thoại Thắng'}


def _to_giay(rong=840, cao=1190, mau=(228, 232, 236)):
    """Tờ giấy (BGR) có dòng chữ đen và con dấu đỏ."""
    rng = np.random.default_rng(1)
    g = np.full((cao, rong, 3), mau, np.uint8)
    for y in range(120, cao - 120, 46):
        x = 90
        while x < rong - 160:
            dai = int(rng.integers(30, 110))
            cv2.rectangle(g, (x, y), (x + dai, y + 14), (40, 40, 40), -1)
            x += dai + 18
    cv2.circle(g, (rong - 220, cao - 260), 90, (40, 40, 200), 8)
    return g


def _anh(goc_list, nen=(60, 62, 58), size=(1875, 2500), giay=None):
    """Nền tối (có nhiễu) + mỗi tứ giác trong goc_list một tờ giấy nắn vào đó → bytes JPEG."""
    rng = np.random.default_rng(2)
    W, H = size
    img = np.clip(np.full((H, W, 3), nen, np.int16) + rng.integers(-6, 7, (H, W, 3)), 0, 255).astype(np.uint8)
    for goc in goc_list:
        g = _to_giay() if giay is None else giay
        h, w = g.shape[:2]
        M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(goc))
        phu = cv2.warpPerspective(g, M, (W, H))
        mat_na = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, (W, H)) > 127
        img[mat_na] = phu[mat_na]
    ok, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return buf.tobytes()


NGHIENG = [[330, 420], [1560, 360], [1650, 2150], [250, 2080]]       # tờ giấy chụp nghiêng, cách mép khung


def test_cat_to_giay_nghieng_phoi_canh():
    kq = CG.paper_cut(_anh([NGHIENG]))
    assert kq['ok'] and kq['ly_do'] == ''
    im = np.asarray(Image.open(io.BytesIO(kq['anh'])).convert('L'), dtype=np.float32)
    assert im.shape == (kq['cao'], kq['rong'])
    assert 1700 <= kq['cao'] <= 1900 and 1250 <= kq['rong'] <= 1450          # cỡ theo cạnh dài nhất mỗi chiều, nới 1,5 %
    # giữa ảnh là giấy (sáng), không còn mảng nền tối lớn; viền nới chỉ vài chục điểm ảnh
    assert im[100:-100, 100:-100].mean() > 170
    to = cv2.cvtColor(_to_giay(), cv2.COLOR_BGR2GRAY)
    assert abs((im[60:-60, 60:-60] < 90).mean() - (to < 90).mean()) < 0.03   # phần tối chỉ là chữ của tờ giấy, không còn nền
    # cùng ảnh vào → cùng byte ra
    assert CG.paper_cut(_anh([NGHIENG]))['anh'] == kq['anh']


def test_bo_khi_hai_to_giay_tuong_duong():
    kq = CG.paper_cut(_anh([[[150, 300], [880, 300], [880, 1350], [150, 1350]],
                           [[1000, 900], [1720, 900], [1720, 1950], [1000, 1950]]]))
    assert not kq['ok'] and kq['ly_do'] == CG.REASON['hai_vat'] and kq['rong'] == 0


@pytest.mark.parametrize('nen', [(246, 246, 246), (60, 62, 58), (90, 120, 150)])
def test_gcn_mo_doi_khong_cat_mot_trang(nen):
    """GCN cũ mở đôi (trang chữ trắng + bìa đỏ): trên nền sáng chỉ bìa đỏ tách khỏi nền, trên nền tối chỉ trang trắng sáng hơn ngưỡng
    Otsu — không được cắt mỗi một trang (mất trang kia); hoặc cắt cả hai trang, hoặc giữ nguyên."""
    do = np.full((1190, 840, 3), (40, 30, 200), np.uint8)
    cv2.circle(do, (420, 400), 150, (40, 200, 230), 12)
    cv2.putText(do, 'GIAY CHUNG NHAN', (150, 700), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (40, 200, 230), 4)
    kq = CG.paper_cut(_anh([[[200, 500], [2300, 450], [2350, 1900], [150, 1950]]], nen=nen, size=(2500, 2400),
                          giay=np.concatenate([_to_giay(), do], 1)))
    assert not kq['ok'] or kq['rong'] > 1900


def test_bo_khi_to_giay_cham_mep_khung():
    jpeg = _anh([[[0, 300], [1600, 300], [1600, 2300], [0, 2300]]])
    kq = CG.paper_cut(jpeg)
    assert not kq['ok'] and kq['ly_do'] == CG.REASON['cham_mep'] and kq['anh'] == jpeg


def test_bo_khi_khong_co_giay_hoac_mep_khong_ro():
    rng = np.random.default_rng(3)
    trong = np.clip(rng.normal(120, 5, (800, 600, 3)), 0, 255).astype(np.uint8)
    kq = CG.paper_cut(cv2.imencode('.jpg', trong)[1].tobytes())
    assert not kq['ok'] and kq['ly_do'] in (CG.REASON['khong_thay'], CG.REASON['cham_mep'])
    # tờ giấy gần cùng màu nền (mặt bàn trắng): mặt nạ khác màu nền chỉ thấy khối chữ — hai cạnh bên của khối không phải mép thật
    # (dưới NGUONG_MEP_CANH) → giữ nguyên, không cắt lẹm lề giấy
    nho = cv2.resize(cv2.imdecode(np.frombuffer(_anh([NGHIENG], nen=(214, 218, 222)), np.uint8), cv2.IMREAD_COLOR), (750, 1000))
    lab = cv2.cvtColor(cv2.GaussianBlur(nho, (0, 0), 2), cv2.COLOR_BGR2LAB).astype('float32')
    kc = CG.CARD._kc_background(nho)
    assert CG._review(list(CG._face_na(nho, kc))[1], lab, np.zeros(lab.shape[:2], bool), kc) == (None, 'mep_mo')
    kq = CG.paper_cut(_anh([NGHIENG], nen=(214, 218, 222)))
    assert not kq['ok'] and kq['ly_do'] in (CG.REASON['mep_mo'], CG.REASON['khong_thay'], CG.REASON['cham_mep'])
    assert CG.paper_cut(b'khong phai anh')['ly_do'] == CG.REASON['khong_doc']


def test_cat_trang_theo_config_va_loai(monkeypatch):
    jpeg = _anh([NGHIENG])
    monkeypatch.setattr(config, 'SERVER_PAPER_CUT', False)
    assert CG.cut_page(jpeg, 'GCN', 1875, 2500) == (jpeg, 1875, 2500, None)
    monkeypatch.setattr(config, 'SERVER_PAPER_CUT', True)
    assert CG.cut_page(jpeg, 'GT', 1875, 2500) == (jpeg, 1875, 2500, None)       # GT (thẻ nhỏ) để nguyên
    ra, w, h, cat = CG.cut_page(jpeg, 'gcn', 1875, 2500)
    assert cat == {'ok': True, 'ly_do': ''} and ra != jpeg and (w, h) != (1875, 2500)
    assert CG.name_root('GCN 12.jpg') == 'GCN 12.goc.jpg'


# ---------------------------------------------------------------- kho_tam.add_page
@pytest.fixture
def kho(dia_ban_tam):
    dia_ban_tam.save_villages(['An Đức'])
    return kho_tam.TempStore(dia_ban_tam.INTAKE_DIR)


def test_kho_tam_giu_anh_goc_canh_anh_da_cat(kho, monkeypatch):
    monkeypatch.setattr(config, 'SERVER_PAPER_CUT', True)
    jpeg = _anh([NGHIENG])
    hid = kho.create_dossier('An Đức', TB, 't/p', time=LUC)['id']
    t1, _, _ = kho.add_page(hid, 'GCN', jpeg, 1875, 2500, 'op-1', time=LUC)
    t2, _, _ = kho.add_page(hid, 'GCN', jpeg, 1875, 2500, 'op-2', time=LUC)
    tgt, hs, _ = kho.add_page(hid, 'GT', jpeg, 1875, 2500, 'op-3', time=LUC)
    d = kho.folder(hid)
    assert t1['cat'] == {'ok': True, 'ly_do': ''} and (t1['rong'], t1['cao']) != (1875, 2500)
    assert (d / 'GCN 1.goc.jpg').read_bytes() == jpeg and (d / 'GCN 1.jpg').read_bytes() != jpeg
    assert 'cat' not in tgt and not (d / 'GT 1.goc.jpg').exists() and (d / 'GT 1.jpg').read_bytes() == jpeg
    assert Image.open(d / 'GCN 1.jpg').size == (t1['rong'], t1['cao'])
    # bỏ trang 1: ảnh gốc của nó vào _xoa, trang 2 đánh lại thành 1 kéo theo ảnh gốc
    hs = kho.delete_page(hid, t1['id'])
    assert (d / '_xoa' / f'GCN 1_{t1["id"]}.goc.jpg').exists()
    assert sorted(p.name for p in d.glob('GCN*')) == ['GCN 1.goc.jpg', 'GCN 1.jpg']
    # chụp lại bằng ảnh không cắt được: ảnh gốc cũ vào _xoa, không còn file .goc
    trong = cv2.imencode('.jpg', np.full((800, 600, 3), 120, np.uint8))[1].tobytes()
    t3, hs, _ = kho.add_page(hid, 'GCN', trong, 600, 800, 'op-4', replace=t2['id'], time=LUC)
    assert t3['cat']['ok'] is False and t3['cat']['ly_do'] and (d / 'GCN 1.jpg').read_bytes() == trong
    assert not (d / 'GCN 1.goc.jpg').exists() and (d / '_xoa' / f'GCN 1_{t2["id"]}.goc.jpg').exists()


def test_kho_tam_tat_mac_dinh_khong_cat(kho):
    assert config.SERVER_PAPER_CUT is False
    jpeg = _anh([NGHIENG])
    hid = kho.create_dossier('An Đức', TB, 't/p', time=LUC)['id']
    t, _, _ = kho.add_page(hid, 'GCN', jpeg, 1875, 2500, 'op-1', time=LUC)
    assert 'cat' not in t and (kho.folder(hid) / 'GCN 1.jpg').read_bytes() == jpeg
    assert not (kho.folder(hid) / 'GCN 1.goc.jpg').exists()


# ---------------------------------------------------------------- máy chủ trung tâm tự dò 4 góc khi nhận trang (19/11/2026)
def _gan(goc, that, size, sai=0.03):
    """Mỗi góc 0–1 cách góc thật (điểm ảnh, cỡ ảnh `size`) dưới `sai` (phần cạnh ảnh)."""
    W, H = size
    return all(abs(g[0] - x / (W - 1)) < sai and abs(g[1] - y / (H - 1)) < sai for g, (x, y) in zip(goc, that))


def test_goc_tu_do_gcn_to_giay_nghieng():
    goc = CG.root_from_measure(_anh([NGHIENG]), 'GCN')
    assert goc is not None and _gan(goc, NGHIENG, (1875, 2500))
    tam = np.mean(NGHIENG, 0) / [1874, 2499]
    assert all(abs(g[0] - tam[0]) > abs(x / 1874 - tam[0]) for g, (x, _) in zip(goc, NGHIENG))      # nới ra ngoài cho khỏi lẹm chữ


def test_goc_tu_do_bo_anh_da_cat_va_anh_khong_co_giay():
    ok, buf = cv2.imencode('.jpg', _to_giay(), [cv2.IMWRITE_JPEG_QUALITY, 92])          # app đã cắt theo giấy: tờ giấy kín khung
    assert CG.root_from_measure(buf.tobytes(), 'GCN') is None
    assert CG.root_from_measure(_anh([]), 'GCN') is None
    assert CG.root_from_measure(b'khong phai anh', 'GCN') is None


def test_goc_tu_do_to_giay_kin_be_cao_anh():
    """Cuốn GCN mở đôi kín bề cao ảnh (chạm mép trên, dưới), hai bên còn nền — ảnh thật 19/11/2026: vẫn đặt góc, cạnh trên / dưới theo
    mép khung; chạm ba mép thì không."""
    goc = CG.root_from_measure(_anh([[[420, -40], [1480, -20], [1530, 2540], [360, 2530]]]), 'GCN')
    assert goc is not None
    assert all(g[1] < 0.01 for g in goc[:2]) and all(g[1] > 0.99 for g in goc[2:])
    assert 0.16 < goc[0][0] < 0.23 and 0.78 < goc[1][0] < 0.83
    assert CG.root_from_measure(_anh([[[-40, -40], [1480, -20], [1530, 2540], [-40, 2530]]]), 'GCN') is None


@pytest.mark.parametrize('nen', [(246, 246, 246), (60, 62, 58), (90, 120, 150)])
def test_goc_tu_do_gcn_mo_doi_khong_lay_mot_trang(nen):
    """Như test_gcn_mo_doi_khong_cat_mot_trang, cho goc_tu_do (nới chạm mép / phép ngoài khung theo màu giấy, đỏ bìa)."""
    do = np.full((1190, 840, 3), (40, 30, 200), np.uint8)
    cv2.circle(do, (420, 400), 150, (40, 200, 230), 12)
    goc = CG.root_from_measure(_anh([[[200, 500], [2300, 450], [2350, 1900], [150, 1950]]], nen=nen, size=(2500, 2400),
                           giay=np.concatenate([_to_giay(), do], 1)), 'GCN')
    assert goc is None or goc[1][0] - goc[0][0] > 0.75


SO = [[300, 360], [1580, 330], [1640, 2120], [260, 2170]]           # cuốn sổ mở đôi chụp hơi nghiêng
CO = (1875, 2500)


def _so_mo_doi(bia_do=False):
    """Cuốn GCN mở đôi 840 × 1190 (tỉ lệ ~1,41): trang trên chữ, trang dưới chữ hoặc bìa đỏ."""
    tren = cv2.resize(_to_giay(), (840, 595))
    if bia_do:
        duoi = np.full((595, 840, 3), (40, 30, 200), np.uint8)
        cv2.circle(duoi, (420, 300), 120, (40, 200, 230), 10)
    else:
        duoi = cv2.resize(_to_giay(), (840, 595))
    return np.concatenate([tren, duoi], 0)


def _dan(anh, giay, goc):
    """Nắn `giay` vào tứ giác `goc` trên `anh` (vẽ đè)."""
    h, w = giay.shape[:2]
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(goc))
    m = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, CO) > 127
    anh[m] = cv2.warpPerspective(giay, M, CO)[m]
    return anh


def _ban_phim():
    """Nền bàn phím laptop: tối, lưới phím xám đậm."""
    W, H = CO
    nen = np.full((H, W, 3), (28, 28, 30), np.uint8)
    for y in range(80, H - 80, 150):
        for x in range(60, W - 60, 150):
            cv2.rectangle(nen, (x, y), (x + 120, y + 120), (52, 52, 55), -1)
    return nen


def _jpg(anh):
    return cv2.imencode('.jpg', anh, [cv2.IMWRITE_JPEG_QUALITY, 92])[1].tobytes()


def test_goc_tu_do_giay_khac_dinh_goc_so():
    """Ảnh thật 20/11/2026: tờ giấy viết tay nằm sát góc dưới phải cuốn sổ, ra tận góc khung ảnh — cách cũ gộp hai tờ thành một khối,
    một góc khung ra tận góc ảnh rồi bỏ. Nay khung vẫn đúng cuốn sổ."""
    viet = np.full((900, 700, 3), (225, 228, 230), np.uint8)
    for y in range(60, 860, 40):
        cv2.line(viet, (40, y), (660, y), (90, 70, 60), 3)
    anh = cv2.imdecode(np.frombuffer(_anh([]), np.uint8), cv2.IMREAD_COLOR)
    anh = _dan(_dan(anh, viet, [[1400, 1900], [1875, 1880], [1875, 2500], [1420, 2500]]), _so_mo_doi(), SO)
    goc = CG.root_from_measure(_jpg(anh), 'GCN')
    assert goc is not None and _gan(goc, SO, CO)


@pytest.mark.parametrize('nen', [(60, 62, 58), (35, 45, 70)])
def test_goc_tu_do_so_bia_do_lay_ca_cuon(nen):
    """GCN cũ mở đôi: trang trắng + bìa đỏ (ảnh thật 20/11/2026 — cách cũ chỉ bắt nửa trang trắng rồi bỏ): khung cả cuốn."""
    goc = CG.root_from_measure(_anh([SO], nen=nen, giay=_so_mo_doi(bia_do=True)), 'GCN')
    assert goc is not None and _gan(goc, SO, CO)


def test_goc_tu_do_so_tren_ban_phim_laptop():
    """Người dùng 20/11/2026: hay đặt GCN lên laptop rồi chụp — nền tối có lưới phím, mép thân máy sáng hơn. Chỉ có bàn phím (không
    giấy): không đặt góc."""
    anh = _ban_phim()
    cv2.rectangle(anh, (0, 0), (CO[0] - 1, 40), (90, 90, 95), -1)
    goc = CG.root_from_measure(_jpg(_dan(anh, _so_mo_doi(), SO)), 'GCN')
    assert goc is not None and _gan(goc, SO, CO)
    assert CG.root_from_measure(_jpg(_ban_phim()), 'GCN') is None


def test_goc_tu_do_to_giay_bi_bong_dien_thoai(monkeypatch):
    """Ảnh thật 21/11/2026 (tờ A4 trên bàn gỗ tối, S22): bóng điện thoại đè cả góc trên trái tờ giấy — phần giấy trong bóng tối hơn
    ngưỡng _is_paper (L ~ 0,64 × phân vị 95, ngả vàng), cạnh trái / trên mất điểm, cách cũ không đặt góc. Nay vẫn ra cả tờ."""
    anh = cv2.imdecode(np.frombuffer(_anh([NGHIENG], nen=(22, 26, 30)), np.uint8), cv2.IMREAD_COLOR)
    bong = np.zeros(anh.shape[:2], np.uint8)
    cv2.fillPoly(bong, [np.int32([[0, 0], [1300, 0], [700, 1500], [0, 1700]])], 255)
    bong = cv2.GaussianBlur(bong, (0, 0), 25).astype(np.float32)[..., None] / 255
    anh = np.clip(anh * (1 - bong * np.float32([0.5, 0.4, 0.35])), 0, 255).astype(np.uint8)    # tối đi, ngả vàng (BGR)
    goc = CG.root_from_measure(_jpg(anh), 'GCN')
    assert goc is not None and _gan(goc, NGHIENG, CO)
    monkeypatch.setattr(CG, 'GCN_SHADOW_DIFF', 1e9)                                             # tắt phần giấy trong bóng: như cũ
    assert CG.root_from_measure(_jpg(anh), 'GCN') is None


def test_goc_tu_do_gt_the_tren_nen_va_anh_the_da_cat():
    from tests.test_cccd_don import _chup, _the_ve
    jpg, that = _chup(_the_ve('sau'), nghieng=(10, -8, 7))
    goc = CG.root_from_measure(jpg, 'GT')
    assert goc is not None and _gan(goc, that, (1500, 2000), 0.015)
    ok, buf = cv2.imencode('.jpg', _the_ve('sau'), [cv2.IMWRITE_JPEG_QUALITY, 92])       # app đã cắt thẻ 1012 × 638
    assert CG.root_from_measure(buf.tobytes(), 'GT') is None


def _trang_camscanner(mat='truoc', doc=False, rong=1250, cao=884, le=12, dai=110):
    """Trang PDF CamScanner (nhập từ Drive 18–20/11/2026): thẻ đã cắt, kéo giãn kín bề ngang trang có lề trắng mỏng, dưới là dải trắng
    có dòng chữ nhỏ "Được quét bằng CamScanner"; doc: trang dọc (thẻ nằm dọc). → (bytes JPEG, 4 góc thẻ tl, tr, br, bl theo điểm ảnh)."""
    from tests.test_cccd_don import _the_ve
    the = np.clip(_the_ve(mat) * np.float32([0.85, 0.9, 0.75]), 0, 255).astype(np.uint8)       # nền thẻ xanh nhạt (không trắng)
    trang = np.full((cao, rong, 3), 252, np.uint8)
    trang[le:cao - dai, le:rong - le] = cv2.resize(the, (rong - 2 * le, cao - dai - le), interpolation=cv2.INTER_AREA)
    cv2.putText(trang, 'Duoc quet bang CamScanner', (rong - 230, cao - 40), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (90, 90, 90), 1)
    goc = [[le, le], [rong - le, le], [rong - le, cao - dai], [le, cao - dai]]
    if doc:
        trang = cv2.rotate(trang, cv2.ROTATE_90_CLOCKWISE)
        goc = [[cao - 1 - y, x] for x, y in goc]
        goc = goc[3:] + goc[:3]                                     # vẫn bắt đầu từ góc trên trái
        rong, cao = cao, rong
    return _jpg(trang), goc, (rong, cao)


@pytest.mark.parametrize('doc', [False, True])
def test_goc_tu_do_gt_trang_camscanner_lay_ca_the(doc):
    """Ảnh thật 21/11/2026 (S 086461): trang GT CamScanner tỉ lệ 1,41 (thẻ kéo giãn + dải trắng) không ra tỉ lệ thẻ nên máy chủ dò thẻ
    bằng find_card — bắt nhầm khung quanh ảnh chân dung, cắt mất nửa thẻ. Nay góc là phần trong lề trắng: cả tấm thẻ."""
    jpg, that, co = _trang_camscanner(doc=doc)
    goc = CG.root_from_measure(jpg, 'GT')
    assert goc is not None
    x0, y0, x1, y1 = (min(g[0] for g in goc), min(g[1] for g in goc), max(g[0] for g in goc), max(g[1] for g in goc))
    tx0, ty0, tx1, ty1 = (min(x for x, _ in that) / (co[0] - 1), min(y for _, y in that) / (co[1] - 1),
                          max(x for x, _ in that) / (co[0] - 1), max(y for _, y in that) / (co[1] - 1))
    assert x0 <= tx0 + 0.01 and y0 <= ty0 + 0.01 and x1 >= tx1 - 0.01 and y1 >= ty1 - 0.01       # đủ cả tấm thẻ
    assert (x1 - x0) * (y1 - y0) <= (tx1 - tx0) * (ty1 - ty0) * 1.15                               # dư lắm là dải chữ CamScanner


def test_the_kin_khung_bo_qua_anh_khong_phai_trang_quet():
    """Ảnh chụp nguyên khung trên nền tối (không lề trắng), thẻ nhỏ giữa tờ giấy trắng: không phải thẻ kín khung — để find_card dò như cũ."""
    from tests.test_cccd_don import _chup, _the_ve
    jpg, _ = _chup(_the_ve('sau'), nghieng=(10, -8, 7))
    assert CG._card_kin_frame(CG.CARD._explain(jpg)) is None
    jpg, _ = _chup(_the_ve('sau'), nen=(245, 245, 245), nghieng=(0, 0, 0), van=False)
    assert CG._card_kin_frame(CG.CARD._explain(jpg)) is None
