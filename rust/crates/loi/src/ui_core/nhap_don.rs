//! Ô form của trang Nhập đơn đăng ký (ui/core/nhap_don_form.py). Ảnh, PDF ở lại Python.

use crate::gia::{Tu, V};
use crate::loi::{Kq, khong_chac};
use crate::ngay::Ngay;
use crate::py::{self, cat, noi_tu};
use crate::ui_core::LoiO;
use crate::ui_core::ban_do::ma_to_thua;
use crate::ui_core::gio::doc_ngay_iso;
use crate::ui_core::o::{self, chi_chu, dat, get, get_chu, muc_luc, o as lay_o, o_chu, tu};

const MAU: [&str; 3] = ["dat_o", "nn1", "nnN"];
const MAU_NHIEU_THUA: &str = "nnN";
const CANH_BAO_CHU_KY: &str =
    "Chưa có chữ ký từ điện thoại — \"<Mã> - GCN.pdf\" là đơn chưa ký (in ra ký tay, hoặc ký trên điện thoại rồi lưu).";
pub const CANH_BAO_THE: &str = "Chưa có ảnh CCCD — hồ sơ lưu không có \"<Mã> - GT.pdf\", dòng báo cáo thiếu ngày sinh / giới tính (Bước 5 xếp Chưa \
                            đạt chuẩn): chụp bằng điện thoại hoặc chọn file ảnh / PDF thẻ ở trên, hoặc lưu rồi bổ sung sau.";
const CANH_BAO_MOT_MAT: &str = "Mới có một mặt thẻ CCCD — nên nạp đủ hai mặt.";

/// `nhap_don_form.sach`: ký tự XML không nhận → dấu cách
pub fn sach(v: &str) -> String {
    let cam = |c: char| matches!(c, '\0'..='\u{8}' | '\u{b}'..='\u{1f}' | '\u{7f}' | '\u{fffe}' | '\u{ffff}');
    v.chars().map(|c| if cam(c) { ' ' } else { c }).collect()
}

fn sach_v(v: &V) -> V {
    match v.that() {
        V::Chu(s) => V::Chu(sach(s)),
        x => x.clone(),
    }
}

fn sach_tu(d: &Tu) -> Tu {
    Tu(d.0.iter().map(|(k, v)| (k.clone(), sach_v(v))).collect())
}

/// `nhap_don_form.chuan_bi`; `du_lieu` = DuLieu.model_dump() → (mã mẫu, du_lieu cho tao_don). LoiO = LoiForm
pub fn chuan_bi(mau: &str, du_lieu: &Tu, hom_nay: Ngay) -> Kq<Result<(String, Tu), LoiO>> {
    if !MAU.contains(&mau) {
        return Ok(Err(LoiO::moi(
            "mau",
            "Mẫu đơn không có trong danh sách — tải lại trang (F5) rồi chọn lại.",
        )));
    }
    let mut d = sach_tu(du_lieu);
    let giay_to: Vec<V> = lay_o(&d, "giay_to")?.ds()?.iter().map(sach_v).collect();
    let mut cac_thua = Vec::new();
    for t in lay_o(&d, "cac_thua")?.ds()? {
        cac_thua.push(sach_tu(tu(t)?));
    }
    // DuLieu.chung_quyen (27/11/2026): None (cả khi thiếu khóa — mặc định của pydantic) hay danh sách dòng Mẫu số 15a
    let mut chung_quyen = None;
    if !get(&d, "chung_quyen").rong() {
        let mut ds = Vec::new();
        for t in lay_o(&d, "chung_quyen")?.ds()? {
            ds.push(sach_tu(tu(t)?));
        }
        chung_quyen = Some(ds);
    }
    let chu = d.0.iter().map(|x| &x.1).chain(&giay_to);
    let chu = chu.chain(cac_thua.iter().flat_map(|t| t.0.iter().map(|x| &x.1)));
    let chu = chu.chain(chung_quyen.iter().flatten().flat_map(|t| t.0.iter().map(|x| &x.1)));
    if chu.filter_map(V::chu).any(|v| v.contains("{{") || v.contains("}}")) {
        return Ok(Err(LoiO::moi(
            "du_lieu",
            "Chữ gõ không được có \"{{\" hoặc \"}}\" (trùng ô giữ chỗ của mẫu Word) — sửa lại ô đó.",
        )));
    }
    dat(&mut d, "giay_to", giay_to);
    dat(&mut d, "cac_thua", cac_thua.into_iter().map(V::Tu).collect::<Vec<V>>());
    let chung_quyen = chung_quyen.map_or(V::Rong, |ds| V::Ds(ds.into_iter().map(V::Tu).collect()));
    dat(&mut d, "chung_quyen", chung_quyen);
    let ngay_dung = o_chu(&d, "thoi_diem_ngay")?.to_string();
    let mut bo = |ds: &[&str]| d.0.retain(|x| !ds.contains(&x.0.as_ref()));
    bo(&["thoi_diem_ngay"]);
    if mau == MAU_NHIEU_THUA {
        bo(&[
            "thua",
            "to",
            "dia_chi_thua",
            "dien_tich",
            "dt_chung",
            "loai_dat",
            "thoi_han",
            "nguon_goc",
        ]);
    } else {
        bo(&["cac_thua"]);
    }
    if !ngay_dung.is_empty() {
        let loi = |cau: &str| Ok(Err(LoiO::moi("thoi_diem_ngay", cau)));
        let Some(nd) = doc_ngay_iso(&ngay_dung)? else {
            return loi("Ngày sử dụng từ thời điểm không hợp lệ — chọn lại ngày.");
        };
        if nd.nam < 1900 || nd > hom_nay {
            return loi("Ngày sử dụng từ thời điểm phải từ 01/01/1900 tới hôm nay.");
        }
        dat(&mut d, "thoi_diem", nd);
    }
    if mau == MAU_NHIEU_THUA {
        d.0.retain(|x| x.0 != "thoi_diem");
    }
    Ok(Ok((mau.to_string(), d)))
}

