//! Gọi hàm của `ui_core` theo tên, tham số và kết quả là [`V`] như bản Python (bảng tên ở `ca/ca_ui.py`).

use std::collections::HashSet;

use crate::gia::{Tu, V};
use crate::loi::{Kq, khong_chac};
use crate::ngay::Ngay;
use crate::ui_core::chia_gop::Ban;
use crate::ui_core::gio::Gio;
use crate::ui_core::o::{self, cac_chu, chi_chu, dat, nguyen, o as lay_o, tu, tu_hoac};
use crate::ui_core::ra_soat::{self, DaLam, Rong};
use crate::ui_core::vi_tri::{self, TrangAnh};
use crate::ui_core::{LoiO, ban_do, chia_gop, chu_don, doc_ban_do, loc, nhap_don, so_theo_doi, tien_do};

/// Kết quả một lời gọi: LoiO là ngoại lệ FormSai / LoiForm.
pub type Ra = Kq<Result<V, LoiO>>;

/// Tên hàm và tên tham số (như bản Python; `cua::goi` nhận theo thứ tự này).
pub const HAM: &[(&str, &[&str])] = &[
    // ra_soat.py
    ("ngay_sinh_tu_o", &["s", "goc"]),
    ("ngay_cho_lich", &["v"]),
    ("ngay_tu_lich", &["ngay", "dau"]),
    ("chuoi_dien_tich", &["v"]),
    ("dien_tich_tu_o", &["s", "goc"]),
    ("gia_tri_widget", &["col", "v"]),
    ("o_ngay_D", &["v"]),
    ("gia_tri_D", &["s", "goc"]),
    ("tinh_thay_doi", &["row", "vals", "status", "note"]),
    ("hang_cho_canh_bao", &["row"]),
    ("muc_canh_bao", &["row"]),
    ("ly_do_khong_xoa", &["rows", "row"]),
    ("file_anh", &["row", "rows"]),
    ("dong_chep", &["row", "rows"]),
    ("hang_form", &["ddk"]),
    ("c_dong_don", &["vals", "goc", "ma_xa"]),
    ("gia_tri_form", &["form", "goc", "la_don", "ma_xa"]),
    ("dong_json", &["r", "cung_ho_so"]),
    ("dem_loai_dat", &["rows"]),
    ("lua_chon_loai_dat", &["hien", "ma_khac", "dem"]),
    ("lua_chon", &["cot", "hien", "goi_y_x"]),
    ("dia_chi_cac_thon", &["thon", "xa", "tinh"]),
    ("dia_chi_cua_thon", &["thon", "ten", "ds"]),
    ("lua_chon_dia_chi", &["rows", "theo_thon"]),
    ("dia_chi_cua_phien", &["ma_phien", "thon", "ds"]),
    ("vi_tri_gioi_tinh", &["v"]),
    ("da_lam_cua_phien", &["rows", "dl", "canh_bao"]),
    ("gon_ocr", &["s"]),
    ("ngay_o", &["v"]),
    ("khop_gia_tri", &["c", "v", "g"]),
    ("vi_tri_o", &["row", "trang", "nguon", "khung"]),
    // tracker_io.py
    ("khoa_tim", &["rec"]),
    ("da_nop_gcn", &["rec"]),
    ("da_nop_don", &["rec"]),
    ("khop_loc_nop", &["rec", "loc_gcn", "loc_don", "hoac"]),
    ("ma_mo_ho_so", &["r"]),
    ("sap_xep", &["view", "cot", "giam"]),
    ("cot_thieu", &["tieu_de"]),
    ("check_rules", &["row"]),
    ("so_diff", &["original", "edited"]),
    ("so_validate", &["changes"]),
    // chia_gop_ra_soat.py
    ("cg_gia_tri", &["r", "cot"]),
    ("cg_bang_nhau", &["a", "b"]),
    ("cg_chu_hien", &["v"]),
    ("ho_so_cua_bang", &["rows"]),
    ("kiem_giao", &["giao", "ma_bang"]),
    ("lan_chia_json", &["c"]),
    ("gio_hien", &["iso"]),
    ("rut_gon", &["ds", "n"]),
    ("so_sanh", &["chinh", "ban"]),
    ("ket_qua_json", &["ss", "ban", "chinh"]),
    ("chua_chon", &["kq", "chon"]),
    ("ke_hoach_ghi", &["kq", "chon", "chinh"]),
    // doi_chieu_chu.py, don_chu.py
    ("chu_gon", &["s"]),
    ("co_ten", &["v"]),
    ("khoa_giu", &["ma", "ten_don", "ten_hien"]),
    ("lap_bang", &["don_ds", "gd1", "ma_cua", "giu"]),
    ("dem_lech", &["thua", "ten", "gd1"]),
    ("dong_ghi", &["dot", "dong"]),
    ("tinh_dien_chu", &["gd1", "dot", "cu", "thua", "ten"]),
    // loc_thong_tin.py
    ("kd", &["s"]),
    ("loc_thong_tin", &["text", "focus", "kind"]),
    // ban_do.py
    ("ma_bo_tu_ten", &["ten", "da_co"]),
    ("xa_cu_cua_bo", &["bo", "quy_doi"]),
    ("to_hai_cap", &["bo", "theo_bo", "quy_doi"]),
    ("to_doi_thua", &["quy_doi"]),
    ("ma_to_thua", &["so_to", "so_thua"]),
    ("gop_gd1_theo_tdp", &["cac", "tdp_chon"]),
    ("ngoai_pham_vi", &["rec", "tdp_chon"]),
    ("phu_nhat_ky", &["gd1", "moi"]),
    ("cap_nhat_tu_nhat_ky", &["moi"]),
    ("cap_nhat_may", &["moi", "ngoai", "gd1"]),
    ("trang_thai_thua", &["rec", "cn", "tdp_chon"]),
    ("ghep_thua", &["to_json", "gd1", "cap_nhat", "tdp_chon"]),
    ("danh_sach_quy_chu", &["gd1", "cap_nhat", "tdp_chon", "tu_ban_do"]),
    ("tim_theo_chu", &["gd1", "cap_nhat", "chuoi", "toi_da"]),
    ("khac_nhau", &["a", "b"]),
    ("ghep_hai_bo", &["thua_chinh", "thua_phu"]),
    ("geojson", &["thua", "bo"]),
    ("geojson_gon", &["thua"]),
    ("ten_bo", &["bo", "ma"]),
    ("so_to_json", &["so_to"]),
    ("to_2_cap", &["tj", "so_to"]),
    ("nhan_to", &["t", "bo", "theo_bo", "tdp", "so_thua_to"]),
    ("nhan_to_hai_cap", &["t", "nguon", "tdp", "so_thua_to"]),
    ("khung_bao_wgs84", &["thua"]),
    ("tien_do_doc", &["log"]),
    ("so_ngan", &["n"]),
    ("viec_doc", &["argv"]),
    ("trang_thai_doc", &["log"]),
    ("ket_qua_doc", &["log"]),
    ("tom_tat_ket_qua", &["kq", "ma_thoat"]),
    ("log_gon", &["log"]),
    ("cau_chuoi", &["s"]),
    // tien_do.py
    ("gio_tu_chu", &["s"]),
    ("dem_dong_so", &["cac_dong", "luc"]),
    ("ten_xa_cu", &["v"]),
    ("dong_phan_loai", &["ma", "ten_chu", "tt_chu", "xa3", "to3", "nhat_ky"]),
    ("dem_phan_loai_dong", &["theo_sheet"]),
    ("gop_phan_loai", &["cac_ds"]),
    ("theo_to_thon", &["thua_b1", "thua_so", "to_thon", "thon"]),
    ("chuoi_to3", &["to3"]),
    ("chuoi_thon_cu", &["cu"]),
    ("them_to3_thon_cu", &["to3", "cu", "to_2_cap", "quy_doi"]),
    (
        "theo_to_dia_ban",
        &["thua_b1", "thua_so", "to_thon", "ds_thon", "thon_cu", "quy_doi"],
    ),
    ("thua_buoc1", &["log"]),
    ("phien_trong", &["ma"]),
    ("dien_ocr", &["p", "tk", "m", "co_tong_ket", "dem_ho_so", "luc_du_phong"]),
    ("viec_tiep_theo", &["thon"]),
    ("theo_thon_tu", &["ds_thon", "nguon", "phien", "so_bg"]),
    (
        "tong_hop",
        &[
            "dia_ban", "ten", "phien", "thon", "so", "gom", "chi_tiet", "theo_to", "so_bg", "loi_bg",
        ],
    ),
    ("su_kien", &["phien", "bao_cao_gom"]),
    ("dau_ky", &["ngay", "ky"]),
    ("nhan_ky", &["dau", "ky"]),
    ("cac_ky", &["tu", "den", "ky"]),
    ("gom_su_kien", &["su_kien", "loai", "ky", "den"]),
    ("noi_dung_moc", &["kq", "luc"]),
    ("chuoi_moc", &["moc", "ky"]),
    // nhap_don_form.py
    ("sach", &["v"]),
    ("chuan_bi_don", &["than", "hom_nay"]),
    ("chuan_bi_thong_bao", &["than"]),
    ("canh_bao_anh", &["anh"]),
    ("trang_thai_phien", &["gon", "dang_mo"]),
    ("dien_tich_don", &["v"]),
    ("ket_qua_thua", &["gd1", "co_buoc1", "ds"]),
    ("la_don_dien_thoai", &["form"]),
    ("gon_dien_thoai", &["v"]),
    ("loai_dien_thoai", &["v"]),
    ("form_dien_thoai", &["ban_ghi"]),
];

