"""Rà soát C5a (hunter T7, Drive giả) — tạo-đua khi chỉ mục tìm kiếm của Drive cập nhật KHÔNG đều: kết quả liệt kê của một máy có
thư mục máy kia vừa tạo nhưng chưa có thư mục của chính mình (Drive nhất quán dần, mỗi lời gọi có thể rơi vào bản chỉ mục khác).

- T7-901 (đỏ): Kho._tao_thu_muc_dua (scripts/kho/kho.py:205-213) chỉ tính thư mục của mình khi kết quả liệt kê RỖNG
  (`... or [moi]`). Thấy mỗi thư mục của máy kia thì coi máy kia thắng dù thư mục của mình tạo sớm hơn, bỏ thư mục của mình vào
  thùng rác; máy kia liệt kê ngay sau đó thấy cả hai, chọn đúng bản sớm nhất (của mình) và bỏ bản của nó → CẢ HAI thư mục vào
  thùng rác, mỗi máy tiếp tục ghi vào một thư mục đã ở thùng rác.
- Control (xanh): khoa.gianh_khoa cùng thứ tự xen kẽ — luôn thêm khóa của mình khi chỉ mục chưa có (khoa.py:84-85) → đúng một
  bên thắng. trang_thai.mo (trang_thai.py:42-43) và dieu_phoi.ghi_dau (dieu_phoi.py:151-152) cũng có dòng thêm bản của mình này.

Thứ tự xen kẽ dựng bằng threading.Event + móc ngu/files_list (không sleep làm bằng chứng; CHO chỉ chống treo).
"""

import threading

from kho import khoa
from kho.kho import Kho, NguoiLam
from kho.kho_gia import MayChuGia

KHO, AN, BINH = 'kho.gtdd@gmail.com', 'an@gmail.com', 'binh@gmail.com'
DB = 'bac_ninh/viet_yen'
CHO = 30


def _mc():
    m = MayChuGia(KHO)
    m.goc = m.tao_goc()
    k = Kho(m.ket_noi(KHO), m.goc, KHO, NguoiLam(may='MAYK', email=KHO), cho_chi_muc=0)
    for p in (DB, '_he_thong'):
        t = k.dam_bao_diem_vao(p)
        m.chia_se(t.id, AN, 'writer')
        m.chia_se(t.id, BINH, 'writer')
    k.tao_thu_muc(khoa.THU_MUC_KHOA)
    m.tre_chi_muc = True                     # từ đây file mới chưa vào kết quả tìm kiếm cho tới khi test cho vào
    return m


def _xen_ke(mc, viec_an, viec_binh):
    """An tạo trước (A), Bình tạo sau (B). Chỉ mục: có B trước A. An liệt kê lần kiểm (chỉ thấy B); NGAY SAU đó A vào chỉ mục và
    Bình liệt kê lần kiểm (thấy cả A lẫn B); rồi An mới làm tiếp. viec_x(ngu) → kết quả của máy x; trả (kq_an, kq_binh, tạo)."""
    e_a_tao, e_b_tao, e_a_liet_ke, e_b_xong = (threading.Event() for _ in range(4))
    tao = {}
    trang = {'a_da_ngu': False}

    def ngu_a(_):
        trang['a_da_ngu'] = True
        e_a_tao.set()
        assert e_b_tao.wait(CHO)

    def ngu_b(_):
        mc._chua_lap.discard(tao['b'])      # bản của Bình vào chỉ mục trước bản của An
        e_b_tao.set()
        assert e_a_liet_ke.wait(CHO)
        mc.lap_chi_muc()                    # bản của An vào chỉ mục trước lần liệt kê kiểm của Bình

    an = Kho(mc.ket_noi(AN), mc.goc, KHO, NguoiLam(may='MAY01', email=AN), ngu=ngu_a)
    binh = Kho(mc.ket_noi(BINH), mc.goc, KHO, NguoiLam(may='MAY02', email=BINH), ngu=ngu_b)
    for x, kx in (('a', an), ('b', binh)):
        for ham in ('tao', 'tao_thu_muc'):
            goc = getattr(kx.dr, ham)

            def boc(*a, _goc=goc, _x=x, **kw):
                f = _goc(*a, **kw)
                if f.get('name') != 'khoa':
                    tao[_x] = f['id']
                return f
            setattr(kx.dr, ham, boc)
    liet_ke_that = an.dr.files_list

    def liet_ke_a(*a, **kw):
        ds = liet_ke_that(*a, **kw)
        if trang['a_da_ngu'] and not e_a_liet_ke.is_set():   # lần liệt kê kiểm của An (sau khi chờ chỉ mục)
            e_a_liet_ke.set()
            assert e_b_xong.wait(CHO)
        return ds
    an.dr.files_list = liet_ke_a
    kq = {}

    def chay_a():
        kq['a'] = viec_an(an)

    def chay_b():
        assert e_a_tao.wait(CHO)
        try:
            kq['b'] = viec_binh(binh)
        finally:
            e_b_xong.set()
    th = [threading.Thread(target=chay_a), threading.Thread(target=chay_b)]
    [t.start() for t in th]
    [t.join(CHO * 2) for t in th]
    return kq.get('a'), kq.get('b'), tao, an, binh