/// `nhap_don_form.thong_bao`; `tb` = ThongBao.model_dump()
pub fn thong_bao(tb: &Tu) -> Kq<Result<Tu, LoiO>> {
    let mut t = sach_tu(tb);
    let ngay = o_chu(&t, "ngay")?.to_string();
    let moi = match (ngay.is_empty(), doc_ngay_iso(&ngay)?) {
        (true, _) => V::Rong,
        (false, Some(n)) => V::Ngay(n),
        (false, None) => {
            return Ok(Err(LoiO::moi("tb.ngay", "Ngày thông báo không hợp lệ — chọn lại ngày.")));
        }
    };
    dat(&mut t, "ngay", moi);
    Ok(Ok(t))
}

/// `nhap_don_form.canh_bao_anh`
pub fn canh_bao_anh(anh: &Tu) -> Vec<&'static str> {
    let co = |k: &str| get(anh, k).co();
    let mut cb = Vec::new();
    if !co("chu_ky") {
        cb.push(CANH_BAO_CHU_KY);
    }
    match (co("truoc"), co("sau")) {
        (false, false) => cb.push(CANH_BAO_THE),
        (true, true) => {}
        _ => cb.push(CANH_BAO_MOT_MAT),
    }
    cb
}

/// `nhap_don_form.trang_thai_phien`
pub fn trang_thai_phien(gon: &Tu, dang_mo: &V) -> Kq<Tu> {
    let (anh, c) = (lay_o(gon, "anh")?, tu(lay_o(gon, "cccd")?)?);
    let co = |k: &str| -> Kq<bool> {
        match anh.that() {
            V::Tu(t) => Ok(t.lay(k).is_some()),
            _ => Ok(o::cac_chu(anh)?.contains(&k)),
        }
    };
    let (chu_ky, truoc, sau) = (co("chu_ky")?, co("truoc")?, co("sau")?);
    let da_doc = lay_o(c, "so")?.co() || lay_o(c, "ho_ten")?.co();
    let mut ra = gon.clone();
    dat(&mut ra, "dang_mo", dang_mo.clone());
    dat(&mut ra, "du", chu_ky && truoc && sau);
    dat(&mut ra, "co_cccd", truoc || sau);
    dat(&mut ra, "chua_doc", truoc && !da_doc);
    Ok(ra)
}

/// `nhap_don_form.dien_tich_don`
pub fn dien_tich_don(v: &V) -> Kq<String> {
    let s = v.str_hoac()?;
    let s = cat(&s);
    let nhom_nghin = s.matches('.').count() > 1 || matches!((s.find('.'), s.find(',')), (Some(a), Some(b)) if a < b);
    let t = if nhom_nghin {
        s.replace('.', "").replace(',', ".")
    } else {
        s.replace(',', ".")
    };
    let Some(x) = py::float(&t) else {
        return Ok(s.to_string());
    };
    let f = if x.is_finite() { format!("{x:.4}") } else { py::repr(x) };
    let f = f.trim_end_matches('0').trim_end_matches('.');
    Ok(if f.is_empty() { "0" } else { f }.replace('.', ","))
}