fn bo<const N: usize>(ds: [V; N]) -> V {
    V::Bo(ds.into())
}

fn la_tuan(ky: &V) -> bool {
    ky.chu() == Some("tuan")
}

/// date; datetime lấy phần ngày.
fn ngay(v: &V) -> Kq<Ngay> {
    o::la_ngay(v)?.map_or_else(|| khong_chac("không phải ngày"), Ok)
}

/// Danh sách chuỗi; None → rỗng.
fn chu_hoac(v: &V) -> Kq<Vec<&str>> {
    if v.co() { cac_chu(v) } else { Ok(Vec::new()) }
}

fn ma_xa(v: &V) -> Kq<&str> {
    chi_chu(v) // None: bản Python đọc mã xã của địa bàn đang làm
}

/// Gọi hàm `ten`; tham số thiếu ở cuối coi như None (trừ tham số có mặc định khác None mà None tường minh khác mặc định:
/// `mac_dinh` trong `chay`). Tên lạ → None.
pub fn goi(ten: &str, vao: &[V]) -> Option<Ra> {
    if !HAM.iter().any(|h| h.0 == ten) {
        return None;
    }
    Some(chay(ten, vao))
}

#[allow(clippy::too_many_lines)]
fn chay(ten: &str, vao: &[V]) -> Ra {
    let a = |i: usize| vao.get(i).unwrap_or(&V::Rong);
    let d = |i: usize| tu(a(i));
    let dh = |i: usize| tu_hoac(a(i));
    let ds = |i: usize| a(i).ds();
    let chu = |i: usize| chi_chu(a(i));
    let co = |i: usize| a(i).co();
    // tham số có mặc định khác None: thiếu → mặc định; None tường minh vẫn là None như bản Python (kiểm chéo 23/11/2026)
    let mac_dinh = |i: usize, md: &'static V| vao.get(i).unwrap_or(md);
    let v: V = match ten {
        "ngay_sinh_tu_o" => ra_soat::ngay_sinh_tu_o(a(0), a(1))?,
        "ngay_cho_lich" => {
            let (n, nam, cu) = ra_soat::ngay_cho_lich(a(0))?;
            bo([n.into(), nam.into(), cu.into()])
        }
        "ngay_tu_lich" => {
            let [_, nam, cu] = ds(1)? else {
                return khong_chac("giá trị cũ không đủ ba phần");
            };
            let dau = (None, chi_chu(nam)?.to_string(), chi_chu(cu)?.to_string());
            match a(0) {
                V::Rong => ra_soat::ngay_tu_lich(None, &dau),
                x => x.clone(), // `ngay if ngay is not None`: trả nguyên, kể cả khi không phải date
            }
        }
        "chuoi_dien_tich" => ra_soat::chuoi_dien_tich(a(0))?.into(),
        "dien_tich_tu_o" => ra_soat::dien_tich_tu_o(a(0), a(1))?,
        "gia_tri_widget" => ra_soat::gia_tri_widget(chu(0)?, a(1))?.into(),
        "o_ngay_D" => {
            let (x, g) = ra_soat::o_ngay_d(a(0))?;
            bo([x.into(), g.into()])
        }
        "gia_tri_D" => return ra_soat::gia_tri_d(a(0), a(1)),
        "tinh_thay_doi" => V::Tu(ra_soat::tinh_thay_doi(d(0)?, d(1)?, a(2), a(3))?),
        "hang_cho_canh_bao" => V::Tu(ra_soat::hang_cho_canh_bao(d(0)?)?),
        "muc_canh_bao" => ra_soat::muc_canh_bao(d(0)?)?.into(),
        "ly_do_khong_xoa" => ra_soat::ly_do_khong_xoa(ds(0)?, d(1)?)?.into(),
        "file_anh" => {
            let (x, y) = ra_soat::file_anh(d(0)?, ds(1)?)?;
            bo([x, y])
        }
        "dong_chep" => V::Tu(ra_soat::dong_chep(d(0)?, if a(1).rong() { &[] } else { ds(1)? })?),
        "hang_form" => {
            let chu = |x: &&str| V::from(*x);
            let rong = |r: &Rong| match r {
                Rong::Phan(n) => V::So(*n),
                Rong::Gian => V::from("stretch"),
            };
            let mot = |(c, r): (&[&str], &[Rong])| bo([V::Bo(c.iter().map(chu).collect()), V::Bo(r.iter().map(rong).collect())]);
            V::Ds(ra_soat::hang_form(co(0)).map(mot).collect())
        }
        "c_dong_don" => ra_soat::c_dong_don(d(0)?, d(1)?, ma_xa(a(2))?)?.into(),
        "gia_tri_form" => {
            let xa = if co(2) { ma_xa(a(3))? } else { "" };
            return Ok(ra_soat::gia_tri_form(d(0)?, d(1)?, co(2), xa)?.map(|(vals, loi)| bo([V::Tu(vals), loi.into()])));
        }
        "dong_json" => V::Tu(ra_soat::dong_json(d(0)?, ds(1)?)?),
        "dem_loai_dat" => {
            let mot = |(k, n): (String, i64)| (k.into(), V::So(n));
            V::Tu(Tu(ra_soat::dem_loai_dat(ds(0)?)?.into_iter().map(mot).collect()))
        }
        "lua_chon_loai_dat" => {
            let dem = dh(2)?
                .0
                .iter()
                .map(|(k, n)| Ok((k.to_string(), nguyen(n)?)))
                .collect::<Kq<Vec<_>>>()?;
            ra_soat::lua_chon_loai_dat(chu(0)?, &cac_chu(a(1))?, &dem).into()
        }
        "lua_chon" => ra_soat::lua_chon(chu(0)?, chu(1)?, &cac_chu(a(2))?)?.into(),
        "dia_chi_cac_thon" => ra_soat::dia_chi_cac_thon(&cac_chu(a(0))?, &a(1).str()?, &a(2).str()?).into(),
        "dia_chi_cua_thon" => ra_soat::dia_chi_cua_thon(&a(0).str_hoac()?, &cac_chu(a(1))?, &cac_chu(a(2))?).into(),
        "lua_chon_dia_chi" => ra_soat::lua_chon_dia_chi(ds(0)?, &cac_chu(a(1))?)?.into(),
        "dia_chi_cua_phien" => ra_soat::dia_chi_cua_phien(chu(0)?, &cac_chu(a(1))?, &cac_chu(a(2))?).into(),
        "vi_tri_gioi_tinh" => ra_soat::vi_tri_gioi_tinh(a(0))?.into(),
        "da_lam_cua_phien" => {
            let dl = match a(1) {
                V::Rong => None,
                x => {
                    let x = tu(x)?;
                    Some(DaLam {
                        ten: o::o_chu(x, "ten")?,
                        ma: tu(lay_o(x, "ma")?)?,
                        to_thua: tu(lay_o(x, "to_thua")?)?,
                    })
                }
            };
            V::Tu(ra_soat::da_lam_cua_phien(ds(0)?, dl.as_ref(), a(2))?)
        }
        "gon_ocr" => vi_tri::gon(&a(0).str_hoac()?).into(),
        "ngay_o" => match vi_tri::ngay_o(a(0))? {
            None => V::Rong,
            Some(n) => bo([n.ngay_thang.map(|x| x.0).into(), n.ngay_thang.map(|x| x.1).into(), V::So(n.nam)]),
        },
        "khop_gia_tri" => vi_tri::khop_gia_tri(chu(0)?, a(1), chu(2)?)?.into(),
        "vi_tri_o" => {
            let trang = ds(1)?.iter().map(TrangAnh::tu_v).collect::<Kq<Vec<_>>>()?;
            V::Tu(vi_tri::vi_tri_o(d(0)?, &trang, dh(2)?, dh(3)?)?)
        }
        "khoa_tim" => so_theo_doi::khoa_tim(d(0)?)?.into(),
        "da_nop_gcn" => so_theo_doi::da_nop_gcn(d(0)?)?.into(),
        "da_nop_don" => so_theo_doi::da_nop_don(d(0)?)?.into(),
        "khop_loc_nop" => so_theo_doi::khop_loc_nop(d(0)?, chu(1)?, chu(2)?, co(3))?.into(),
        "ma_mo_ho_so" => match so_theo_doi::ma_mo_ho_so(d(0)?)? {
            None => V::Rong,
            Some((m, p)) => bo([m.into(), p.into()]),
        },
        "sap_xep" => {
            let view = ds(0)?;
            let thu_tu = so_theo_doi::sap_xep(view, chu(1)?, co(2))?;
            V::Ds(thu_tu.into_iter().filter_map(|i| view.get(i)).cloned().collect())
        }
        "cot_thieu" => o::ds_chu(so_theo_doi::cot_thieu(ds(0)?)?),
        "check_rules" => so_theo_doi::check_rules(d(0)?)?.into(),
        "so_diff" => so_theo_doi::diff(ds(0)?, ds(1)?)?,
        "so_validate" => so_theo_doi::validate(d(0)?)?.into(),
        "cg_gia_tri" => chia_gop::gia_tri(d(0)?, chu(1)?).clone(),
        "cg_bang_nhau" => chia_gop::bang_nhau(a(0), a(1))?.into(),
        "cg_chu_hien" => chia_gop::chu_hien(a(0))?.into(),
        "ho_so_cua_bang" => chia_gop::ho_so_cua_bang(ds(0)?)?,
        "kiem_giao" => {
            let mut giao = Vec::new();
            for g in ds(0)? {
                let [t, ma] = g.ds()? else {
                    return khong_chac("phần giao không phải cặp");
                };
                giao.push((t.str_hoac()?, cac_chu(ma)?));
            }
            let ma_bang: HashSet<&str> = cac_chu(a(1))?.into_iter().collect();
            let kq = chia_gop::kiem_giao(&giao, &ma_bang)?;
            V::Ds(kq.into_iter().map(|(t, tep, ma)| bo([t.into(), tep.into(), ma.into()])).collect())
        }
        "lan_chia_json" => V::Tu(chia_gop::lan_chia_json(d(0)?)?),
        "gio_hien" => chia_gop::gio_hien(a(0))?.into(),
        "rut_gon" => {
            let n = if a(1).rong() { 8 } else { nguyen(a(1))? };
            let Ok(n) = usize::try_from(n) else {
                return khong_chac("số mục âm");
            };
            chia_gop::rut_gon(&cac_chu(a(0))?, n).into()
        }
        "so_sanh" => {
            let ban = ds(1)?.iter().map(Ban::tu_v).collect::<Kq<Vec<_>>>()?;
            V::Tu(chia_gop::so_sanh(ds(0)?, &ban)?)
        }
        "ket_qua_json" => {
            let mut ban = Vec::new();
            for b in ds(1)? {
                let b = tu(b)?;
                ban.push((o::o_chu(b, "nhan")?, lay_o(b, "hai_chieu")?.co()));
            }
            V::Tu(chia_gop::ket_qua_json(d(0)?, &ban, ds(2)?)?)
        }
        "chua_chon" => chia_gop::chua_chon(d(0)?, d(1)?)?.into(),
        "ke_hoach_ghi" => V::Tu(chia_gop::ke_hoach_ghi(d(0)?, d(1)?, ds(2)?)?),
        "chu_gon" => chu_don::gon(a(0))?.into(),
        "co_ten" => chu_don::co_ten(a(0))?.into(),
        "khoa_giu" => chu_don::khoa_giu(&a(0).str()?, &o::chu_none(a(1))?, &o::chu_none(a(2))?).into(),
        "lap_bang" => {
            let bang = d(2)?; // {"<tờ>|<thửa>": mã} thay hàm ma_cua
            let ma_cua = |to: &str, thua: &str| {
                bang.lay(&format!("{to}|{thua}"))
                    .map_or(Ok(String::new()), |m| Ok(chi_chu(m)?.to_string()))
            };
            let (dong, an) = chu_don::lap_bang(ds(0)?, d(1)?, &ma_cua, dh(3)?)?;
            bo([V::Ds(dong), V::So(an)])
        }
        "dem_lech" => chu_don::dem_lech(&cac_chu(a(0))?, a(1), d(2)?)?.into(),
        "dong_ghi" => V::Ds(chu_don::dong_ghi(d(0)?, ds(1)?)?),
        "tinh_dien_chu" => {
            let (kq, dong) = chu_don::tinh_dien_chu(d(0)?, d(1)?, dh(2)?, &cac_chu(a(3))?, a(4))?;
            bo([V::Tu(kq), V::Ds(dong)])
        }
        "kd" => loc::kd(chu(0)?).into(),
        "loc_thong_tin" => {
            let text = if co(0) { chu(0)? } else { "" };
            let focus = if co(1) { Some(chu(1)?) } else { None };
            let gcn = vao.get(2).is_none_or(|k| k.chu() == Some("gcn"));
            V::Ds(loc::loc(text, focus, gcn)?.iter().map(loc::Muc::v).collect())
        }
        "ma_bo_tu_ten" => ban_do::ma_bo_tu_ten(&a(0).str_hoac()?, &chu_hoac(a(1))?)?.into(),
        "xa_cu_cua_bo" => {
            let mut ra = Tu::default();
            for (k, m) in ban_do::xa_cu_cua_bo(d(0)?, a(1))? {
                dat(&mut ra, k, m.cloned());
            }
            V::Tu(ra)
        }
        "to_hai_cap" => ban_do::to_hai_cap(d(0)?, d(1)?, a(2))?,
        "to_doi_thua" => ban_do::to_doi_thua(a(0))?,
        "ma_to_thua" => ban_do::ma_to_thua(a(0), a(1))?.into(),
        "gop_gd1_theo_tdp" => {
            let mut cac = Vec::new();
            for c in ds(0)? {
                let [t, x] = c.ds()? else {
                    return khong_chac("phần Bước 1 không phải cặp");
                };
                cac.push((t, tu(x)?));
            }
            ban_do::gop_gd1_theo_tdp(&cac, a(1))?
        }
        "ngoai_pham_vi" => ban_do::ngoai_pham_vi(a(0), a(1))?.into(),
        "phu_nhat_ky" => ban_do::phu_nhat_ky(d(0)?, d(1)?)?,
        "cap_nhat_tu_nhat_ky" => ban_do::cap_nhat_tu_nhat_ky(d(0)?)?.v(),
        "cap_nhat_may" => ban_do::cap_nhat_may(d(0)?, dh(1)?, d(2)?)?,
        "trang_thai_thua" => ban_do::trang_thai(a(0), a(1), a(2))?.into(),
        "ghep_thua" => V::Ds(ban_do::ghep(d(0)?, d(1)?, dh(2)?, a(3))?),
        "danh_sach_quy_chu" => {
            let tu_ban_do: HashSet<&str> = chu_hoac(a(3))?.into_iter().collect();
            V::Ds(ban_do::danh_sach_quy_chu(d(0)?, dh(1)?, a(2), &tu_ban_do)?)
        }
        "tim_theo_chu" => {
            let toi_da = if a(3).rong() { 200 } else { nguyen(a(3))? };
            let Ok(toi_da) = usize::try_from(toi_da) else {
                return khong_chac("số dòng âm");
            };
            let thua = ban_do::thua_tim(d(0)?, dh(1)?);
            let (dong, n) = ban_do::tim_theo_chu(thua, &a(2).str_hoac()?, toi_da, ban_do::chi_tiet)?;
            bo([V::Ds(dong), V::So(n)])
        }
        "khac_nhau" => ban_do::khac_nhau(d(0)?, d(1)?)?.into(),
        "ghep_hai_bo" => {
            let (chinh, phu) = (ds(0)?, ds(1)?);
            let g = ban_do::ghep_hai_bo(chinh, phu)?;
            let gan = |cac: &[V], doi: Vec<V>| {
                let mot = |(t, x): (&V, V)| {
                    let mut t = tu(t)?.clone();
                    dat(&mut t, "doi_ung", x);
                    Ok(V::Tu(t))
                };
                cac.iter().zip(doi).map(mot).collect::<Kq<Vec<V>>>()
            };
            let (chinh, phu) = (gan(chinh, g.chinh)?, gan(phu, g.phu)?);
            let con = g.con.iter().filter_map(|&i| phu.get(i)).cloned().collect();
            bo([V::Ds(chinh), V::Ds(phu.clone()), V::Ds(con)])
        }
        "geojson" => ban_do::geojson(ds(0)?, mac_dinh(1, o::CHU_TRONG))?,
        "geojson_gon" => ban_do::geojson_gon(ds(0)?)?,
        "ten_bo" => ban_do::ten_bo(d(0)?, a(1))?,
        "so_to_json" => ban_do::so_to_json(a(0))?,
        "to_2_cap" => V::Tu(ban_do::to_2_cap(d(0)?, a(1))?),
        "nhan_to" => ban_do::nhan_to(a(0), d(1)?, d(2)?, a(3), dh(4)?)?.into(),
        "nhan_to_hai_cap" => ban_do::nhan_to_hai_cap(a(0), ds(1)?, a(2), dh(3)?)?.into(),
        "khung_bao_wgs84" => ban_do::khung_bao_wgs84(ds(0)?)?,
        "tien_do_doc" => doc_ban_do::tien_do_doc(doc_ban_do::chu_log(a(0))?)?.v(),
        "so_ngan" => doc_ban_do::so_ngan(nguyen(a(0))?).into(),
        "viec_doc" => {
            let argv = cac_chu(a(0))?;
            let (ma_bo, ten) = doc_ban_do::viec_doc(&argv);
            bo([ma_bo.into(), ten.map(o::ds_chu).into()])
        }
        "trang_thai_doc" => V::Tu(doc_ban_do::trang_thai_doc(doc_ban_do::chu_log(a(0))?)?),
        "ket_qua_doc" => doc_ban_do::ket_qua_doc(doc_ban_do::chu_log(a(0))?)?.v(),
        "tom_tat_ket_qua" => {
            let (cau, muc) = doc_ban_do::tom_tat_ket_qua(d(0)?, a(1))?;
            bo([cau.into(), muc.into()])
        }
        "log_gon" => doc_ban_do::log_gon(doc_ban_do::chu_log(a(0))?)?.into(),
        "cau_chuoi" => doc_ban_do::cau_chuoi(&a(0).str_hoac()?)?.into(),
        "gio_tu_chu" => tien_do::gio(a(0))?.map_or(V::Rong, Gio::thanh_v),
        "dem_dong_so" => {
            let (x, thua) = tien_do::dem_dong_so(ds(0)?, a(1))?;
            bo([V::Tu(x), thua])
        }
        "ten_xa_cu" => tien_do::ten_xa_cu(a(0))?.into(),
        "dong_phan_loai" => tien_do::dong_phan_loai(a(0), a(1), a(2), a(3), a(4), d(5)?)?,
        "dem_phan_loai_dong" => {
            let (x, thua) = tien_do::dem_phan_loai_dong(d(0)?)?;
            bo([V::Ds(x), thua])
        }
        "gop_phan_loai" => tien_do::gop_phan_loai(ds(0)?)?,
        "theo_to_thon" => V::Tu(tien_do::theo_to_thon(d(0)?, d(1)?, &tien_do::nhom(d(2)?)?, &chu_hoac(a(3))?)?),
        "chuoi_to3" => tien_do::chuoi_to3(&tien_do::nhom(d(0)?)?)?.into(),
        "chuoi_thon_cu" => tien_do::chuoi_thon_cu(&tien_do::nhom(d(0)?)?)?.into(),
        "them_to3_thon_cu" => {
            let to: Vec<String> = cac_chu(a(2))?.into_iter().map(str::to_string).collect();
            let (to3, cu) = (tien_do::nhom(d(0)?)?, tien_do::nhom(d(1)?)?);
            let kq = tien_do::them_to3_thon_cu(&to3, &cu, &to, &tien_do::muc_xa_cu(a(3))?)?;
            V::Tu(Tu(kq.into_iter().map(|(k, v)| (k.into(), V::from(v))).collect()))
        }
        "theo_to_dia_ban" => tien_do::theo_to_dia_ban(d(0)?, d(1)?, &tien_do::nhom(d(2)?)?, &cac_chu(a(3))?, d(4)?, a(5))?,
        "thua_buoc1" => V::Tu(tien_do::thua_buoc1(d(0)?)?),
        "phien_trong" => V::Tu(tien_do::phien_trong(chu(0)?)),
        "dien_ocr" => V::Tu(tien_do::dien_ocr(d(0)?, d(1)?, d(2)?, co(3), a(4), a(5))?),
        "viec_tiep_theo" => tien_do::viec_tiep_theo(d(0)?)?.into(),
        "theo_thon_tu" => V::Ds(tien_do::theo_thon_tu(&chu_hoac(a(0))?, d(1)?, ds(2)?, a(3))?),
        "tong_hop" => V::Tu(tien_do::tong_hop(&tien_do::PhanDaTinh {
            dia_ban: a(0),
            ten: a(1),
            phien: ds(2)?,
            thon: ds(3)?,
            so: a(4),
            gom: ds(5)?,
            chi_tiet: a(6),
            theo_to: a(7),
            so_bg: a(8),
            loi_bg: mac_dinh(9, o::CHU_TRONG),
        })?),
        "su_kien" => V::Ds(tien_do::su_kien(ds(0)?, o::ds_hoac(a(1))?)?),
        "dau_ky" => tien_do::dau_ky(ngay(a(0))?, la_tuan(a(1)))?.into(),
        "nhan_ky" => tien_do::nhan_ky(ngay(a(0))?, la_tuan(a(1)))?.into(),
        "cac_ky" => V::Ds(
            tien_do::cac_ky(ngay(a(0))?, ngay(a(1))?, la_tuan(a(2)))?
                .into_iter()
                .map(V::Ngay)
                .collect(),
        ),
        "gom_su_kien" => tien_do::gom(ds(0)?, a(1), la_tuan(a(2)), ngay(a(3))?)?,
        "noi_dung_moc" => {
            let Some(g) = Gio::tu_v(a(1))? else {
                return khong_chac("không có giờ chụp");
            };
            V::Tu(tien_do::noi_dung_moc(d(0)?, g)?)
        }
        "chuoi_moc" => tien_do::chuoi_moc(ds(0)?, la_tuan(a(1)))?,
        "sach" => nhap_don::sach(chu(0)?).into(),
        "chuan_bi_don" => {
            let (mau, du_lieu) = nhap_don::than_don(a(0))?;
            return Ok(nhap_don::chuan_bi(mau, du_lieu, ngay(a(1))?)?.map(|(m, d)| bo([m.into(), V::Tu(d)])));
        }
        "chuan_bi_thong_bao" => return Ok(nhap_don::thong_bao(tu(lay_o(d(0)?, "tb")?)?)?.map(V::Tu)),
        "canh_bao_anh" => o::ds_chu(nhap_don::canh_bao_anh(dh(0)?)),
        "trang_thai_phien" => V::Tu(nhap_don::trang_thai_phien(d(0)?, a(1))?),
        "dien_tich_don" => nhap_don::dien_tich_don(a(0))?.into(),
        "ket_qua_thua" => V::Ds(nhap_don::ket_qua_thua(d(0)?, co(1), ds(2)?)?),
        "la_don_dien_thoai" => nhap_don::la_don_dien_thoai(a(0)).into(),
        "gon_dien_thoai" => nhap_don::gon(a(0)).into(),
        "loai_dien_thoai" => nhap_don::loai(a(0)).into(),
        "form_dien_thoai" => V::Tu(nhap_don::form_dien_thoai(a(0))?),
        _ => return khong_chac("hàm chưa nối"),
    };
    Ok(Ok(v))
}