def test_t7_901_chi_muc_mot_phan_ca_hai_thu_muc_tao_dua_vao_thung_rac():
    mc = _mc()
    p = f'{DB}/dot'
    ta, tb, tao, _, _ = _xen_ke(mc, lambda k: k.tao_thu_muc(p), lambda k: k.tao_thu_muc(p))
    som_nhat = tao['a']                                       # An tạo trước
    thay = {
        'hai_may_dung_chung_mot_thu_muc': ta.id == tb.id,
        'an_dung_ban_som_nhat': ta.id == som_nhat,
        'thu_muc_an_dung_con_ngoai_thung_rac': not mc.files[ta.id]['trashed'],
        'thu_muc_binh_dung_con_ngoai_thung_rac': not mc.files[tb.id]['trashed'],
        'so_thu_muc_dot_ngoai_thung_rac': sum(1 for f in mc.files.values() if f['name'] == 'dot' and not f['trashed']),
    }
    assert thay == {'hai_may_dung_chung_mot_thu_muc': True, 'an_dung_ban_som_nhat': True,
                    'thu_muc_an_dung_con_ngoai_thung_rac': True, 'thu_muc_binh_dung_con_ngoai_thung_rac': True,
                    'so_thu_muc_dot_ngoai_thung_rac': 1}


def test_t7_901_hau_qua_file_ghi_sau_do_khong_ai_thay():
    """Sau khe trên: An ghi manifest vào 'dot' (thư mục An đang nhớ là bản đã ở thùng rác) — kho và máy khác dò lại không thấy."""
    mc = _mc()
    p = f'{DB}/dot'
    ta, tb, _, an, _ = _xen_ke(mc, lambda k: k.tao_thu_muc(p), lambda k: k.tao_thu_muc(p))
    mc.lap_chi_muc()                                          # chính Kho của An làm tiếp (đã nhớ ID 'dot' = ta.id)
    an.ghi_bytes(f'{p}/manifest.json', b'{"phien": 1}')
    mc.lap_chi_muc()
    kho = Kho(mc.ket_noi(KHO), mc.goc, KHO, NguoiLam(may='MAYK', email=KHO), cho_chi_muc=0)
    assert kho.thong_tin(f'{p}/manifest.json') is not None, 'manifest An vừa ghi không tìm thấy từ máy khác (thư mục ở thùng rác)'


def test_t7_control_gianh_khoa_cung_xen_ke_dung_mot_ben_thang():
    mc = _mc()
    ten = f'{DB}:theo_doi'
    ka, kb, tao, _, _ = _xen_ke(mc, lambda k: khoa.gianh_khoa(k, ten, ngu=k.ngu), lambda k: khoa.gianh_khoa(k, ten, ngu=k.ngu))
    assert (ka is not None, kb is None) == (True, True)
    assert ka.id == tao['a'] and mc.files[tao['b']]['trashed'] and not mc.files[tao['a']]['trashed']