/// `nhap_don_form.ket_qua_thua`; `ds` = [{'to', 'thua'}]
pub fn ket_qua_thua(gd1: &Tu, co_buoc1: bool, ds: &[V]) -> Kq<Vec<V>> {
    let gd1 = muc_luc(gd1);
    let mut ra = Vec::new();
    for t in ds {
        let t = tu(t)?;
        let (to, thua) = (o_chu(t, "to")?, o_chu(t, "thua")?);
        let ma = if co_buoc1 {
            ma_to_thua(&V::Chu(sach(to)), &V::Chu(sach(thua)))?
        } else {
            String::new()
        };
        let rec = gd1.get(ma.as_str()).copied().filter(|r| !ma.is_empty() && !r.rong());
        let r = rec.filter(|r| r.co()).map_or(Ok(o::TRONG), tu)?;
        let mut d = Tu::default();
        d.dat("to", to);
        d.dat("thua", thua);
        d.dat("co", (!ma.is_empty()).then_some(rec.is_some()));
        d.dat("tdp", get_chu(r, "TDP"));
        d.dat("sheet", get_chu(r, "Sheet nguồn"));
        d.dat(
            "chu",
            Some(get(r, "Tên chủ"))
                .filter(|x| x.co())
                .cloned()
                .unwrap_or_else(|| get_chu(r, "Thông tin chủ")),
        );
        d.dat("dien_tich", dien_tich_don(&get_chu(r, "Diện tích"))?);
        d.dat("loai_dat", get_chu(r, "Mã loại đất"));
        ra.push(V::Tu(d));
    }
    Ok(ra)
}

// ---------------------------------------------------------------- đơn điện thoại gửi
/// `d.get(k)` là dict.
fn dict_con<'a>(d: &'a Tu, k: &str) -> Option<&'a Tu> {
    tu(get(d, k)).ok()
}

/// `nhap_don_form.la_don_dien_thoai`
pub fn la_don_dien_thoai(form: &V) -> bool {
    tu(form).is_ok_and(|f| dict_con(f, "form").is_some() && dict_con(f, "o_nhap").is_none())
}

/// `nhap_don_form._gon`: NFC, gộp khoảng trắng; không phải chữ → ''
pub fn gon(v: &V) -> String {
    v.chu().map_or(String::new(), |s| noi_tu(&py::nfc(s)))
}

/// `nhap_don_form._loai`: ô Mục đích sử dụng của app → các mã
pub fn loai(v: &V) -> Vec<String> {
    let chu = gon(v);
    if chu.is_empty() {
        return Vec::new();
    }
    let phan: Vec<&str> = chu.split('+').map(cat).collect();
    let ma = |p: &&str| (2..=4).contains(&p.len()) && p.bytes().all(|c| c.is_ascii_alphabetic());
    if phan.iter().all(ma) {
        phan.into_iter().map(str::to_uppercase).collect()
    } else {
        vec![chu]
    }
}

/// `int(v)`; None = TypeError / ValueError
fn int(v: &V) -> Kq<Option<i64>> {
    Ok(match v.that() {
        V::So(n) => Some(*n),
        V::Dung(b) => Some(i64::from(*b)),
        #[allow(clippy::cast_possible_truncation)]
        V::Thuc(x) if x.abs() < 1e9 => Some(x.trunc() as i64),
        V::Thuc(_) => return khong_chac("số thực lớn"),
        V::Chu(s) => {
            let s = cat(s);
            let so = s.strip_prefix(['+', '-']).unwrap_or(s);
            if s.contains('_') || (py::isdigit(so) && py::so_nguyen(so).is_none()) {
                return khong_chac("số viết lạ");
            }
            let am = if s.starts_with('-') { -1 } else { 1 };
            py::so_nguyen(so).map(|n| n * am)
        }
        _ => None,
    })
}

/// `date(int(y), int(m), int(d))`; lỗi → None
fn ngay_tu(f: &Tu) -> Kq<Option<Ngay>> {
    let mut so = [0; 3];
    for (o, k) in so.iter_mut().zip(["year", "month", "day"]) {
        match int(get(f, k))? {
            Some(n) if n.abs() > i64::from(i32::MAX) => return khong_chac("số quá lớn cho ngày"),
            Some(n) => *o = n,
            None => return Ok(None),
        }
    }
    Ok(Ngay::moi(so[0], so[1], so[2]))
}

fn thua_dien_thoai(p: &V) -> Tu {
    let p = tu(p).unwrap_or(o::TRONG);
    let o = |k: &str| gon(get(p, k));
    let mut t = Tu::default();
    t.dat("thua", o("number"));
    t.dat("to", o("sheet"));
    t.dat("dia_chi", o("address"));
    t.dat("dien_tich", o("area"));
    t.dat("loai_dat", loai(get(p, "landUse")).join("+"));
    t.dat("thoi_han", o("term"));
    t.dat("nguon_goc", o("origin"));
    t
}

/// `nhap_don_form.form_dien_thoai` → {'o_nhap', 'ngay_don', 'chua_chuyen'}
pub fn form_dien_thoai(ban_ghi: &V) -> Kq<Tu> {
    let bg = tu(ban_ghi).unwrap_or(o::TRONG);
    let f = dict_con(bg, "form").unwrap_or(o::TRONG);
    let mau = get(f, "template")
        .chu()
        .and_then(|t| MAU.into_iter().find(|m| *m == t))
        .unwrap_or("dat_o");
    let giay: Vec<String> = match get(f, "attachments") {
        V::Ds(ds) => ds.iter().map(gon).collect(),
        _ => vec!["CCCD".to_string(), String::new(), String::new()],
    };
    let o_f = |k: &str| gon(get(f, k));
    let gt: Vec<String> = (0..3).map(|i| giay.get(i).cloned().unwrap_or_default()).collect();
    let mut loai_dat = Tu::default();
    for m in MAU {
        loai_dat.dat(m, Vec::<V>::new());
    }
    let mut thua = Tu::default();
    let mut bang = Vec::new();
    let (mut thoi_diem, mut co_thua) = (String::new(), false);
    if mau == MAU_NHIEU_THUA {
        if let V::Ds(ds) = get(f, "parcels") {
            bang = ds
                .iter()
                .map(thua_dien_thoai)
                .filter(|t| t.0.iter().any(|x| x.1.co()))
                .map(V::Tu)
                .collect();
        }
    } else {
        let p = get(f, "parcel");
        thua = thua_dien_thoai(p);
        co_thua = true;
        thoi_diem = o_f("since");
        let ma = if mau == "dat_o" {
            vec!["ONT".to_string()]
        } else {
            dict_con(f, "parcel").map_or(Vec::new(), |p| loai(get(p, "landUse")))
        };
        loai_dat.dat(mau, ma);
    }
    let cua_thua = |k: &str| if co_thua { get(&thua, k).clone() } else { V::from("") };
    let mut tb = Tu::default();
    for k in ["so", "ngay", "xac_nhan", "noi_nhan"] {
        tb.dat(k, "");
    }
    let mut o_nhap = Tu::default();
    o_nhap.dat("mau", mau);
    o_nhap.dat("ho_ten", o_f("fullName"));
    o_nhap.dat("nam_sinh", "");
    o_nhap.dat("cccd", o_f("idNumber"));
    o_nhap.dat("dia_chi", o_f("address"));
    o_nhap.dat("dien_thoai", o_f("phone"));
    o_nhap.dat("email", o_f("email"));
    o_nhap.dat("thua", cua_thua("thua"));
    o_nhap.dat("to", cua_thua("to"));
    o_nhap.dat("dien_tich", cua_thua("dien_tich"));
    o_nhap.dat("dt_chung", "");
    o_nhap.dat("dia_chi_thua", cua_thua("dia_chi"));
    o_nhap.dat("loai", V::Tu(loai_dat));
    o_nhap.dat("thoi_diem", thoi_diem);
    o_nhap.dat("thoi_diem_ngay", "");
    o_nhap.dat("thoi_diem_kieu", "Chỉ năm");
    o_nhap.dat("thoi_han", cua_thua("thoi_han"));
    o_nhap.dat("nguon_goc", cua_thua("nguon_goc"));
    o_nhap.dat("gt", gt);
    o_nhap.dat("bang", bang);
    o_nhap.dat("tb", V::Tu(tb));
    let mut chua = Vec::new();
    let thua_dong: Vec<String> = giay.iter().skip(3).filter(|x| !x.is_empty()).map(|x| format!("\"{x}\"")).collect();
    if !thua_dong.is_empty() {
        chua.push(format!(
            "Giấy tờ nộp kèm: trang chỉ có ba dòng — chưa đưa vào form: {}.",
            thua_dong.join("; ")
        ));
    }
    if let V::So(n) = get(bg, "sameParcelNumber")
        && *n >= 2
    {
        chua.push(format!(
            "Mã có hậu tố \"({n})\" (đơn thứ {n} cùng thửa đầu) — trang chưa giữ được hậu tố này nên Lưu thay đổi sẽ bị từ chối vì trùng mã \
             đơn đầu; sửa đơn này trên điện thoại."
        ));
    }
    let mut ra = Tu::default();
    ra.dat("o_nhap", V::Tu(o_nhap));
    ra.dat("ngay_don", ngay_tu(f)?);
    ra.dat("chua_chuyen", chua);
    Ok(ra)
}

/// Mẫu và dữ liệu của thân yêu cầu (DonForm.model_dump()).
pub fn than_don(than: &V) -> Kq<(&str, &Tu)> {
    let t = tu(than)?;
    Ok((chi_chu(lay_o(t, "mau")?)?, tu(lay_o(t, "du_lieu")?)?))
}
