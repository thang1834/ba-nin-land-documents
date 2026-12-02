//! POST /api/v1/tho/viec/{id}/ocr-xong (routers/tho.ocr_xong = may_tho.ap_ket_qua_ocr): máy thợ đang giữ việc OCR báo xong — trong CÙNG
//! giao dịch: phiên OCR của việc (`HS.lay_phien_ocr`: tạo nếu chưa có, manifest / tong_ket ghi khi khác bản đang có), Ép chạy lại thì dời
//! các bảng đang có thành `<tên>_cu_<giờ>.xlsx` (`cat_bang_cu`), áp thay đổi từng bảng rà soát (`ap_bang`: thêm dòng có ID mới; dòng sửa
//! so ba chiều theo từng ô — ô đổi chỉ ghi khi ô trên máy chủ vẫn bằng lúc dựng gói, không thì giữ của người khác), thư mục nguồn
//! (`HQ.ap_doi`), sự kiện + nhật ký `tho_ocr`, rồi báo xong như `viec.xong` (kết quả = `ket_qua` gửi lên + tóm tắt + `phien_ocr_id`).
//!
//! Thứ tự lệnh ghi như các lần flush của bản Python (lịch sử từng ô của `ra_soat_dong` do trigger ghi theo thứ tự đó): phiên, đổi tên
//! bảng cũ, rồi từng bảng — UPDATE theo id, INSERT theo thứ tự gửi —, hồ sơ quét (DELETE một câu, rồi tệp / dòng mới lần lượt), sự kiện,
//! nhật ký, việc. Cột chỉ ghi khi khác giá trị đang có theo `==` của Python (SQLAlchemy bỏ thuộc tính không đổi).
//!
//! Việc chia lô nhiều máy thợ (`tham_so.nhom` + `goc_lo` của đúng lần nhận): khóa phiên, gộp phần lô này đổi (bản gốc lúc dựng gói trong
//! kho tệp → bản lô gửi) vào bản đang có — `gop_ba_chieu` / `gop_tong_ket` (dict theo khóa, danh sách theo nội dung, số cộng phần đổi).
//!
//! Nguồn lịch sử / nhật ký là `ocr` bất kể thiết bị gọi (`lich_su.dat(phien, ai, nguon='ocr')`) — cả quản trị viên phiên web / app đang
//! giữ việc (khung tuyến ghi chỉ đặt `ocr` cho thiết bị máy thợ).
//!
//! Nhường Python trước lệnh ghi đầu tiên: bản gốc của lô không có trên đĩa (bản Python còn tìm trên Drive) / đọc không được,
//! `tham_so` thiếu / sai kiểu `ma_phien` / `don_vi` / `loai`, thân kiểu lỏng của pydantic (bảng, dòng, nguồn không đúng dạng), dòng mà
//! `RS.dong_tu_json` / `str()` của Python xử lý theo cách riêng (ngày viết lạ, ô vàng lạ, ID / mã hồ sơ / ghi chú / trạng thái không phải
//! chữ), dòng sửa thiếu `_id`, chữ dài hơn cột / có NUL, đường dẫn nguồn bản Python từ chối, tên bảng cũ quá dài, số của lô tràn i64 /
//! làm tròn đúng nửa. Nhường SAU khi đã ghi (giao dịch bỏ sạch — chỉ tốn số id của các bảng, bản Python làm lại từ đầu): dòng trên máy
//! chủ có `gia_tri` / `may` không phải dict, trạng thái / ghi chú kiểu lạ, giá trị gộp hay kết quả của việc không ghi được JSONB.

use std::collections::{HashMap, HashSet};

use hyper::StatusCode;
use loi::gia::V;
use loi::py;
use serde::Serialize;
use serde::ser::{SerializeMap, Serializer};
use sqlx::Row;

use super::nhap::{bang as bang_py, chuan_duong, cot_j, dict_tuy, jsonb, sach_sau, sai, tep_id};
use super::nhap_bang_ra_soat::{DongBang, may_tu_dong, tu_json};
use super::nhap_chung::vua_cot;
use super::viec::{Giu, dang_giu, phat_viec};
use super::{Ghi, NhatKy, TraLoi};
use crate::loi_api::{Kq, Loi};
use crate::tuyen::ban_do::json::{self as bj, J};
use crate::tuyen::ra_soat_dong::{STATUS_CHUA, STATUSES, gia_tri_tu_dong};

const LO: (i64, i64) = (i64::MIN, i64::MAX);

fn nhuong(vi: &'static str) -> Loi {
    Loi::Nhuong(vi)
}

// ------------------------------------------------------------------------------------------------------------ dòng bảng
/// Khóa của một ô ở dạng phẳng (`_phang`): ('t',) trạng thái, ('g',) ghi chú, ('c', cột) ô dữ liệu, ('m', khóa) phần máy ghi.
#[derive(Clone, PartialEq, Eq, Hash)]
enum K {
    T,
    G,
    C(Box<str>),
    M(Box<str>),
}

/// Dòng ở dạng phẳng, giữ thứ tự chèn như dict của Python.
#[derive(Clone, Default)]
struct Phang(Vec<(K, J)>);

impl Phang {
    fn moi(t: J, g: J, c: &J, m: &J) -> Self {
        let mut v = vec![(K::T, t), (K::G, g)];
        if let J::Tu(x) = c {
            v.extend(x.iter().map(|(k, x)| (K::C(k.clone()), x.clone())));
        }
        if let J::Tu(x) = m {
            v.extend(x.iter().map(|(k, x)| (K::M(k.clone()), x.clone())));
        }
        Self(v)
    }

    /// `d.get(k)`: không có và JSON null đều là None.
    fn lay(&self, k: &K) -> Option<&J> {
        self.0
            .iter()
            .find(|(x, _)| x == k)
            .map(|(_, v)| v)
            .filter(|v| !matches!(v, J::Rong))
    }

    fn dat(&mut self, k: &K, v: Option<J>) {
        let v = v.unwrap_or(J::Rong);
        match self.0.iter_mut().find(|(x, _)| x == k) {
            Some(o) => o.1 = v,
            None => self.0.push((k.clone(), v)),
        }
    }

    fn khoa(&self) -> impl Iterator<Item = &K> {
        self.0.iter().map(|(k, _)| k)
    }

    /// `_ve_ban_ghi`: cột `gia_tri` / `may` = các ô khác None của nhóm.
    fn nhom(&self, c: bool) -> J {
        J::Tu(
            self.0
                .iter()
                .filter_map(|(k, v)| match (k, c) {
                    (K::C(x), true) | (K::M(x), false) if !matches!(v, J::Rong) => Some((x.clone(), v.clone())),
                    _ => None,
                })
                .collect(),
        )
    }
}

/// `a == b` của Python với hai giá trị `d.get(k)`.
fn bang_o(a: Option<&J>, b: Option<&J>) -> Kq<bool> {
    match (a, b) {
        (None, None) => Ok(true),
        (Some(x), Some(y)) => bang_py(x, y),
        _ => Ok(false),
    }
}

/// Một dòng sau `RS.dong_tu_json`, đã tính phần `_phang_dong` và phần `ap_bang` cần (không còn `V` — qua được điểm chờ).
pub(super) struct Dong {
    phang: Phang,
    /// `_trang_thai`: J::Chu, J::Rong (thiếu / None), hay kiểu khác
    t: J,
    /// `s['_id']` của dòng sửa: Some(chữ), None khi `_id` là None
    id_sua: Option<Option<String>>,
    /// `str(d.get('_id') or '')`, `str(d.get('_ma_ho_so') or '').strip()` của dòng thêm
    id: String,
    ma: String,
    ghi_chu: String,
    gia_tri: J,
    may: J,
}

impl Dong {
    /// Dòng thêm sẽ ghi được như bản Python (lệnh ghi lỗi giữa chừng → 500): nhường khi chưa ghi gì.
    pub(super) fn kiem_them(&self) -> Kq<()> {
        if self.id.contains('\0') || self.ma.contains('\0') {
            return Err(nhuong("ID / mã hồ sơ của dòng thêm không phải chữ"));
        }
        vua_cot(&self.id, 300)?;
        vua_cot(&self.ma, 250)?;
        vua_cot(&self.ghi_chu, usize::MAX)?;
        jsonb(&self.gia_tri)?;
        jsonb(&self.may)?;
        Ok(())
    }
}

/// `d.get(k) or ''` rồi `str()`: falsy → ''; chữ → chính nó; kiểu khác → nhường.
fn chu_hoac_rong(v: Option<&V>, vi: &'static str) -> Kq<String> {
    match v {
        None => Ok(String::new()),
        Some(x) if !x.co() => Ok(String::new()),
        Some(V::Chu(s)) => Ok(s.clone()),
        Some(_) => Err(nhuong(vi)),
    }
}

pub(super) fn doc_dong(d: &J) -> Kq<Dong> {
    let (o, vang) = match tu_json(d)? {
        Ok(x) => x,
        Err(()) => {
            return Err(nhuong(
                "dòng bảng rà soát mà dong_tu_json của Python báo lỗi (KeyError / TypeError)",
            ));
        }
    };
    let t = match o.lay("_trang_thai") {
        None | Some(V::Rong) => J::Rong,
        Some(V::Chu(s)) => J::Chu(s.as_str().into()),
        Some(x) => J::tu_v(x).map_err(|_| nhuong("trạng thái dòng kiểu lạ"))?,
    };
    let id_sua = match o.lay("_id") {
        None => None,
        Some(V::Rong) => Some(None),
        Some(V::Chu(s)) => Some(Some(s.clone())),
        Some(_) => Some(Some(String::from("\0khac"))), // kiểu khác: chỉ nhường nếu là dòng sửa (kiểm ở chỗ dùng)
    };
    let id = match o.lay("_id") {
        Some(V::Chu(_)) | None | Some(V::Rong) => chu_hoac_rong(o.lay("_id"), "ID dòng không phải chữ")?,
        Some(x) if !x.co() => String::new(),
        Some(_) => String::from("\0khac"),
    };
    let ma = py::cat(&chu_hoac_rong(o.lay("_ma_ho_so"), "mã hồ sơ không phải chữ").unwrap_or_else(|_| String::from("\0khac"))).to_string();
    let ghi_chu = chu_hoac_rong(o.lay("_ghi_chu_kiem"), "ghi chú kiểu khác chữ")?;
    let gia_tri = J::tu_v(&gia_tri_tu_dong(&o)?)?;
    let may = may_tu_dong(&DongBang {
        o,
        vang,
        id: String::new(),
        ma_ho_so: String::new(),
    })?;
    let phang = Phang::moi(t.clone(), J::Chu(ghi_chu.as_str().into()), &gia_tri, &may);
    Ok(Dong {
        phang,
        t,
        id_sua,
        id,
        ma,
        ghi_chu,
        gia_tri,
        may,
    })
}

/// Một bảng gửi lên (`DoiBang`), các dòng đã đọc.
pub(super) struct BangVao {
    pub(super) ten: String,
    pub(super) them: Vec<Dong>,
    pub(super) sua: Vec<(Dong, Dong)>,
}

/// `list[dict]` của pydantic: không gửi → []; danh sách các dict; khác → nhường (422 của pydantic).
fn ds_dict<'a>(t: &'a [(Box<str>, J)], ten: &str) -> Kq<&'a [J]> {
    match t.iter().rev().find(|(k, _)| k.as_ref() == ten).map(|(_, v)| v) {
        None => Ok(&[]),
        Some(J::Ds(d)) if d.iter().all(|x| matches!(x, J::Tu(_))) => Ok(d),
        Some(_) => Err(nhuong("danh sách dòng kiểu lạ (pydantic báo 422)")),
    }
}

/// `MAU` của tên bảng: `ra_soat[\w.\-]*\.xlsx`, \w của Python gồm cả chữ Unicode — tên không phải ASCII thì nhường.
fn ten_bang_dung(ten: &str) -> Kq<bool> {
    if !ten.is_ascii() {
        return Err(nhuong("tên bảng có chữ ngoài ASCII (\\w Unicode của Python)"));
    }
    Ok(ten
        .strip_prefix("ra_soat")
        .and_then(|x| x.strip_suffix(".xlsx"))
        .is_some_and(|giua| giua.bytes().all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'.' | b'-')))
        && ten.chars().count() <= 200)
}

/// `vao.get('bang')`: → Ok(các bảng) hay Err(câu 422 của tên bảng sai — câu dừng của bản Python ở bảng đó).
fn doc_bang(tho: Option<&serde_json::value::RawValue>) -> Kq<Result<Vec<BangVao>, Loi>> {
    let Some(raw) = tho else { return Ok(Ok(Vec::new())) };
    let J::Tu(cac) = bj::doc(raw.get().as_bytes())? else {
        return Err(nhuong("bang không phải dict (pydantic báo 422)"));
    };
    let mut ra = Vec::with_capacity(cac.len());
    let mut doc = Vec::with_capacity(cac.len());
    for (ten, b) in &cac {
        let J::Tu(b) = b else {
            return Err(nhuong("DoiBang không phải dict"));
        };
        let them = ds_dict(b, "them")?;
        let sua = ds_dict(b, "sua")?;
        let mut cap = Vec::with_capacity(sua.len());
        for s in sua {
            let (Some(tr @ J::Tu(_)), Some(sa @ J::Tu(_))) = (s.lay("truoc"), s.lay("sau")) else {
                return Err(nhuong("SuaDong thiếu truoc / sau dict"));
            };
            cap.push((tr, sa));
        }
        doc.push((ten, them, cap));
    }
    // từng bảng theo thứ tự gửi: tên sai → 422 (bản Python dừng ở bảng đó, các bảng trước đã áp bị rollback)
    for (ten, them, sua) in doc {
        if !ten_bang_dung(ten)? {
            return Ok(Err(sai("Tên bảng rà soát phải dạng ra_soat….xlsx.", "bang")));
        }
        let them = them.iter().map(doc_dong).collect::<Kq<Vec<_>>>()?;
        let mut cap = Vec::with_capacity(sua.len());
        for (tr, sa) in sua {
            cap.push((doc_dong(tr)?, doc_dong(sa)?));
        }
        ra.push(BangVao {
            ten: ten.to_string(),
            them,
            sua: cap,
        });
    }
    // kiểm phần sẽ ghi (lệnh ghi Python lỗi giữa chừng → 500: nhường khi chưa ghi gì)
    for b in &ra {
        for d in &b.them {
            d.kiem_them()?;
        }
        for (tr, sa) in &b.sua {
            match &sa.id_sua {
                None => return Err(nhuong("dòng sửa thiếu _id (KeyError của Python)")),
                Some(Some(x)) if x.starts_with('\0') => return Err(nhuong("_id dòng sửa không phải chữ")),
                _ => {}
            }
            // trạng thái mới phải là chữ (cột NOT NULL, String(20)) khi có thể được ghi
            match &sa.t {
                J::Chu(s) => vua_cot(s, 20)?,
                x if !bang_py(x, &tr.t)? => return Err(nhuong("trạng thái mới không phải chữ")),
                _ => {}
            }
            vua_cot(&sa.ghi_chu, usize::MAX)?;
            jsonb(&sa.gia_tri)?;
            jsonb(&sa.may)?;
        }
    }
    Ok(Ok(ra))
}

// ------------------------------------------------------------------------------------------------------------ nguồn
struct TepNguon {
    duong: String,
    sha: String,
    co: i64,
}

/// `DoiNguon`: {bo: [TepNguon], them: [TepNguon]}; kiểu lỏng / sai → nhường (422 của pydantic).
fn doc_nguon(tho: Option<&serde_json::value::RawValue>) -> Kq<(Vec<TepNguon>, Vec<TepNguon>)> {
    let Some(raw) = tho else { return Ok((Vec::new(), Vec::new())) };
    let J::Tu(n) = bj::doc(raw.get().as_bytes())? else {
        return Err(nhuong("nguon không phải dict"));
    };
    let ds = |ten: &str| -> Kq<Vec<TepNguon>> {
        let Some(v) = n.iter().rev().find(|(k, _)| k.as_ref() == ten).map(|(_, v)| v) else {
            return Ok(Vec::new());
        };
        let J::Ds(d) = v else {
            return Err(nhuong("danh sách tệp nguồn kiểu lạ"));
        };
        d.iter()
            .map(|x| {
                let (Some(J::Chu(duong)), Some(J::Chu(sha))) = (x.lay("duong"), x.lay("sha256")) else {
                    return Err(nhuong("TepNguon thiếu / sai kiểu duong / sha256"));
                };
                let so = duong.chars().count();
                if !(1..=600).contains(&so) || sha.len() != 64 || !sha.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) {
                    return Err(nhuong("TepNguon sai ràng buộc"));
                }
                let co = match x.lay("co") {
                    None => 0,
                    Some(J::So(c)) if *c >= 0 => *c,
                    Some(_) => return Err(nhuong("co kiểu lạ / âm")),
                };
                Ok(TepNguon {
                    duong: duong.to_string(),
                    sha: sha.to_string(),
                    co,
                })
            })
            .collect()
    };
    Ok((ds("bo")?, ds("them")?))
}

// ------------------------------------------------------------------------------------------------------------ việc chia lô
/// `_goc_lo`: bản gốc manifest / tong_ket của lô (`ghi_goc_lo` cất vào kho tệp lúc dựng gói) → dict, hoặc None (việc không chia lô, gói
/// của lần nhận khác, chưa đặt kho tệp, `sha256` thiếu / sai dạng). Tệp không có trên đĩa (bản Python còn tải từ Drive) hay JSON đọc
/// không được / không phải dict → nhường.
async fn goc_lo(g: &mut Ghi<'_>, ts: &J, lan_nhan: i64) -> Kq<Option<J>> {
    let Some(kho) = g.app.cau_hinh.kho_tep.clone() else {
        return Ok(None);
    };
    if !matches!(ts.lay("nhom"), Some(J::Ds(_))) {
        return Ok(None);
    }
    let gl = match ts.lay("goc_lo") {
        None => return Ok(None),
        Some(x) if !x.v().co() => return Ok(None),
        Some(x @ J::Tu(_)) => x,
        Some(_) => return Err(nhuong("tham_so.goc_lo không phải dict")),
    };
    match gl.lay("lan_nhan") {
        Some(x) if bang_py(x, &J::So(lan_nhan))? => {}
        _ => return Ok(None),
    }
    let Some(J::Chu(sha)) = gl.lay("sha256") else { return Ok(None) };
    let Ok(duong) = super::kho::duong(&kho, sha) else { return Ok(None) };
    let noi_dung = tokio::fs::read(&duong)
        .await
        .map_err(|_| nhuong("bản gốc của lô không có trên đĩa (Python còn tìm trên Drive)"))?;
    match bj::doc(&noi_dung) {
        Ok(x @ J::Tu(_)) => Ok(Some(x)),
        _ => Err(nhuong("bản gốc của lô đọc không được / không phải dict")),
    }
}

fn khong_rong(x: J) -> Option<J> {
    (!matches!(x, J::Rong)).then_some(x)
}

/// `json.dumps(x, sort_keys=True)` dùng làm khóa so phần tử danh sách: chỉ cần hai giá trị cùng khóa khi và chỉ khi bản Python cùng chữ.
fn khoa_ds(x: &J) -> Kq<Vec<u8>> {
    fn xep(x: &J) -> J {
        match x {
            J::Tu(t) => {
                let mut t: Vec<(Box<str>, J)> = t.iter().map(|(k, v)| (k.clone(), xep(v))).collect();
                t.sort_by(|a, b| a.0.cmp(&b.0));
                J::Tu(t)
            }
            J::Ds(d) => J::Ds(d.iter().map(xep).collect()),
            x => x.clone(),
        }
    }
    bj::in_ra(&xep(x).v())
}

fn la_so(x: &J) -> bool {
    matches!(x, J::So(_) | J::Thuc(_))
}

/// `round(x, 1)` của Python (làm tròn số nhị phân đúng giá trị, nửa về chẵn): trường hợp đúng nửa (x·10 = n + ½) thì nhường.
fn lam_tron_1(x: f64) -> Kq<f64> {
    if !x.is_finite() {
        return Err(nhuong("số thực vô hạn"));
    }
    let muoi = x * 10.0;
    if (muoi - muoi.trunc()).abs() == 0.5 {
        return Err(nhuong("làm tròn đúng nửa (round của Python)"));
    }
    format!("{x:.1}").parse().map_err(|_| nhuong("số thực lạ"))
}

/// `gop_ba_chieu(goc, cua_lo, hien)` (J::Rong = None).
fn gop_ba_chieu(goc: &J, lo: &J, hien: &J) -> Kq<J> {
    if bang_py(lo, goc)? {
        return Ok(hien.clone());
    }
    if bang_py(hien, goc)? {
        return Ok(lo.clone());
    }
    match (lo, hien, goc) {
        (J::Tu(l), J::Tu(h), J::Tu(_) | J::Rong) => {
            let g: &[(Box<str>, J)] = if let J::Tu(x) = goc { x } else { &[] };
            fn lay<'a>(t: &'a [(Box<str>, J)], k: &str) -> Option<&'a J> {
                t.iter().find(|(x, _)| x.as_ref() == k).map(|(_, v)| v)
            }
            let mut out = h.clone();
            let mut khoa: Vec<&Box<str>> = g.iter().map(|(k, _)| k).collect();
            khoa.extend(l.iter().map(|(k, _)| k).filter(|k| lay(g, k).is_none()));
            let rong = J::Rong;
            for k in khoa {
                let (gk, lk) = (lay(g, k), lay(l, k));
                if let (Some(a), Some(b)) = (gk, lk)
                    && bang_py(b, a)?
                {
                    continue;
                }
                match lk {
                    None => out.retain(|(x, _)| x != k),
                    Some(b) => {
                        let moi = gop_ba_chieu(gk.unwrap_or(&rong), b, lay(h, k).unwrap_or(&rong))?;
                        match out.iter_mut().find(|(x, _)| x == k) {
                            Some(o) => o.1 = moi,
                            None => out.push((k.clone(), moi)),
                        }
                    }
                }
            }
            Ok(J::Tu(out))
        }
        (J::Ds(l), J::Ds(h), J::Ds(_) | J::Rong) => {
            let g: &[J] = if let J::Ds(x) = goc { x } else { &[] };
            let k_goc: HashSet<Vec<u8>> = g.iter().map(khoa_ds).collect::<Kq<_>>()?;
            let k_lo: HashSet<Vec<u8>> = l.iter().map(khoa_ds).collect::<Kq<_>>()?;
            let mut out = Vec::new();
            for x in h {
                let k = khoa_ds(x)?;
                if !(k_goc.contains(&k) && !k_lo.contains(&k)) {
                    out.push(x.clone());
                }
            }
            let co: HashSet<Vec<u8>> = out.iter().map(khoa_ds).collect::<Kq<_>>()?;
            for x in l {
                let k = khoa_ds(x)?;
                if !k_goc.contains(&k) && !co.contains(&k) {
                    out.push(x.clone());
                }
            }
            Ok(J::Ds(out))
        }
        (l, h, g) if la_so(l) && [h, g].iter().all(|x| matches!(x, J::Rong) || la_so(x)) => {
            // (hien or 0) + cua_lo - (goc or 0): số bằng 0 (cả 0.0) thành số nguyên 0
            let hoac_0 = |x: &J| match x {
                J::Thuc(f) if *f != 0.0 => J::Thuc(*f),
                J::So(n) => J::So(*n),
                _ => J::So(0),
            };
            let cong = |a: J, b: &J, tru: bool| -> Kq<J> {
                Ok(match (a, b) {
                    (J::So(x), J::So(y)) => {
                        let r = if tru { x.checked_sub(*y) } else { x.checked_add(*y) };
                        J::So(r.ok_or_else(|| nhuong("số nguyên tràn i64"))?)
                    }
                    (a, b) => {
                        let f = |x: &J| match x {
                            J::So(n) => *n as f64,
                            J::Thuc(f) => *f,
                            _ => 0.0,
                        };
                        J::Thuc(if tru { f(&a) - f(b) } else { f(&a) + f(b) })
                    }
                })
            };
            let kq = cong(cong(hoac_0(h), l, false)?, &hoac_0(g), true)?;
            Ok(match kq {
                J::Thuc(f) => J::Thuc(lam_tron_1(f)?),
                x => x,
            })
        }
        _ => Ok(lo.clone()),
    }
}

/// `gop_tong_ket`: gop_ba_chieu, giữ giờ OCR bắt đầu sớm nhất / kết thúc muộn nhất của các lô.
fn gop_tong_ket(goc: &J, lo: &J, hien: &J) -> Kq<J> {
    let mut out = gop_ba_chieu(goc, lo, hien)?;
    if let (J::Tu(o), J::Tu(_), J::Tu(_)) = (&mut out, hien, lo) {
        for (k, nho) in [("ocr_bat_dau", true), ("ocr_ket_thuc", false)] {
            let gt: Vec<&str> = [hien.lay(k), lo.lay(k)]
                .into_iter()
                .filter_map(|x| match x {
                    Some(J::Chu(s)) if !s.is_empty() => Some(s.as_ref()),
                    _ => None,
                })
                .collect();
            let chon = if nho { gt.iter().min() } else { gt.iter().max() };
            if let Some(c) = chon {
                let c = J::Chu((*c).into());
                match o.iter_mut().find(|(x, _)| x.as_ref() == k) {
                    Some(v) => v.1 = c,
                    None => o.push((k.into(), c)),
                }
            }
        }
    }
    Ok(out)
}

// ------------------------------------------------------------------------------------------------------------ trả lời / nhật ký
#[derive(Serialize)]
pub(super) struct Dem {
    them: i64,
    sua: i64,
    giu_cua_nguoi_khac: i64,
}

#[derive(Serialize)]
struct DemNguon {
    bo: i64,
    them: i64,
    giu_cua_nguoi_khac: i64,
}

/// [(khóa, giá trị)] ghi ra dict JSON theo đúng thứ tự.
struct Cac<'a, T>(&'a [(String, T)]);

impl<T: Serialize> Serialize for Cac<'_, T> {
    fn serialize<S: Serializer>(&self, s: S) -> Result<S::Ok, S::Error> {
        let mut m = s.serialize_map(Some(self.0.len()))?;
        for (k, v) in self.0 {
            m.serialize_entry(k, v)?;
        }
        m.end()
    }
}

#[derive(Serialize)]
struct Tom<'a> {
    phien: &'a str,
    bang: Cac<'a, Dem>,
    cat_bang_cu: Cac<'a, String>,
    #[serde(skip_serializing_if = "Option::is_none")]
    nguon: Option<&'a DemNguon>,
}

// ------------------------------------------------------------------------------------------------------------ tuyến
pub async fn ocr_xong(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    #[derive(Serialize)]
    struct SuKienBang<'a> {
        phien_ocr_id: i64,
        phien: &'a str,
        viec_id: i64,
        bang: Cac<'a, Dem>,
        cat_bang_cu: Cac<'a, String>,
    }
    #[derive(Serialize)]
    struct SuKienNguon<'a> {
        loai: &'a str,
        don_vi: &'a str,
        #[serde(flatten)]
        dem: &'a DemNguon,
    }
    g.ai.chi_admin()?;
    let id = g.id()?;
    let mut lap = g.doc_khoa_lap()?;
    let mut t = g.than()?;
    let lan_nhan = t.so("lan_nhan", LO.0, LO.1);
    let lan_nhan = t.bat_buoc("lan_nhan", lan_nhan);
    let manifest = dict_tuy(&t, "manifest")?;
    let tong_ket = dict_tuy(&t, "tong_ket")?;
    let co = t.co_khong("thay_bang");
    let thay_bang = t.mac_dinh("thay_bang", co, false);
    let bang = doc_bang(t.tho_gt("bang"))?;
    let (bo, them_nguon) = doc_nguon(t.tho_gt("nguon"))?;
    let ket_qua = match t.tho_gt("ket_qua").map(|v| bj::doc(v.get().as_bytes())).transpose()? {
        None => Vec::new(),
        Some(J::Tu(x)) => x,
        Some(_) => return Err(nhuong("ket_qua không phải dict (pydantic báo 422)")),
    };
    t.xong()?;
    if let Some(cu) = g.lap_lai(&mut lap).await? {
        return Ok(cu);
    }
    // lich_su.dat(phien, ai, nguon='ocr'): mọi thiết bị, không chỉ máy thợ
    sqlx::query("SELECT set_config('banin.nguon', 'ocr', true)")
        .execute(&mut *g.kn)
        .await?;
    let v = match dang_giu(g, id, lan_nhan).await? {
        Giu::Co(v) => v,
        Giu::Mat(tl) => return Ok(tl),
    };
    // ---- mọi chỗ nhường / lỗi trước lệnh ghi đầu tiên
    let ts = match v.tham_so.as_deref().map(|x| bj::doc(x.get().as_bytes())).transpose()? {
        None | Some(J::Rong) => J::Tu(Vec::new()),
        Some(x @ J::Tu(_)) => x,
        Some(J::Ds(d)) if d.is_empty() => J::Tu(Vec::new()),
        Some(_) => return Err(nhuong("tham_so của việc không phải dict")),
    };
    let (mut manifest, mut tong_ket) = (manifest, tong_ket);
    if let (Some(goc), Some(po_lo)) = (goc_lo(g, &ts, lan_nhan).await?, v.phien_ocr_id) {
        // một lô của việc chia nhiều máy thợ: khóa phiên (các lô báo xong lần lượt), gộp phần lô này đổi vào bản đang có
        let r = sqlx::query("SELECT manifest::text AS manifest, tong_ket::text AS tong_ket FROM phien_ocr WHERE id = $1 FOR UPDATE")
            .bind(po_lo)
            .fetch_optional(&mut *g.kn)
            .await?
            .ok_or_else(|| nhuong("phiên của việc không còn (scalar_one của Python)"))?;
        let rong = J::Rong;
        let (hien_m, hien_t) = (cot_j(&r, "manifest")?, cot_j(&r, "tong_ket")?);
        if let Some(mf @ J::Tu(_)) = &manifest {
            manifest = khong_rong(gop_ba_chieu(
                goc.lay("manifest").unwrap_or(&rong),
                mf,
                hien_m.as_ref().unwrap_or(&rong),
            )?);
        }
        if let Some(tk @ J::Tu(_)) = &tong_ket {
            let gt = goc.lay("tong_ket").unwrap_or(&rong);
            // lô không đổi tong_ket: bản Python sửa giờ OCR ngay trên dict của phiên (cùng đối tượng) — SQLAlchemy không thấy, không ghi
            tong_ket = if bang_py(tk, gt)? {
                None
            } else {
                khong_rong(gop_tong_ket(gt, tk, hien_t.as_ref().unwrap_or(&rong))?)
            };
        }
        // lay_phien_ocr chỉ ghi khi là dict
        manifest = manifest.filter(|x| matches!(x, J::Tu(_)));
        tong_ket = tong_ket.filter(|x| matches!(x, J::Tu(_)));
    }
    let Some(J::Chu(ma_phien)) = ts.lay("ma_phien") else {
        return Err(nhuong("tham_so thiếu ma_phien / không phải chữ"));
    };
    let ma_phien = ma_phien.to_string();
    vua_cot(&ma_phien, 120)?;
    let manifest = manifest.map(|x| sach_sau(&x)).map(|x| jsonb(&x).map(|s| (x, s))).transpose()?;
    let tong_ket = tong_ket.map(|x| sach_sau(&x)).map(|x| jsonb(&x).map(|s| (x, s))).transpose()?;
    let co_nguon = !bo.is_empty() || !them_nguon.is_empty();
    let (loai_nguon, don_vi) = if co_nguon {
        let loai = match ts.lay("loai") {
            None | Some(J::Rong) => "gcn".to_string(),
            Some(J::Chu(s)) if s.is_empty() => "gcn".to_string(),
            Some(J::Chu(s)) => s.to_string(),
            Some(_) => return Err(nhuong("tham_so.loai không phải chữ")),
        };
        let Some(J::Chu(dv)) = ts.lay("don_vi") else {
            return Err(nhuong("tham_so thiếu don_vi / không phải chữ"));
        };
        vua_cot(&loai, 10)?;
        vua_cot(dv, 200)?;
        (loai, dv.to_string())
    } else {
        (String::new(), String::new())
    };
    let bo = bo
        .into_iter()
        .map(|x| {
            Ok(TepNguon {
                duong: chuan_duong(&x.duong)?,
                ..x
            })
        })
        .collect::<Kq<Vec<_>>>()?;
    let them_nguon = them_nguon
        .into_iter()
        .map(|x| {
            Ok(TepNguon {
                duong: chuan_duong(&x.duong)?,
                ..x
            })
        })
        .collect::<Kq<Vec<_>>>()?;
    jsonb(&J::Tu(ket_qua.clone()))?;
    // phiên đang có (đọc trước): Ép chạy lại thì tên mới của bảng cũ phải vừa cột
    let co_po =
        sqlx::query("SELECT id, manifest::text AS manifest, tong_ket::text AS tong_ket FROM phien_ocr WHERE dia_ban_id = $1 AND ma = $2")
            .bind(v.dia_ban_id)
            .bind(&ma_phien)
            .fetch_optional(&mut *g.kn)
            .await?;
    let gio = chrono::Local::now().format("%Y%m%d_%H%M%S").to_string();
    let mut cat: Vec<(String, String)> = Vec::new();
    if let (true, Some(r)) = (thay_bang, &co_po) {
        let po_id: i64 = r.try_get("id")?;
        let mut ten: Vec<String> = sqlx::query_scalar("SELECT DISTINCT bang FROM ra_soat_dong WHERE phien_ocr_id = $1")
            .bind(po_id)
            .fetch_all(&mut *g.kn)
            .await?;
        ten.sort_by(|a, b| (a.as_str() != "ra_soat.xlsx", a).cmp(&(b.as_str() != "ra_soat.xlsx", b)));
        for b in ten.into_iter().filter(|b| !b.contains("_cu_")) {
            let n = b.chars().count();
            let goc: String = b.chars().take(n.saturating_sub(5)).collect();
            let moi = format!("{goc}_cu_{gio}.xlsx");
            vua_cot(&moi, 200)?;
            cat.push((b, moi));
        }
    }
    let bang = bang?; // tên bảng sai → 422 (sau 409 mat_viec, như bản Python)
    // ---- HS.lay_phien_ocr
    let (po_id, hien) = match &co_po {
        Some(r) => (r.try_get::<i64, _>("id")?, [cot_j(r, "manifest")?, cot_j(r, "tong_ket")?]),
        None => {
            let id: i64 = sqlx::query_scalar("INSERT INTO phien_ocr (dia_ban_id, ma) VALUES ($1, $2) RETURNING id")
                .bind(v.dia_ban_id)
                .bind(&ma_phien)
                .fetch_one(&mut *g.kn)
                .await?;
            (id, [None, None])
        }
    };
    let mut doi: [Option<&str>; 2] = [None, None];
    for (i, nd) in [&manifest, &tong_ket].into_iter().enumerate() {
        if let Some((x, s)) = nd {
            let giong = match &hien[i] {
                Some(c) => bang_py(c, x)?,
                None => false,
            };
            if !giong {
                doi[i] = Some(s.as_str());
            }
        }
    }
    if doi.iter().any(Option::is_some) {
        sqlx::query(
            "UPDATE phien_ocr SET manifest = CASE WHEN $2 THEN $3::jsonb ELSE manifest END,
                    tong_ket = CASE WHEN $4 THEN $5::jsonb ELSE tong_ket END WHERE id = $1",
        )
        .bind(po_id)
        .bind(doi[0].is_some())
        .bind(doi[0])
        .bind(doi[1].is_some())
        .bind(doi[1])
        .execute(&mut *g.kn)
        .await?;
    }
    // ---- cat_bang_cu
    for (cu, moi) in &cat {
        sqlx::query("UPDATE ra_soat_dong SET bang = $3 WHERE phien_ocr_id = $1 AND bang = $2")
            .bind(po_id)
            .bind(cu)
            .bind(moi)
            .execute(&mut *g.kn)
            .await?;
    }
    // ---- ap_bang từng bảng
    let mut tom_bang: Vec<(String, Dem)> = Vec::with_capacity(bang.len());
    for b in &bang {
        let dem = ap_bang(g, po_id, b).await?;
        tom_bang.push((b.ten.clone(), dem));
    }
    // ---- HQ.ap_doi
    let dem_nguon = if co_nguon {
        let dem = ap_doi(g, v.dia_ban_id, &loai_nguon, &don_vi, &bo, &them_nguon).await?;
        let sk = SuKienNguon {
            loai: &loai_nguon,
            don_vi: &don_vi,
            dem: &dem,
        };
        g.phat("sua", "ho_so_quet", v.dia_ban_id, v.dia_ban_id, &sk).await?;
        Some(dem)
    } else {
        None
    };
    if !tom_bang.is_empty() || !cat.is_empty() {
        let sk = SuKienBang {
            phien_ocr_id: po_id,
            phien: &ma_phien,
            viec_id: v.id,
            bang: Cac(&tom_bang),
            cat_bang_cu: Cac(&cat),
        };
        g.phat("nhap", "ra_soat_bang", po_id, v.dia_ban_id, &sk).await?;
    }
    let tom = Tom {
        phien: &ma_phien,
        bang: Cac(&tom_bang),
        cat_bang_cu: Cac(&cat),
        nguon: dem_nguon.as_ref(),
    };
    g.nhat_ky(NhatKy {
        hanh_dong: "tho_ocr",
        doi_tuong: "phien_ocr",
        doi_tuong_id: Some(po_id.to_string()),
        truoc: None::<super::Rong>,
        sau: Some(&tom),
        dia_ban_id: Some(v.dia_ban_id),
    })
    .await?;
    // ---- V.xong: {**ket_qua, **tom, 'phien_ocr_id': po.id}
    let J::Tu(tom_j) = bj::doc(
        serde_json::to_string(&tom)
            .map_err(|_| nhuong("tóm tắt không ghi ra JSON được"))?
            .as_bytes(),
    )?
    else {
        return Err(nhuong("tóm tắt không phải dict"));
    };
    let mut kq = ket_qua;
    for (k, x) in tom_j.into_iter().chain([("phien_ocr_id".into(), J::So(po_id))]) {
        match kq.iter_mut().find(|(c, _)| *c == k) {
            Some(o) => o.1 = x,
            None => kq.push((k, x)),
        }
    }
    let kq = jsonb(&J::Tu(kq))?;
    sqlx::query(concat!(
        "UPDATE viec SET trang_thai = 'xong', tien_do = 100, xong_luc = now(), han_thue = NULL, ket_qua = $2::jsonb,
                phien_ocr_id = COALESCE(phien_ocr_id, $3), ",
        "nhat_ky_truc_tiep = CASE WHEN nhat_ky_truc_tiep IS NULL THEN NULL ELSE 'null'::jsonb END",
        " WHERE id = $1"
    ))
    .bind(id)
    .bind(kq)
    .bind(po_id)
    .execute(&mut *g.kn)
    .await?;
    let v = phat_viec(g, id, "sua").await?;
    g.tra_lap(&lap, StatusCode::OK, &v).await
}

/// `ap_bang`: dòng sửa so ba chiều theo ô (UPDATE theo id), rồi dòng thêm có ID chưa có (INSERT theo thứ tự gửi).
pub(super) async fn ap_bang(g: &mut Ghi<'_>, po_id: i64, b: &BangVao) -> Kq<Dem> {
    let mut kq = Dem {
        them: 0,
        sua: 0,
        giu_cua_nguoi_khac: 0,
    };
    if !b.sua.is_empty() {
        // theo_id = {s['_id']: (t, s)} — ID lặp thì cặp sau thắng; ID None không khớp dòng nào
        let mut theo_id: HashMap<&str, (&Dong, &Dong)> = HashMap::new();
        for (tr, sa) in &b.sua {
            if let Some(Some(x)) = &sa.id_sua {
                theo_id.insert(x.as_str(), (tr, sa));
            }
        }
        let ids: Vec<&str> = theo_id.keys().copied().collect();
        let rows = sqlx::query(
            "SELECT id, ma_dong, trang_thai, ghi_chu, gia_tri::text AS gia_tri, may::text AS may FROM ra_soat_dong
              WHERE phien_ocr_id = $1 AND bang = $2 AND ma_dong = ANY($3) ORDER BY id FOR UPDATE",
        )
        .bind(po_id)
        .bind(&b.ten)
        .bind(&ids)
        .fetch_all(&mut *g.kn)
        .await?;
        for r in &rows {
            let ma_dong: String = r.try_get("ma_dong")?;
            let Some((tr, sa)) = theo_id.get(ma_dong.as_str()) else { continue };
            let trang_thai: String = r.try_get("trang_thai")?;
            let ghi_chu: Option<String> = r.try_get("ghi_chu")?;
            let gia_tri = cot_j(r, "gia_tri")?;
            let may = cot_j(r, "may")?;
            if [&gia_tri, &may].iter().any(|x| !matches!(x, None | Some(J::Tu(_)))) {
                return Err(nhuong("cột gia_tri / may của dòng không phải dict"));
            }
            let rong = J::Tu(Vec::new());
            let mut hien = Phang::moi(
                J::Chu(trang_thai.as_str().into()),
                J::Chu(ghi_chu.clone().unwrap_or_default().into()),
                gia_tri.as_ref().unwrap_or(&rong),
                may.as_ref().unwrap_or(&rong),
            );
            let mut khoa: Vec<&K> = tr.phang.khoa().collect();
            let mut thay = HashSet::new();
            khoa.retain(|k| thay.insert(*k));
            khoa.extend(sa.phang.khoa().filter(|k| thay.insert(*k)));
            let mut doi = false;
            for k in khoa {
                let (a, s) = (tr.phang.lay(k), sa.phang.lay(k));
                if bang_o(a, s)? {
                    continue;
                }
                let h = hien.lay(k);
                if bang_o(h, a)? {
                    hien.dat(k, s.cloned());
                    doi = true;
                } else if !bang_o(h, s)? {
                    kq.giu_cua_nguoi_khac += 1;
                }
            }
            if !doi {
                continue;
            }
            // _ve_ban_ghi: chỉ cột khác giá trị đang có (== của Python) mới ghi
            let tt_moi = match hien.lay(&K::T) {
                Some(J::Chu(s)) => s.to_string(),
                _ => return Err(nhuong("trạng thái dòng thành None")),
            };
            let gc_moi = match hien.lay(&K::G) {
                Some(J::Chu(s)) => s.to_string(),
                None => String::new(),
                _ => return Err(nhuong("ghi chú dòng kiểu lạ")),
            };
            let (gt_moi, may_moi) = (hien.nhom(true), hien.nhom(false));
            let doi_gt = match &gia_tri {
                Some(c) => !bang_py(c, &gt_moi)?,
                None => true,
            };
            let doi_may = match &may {
                Some(c) => !bang_py(c, &may_moi)?,
                None => true,
            };
            let gt_s = doi_gt.then(|| jsonb(&gt_moi)).transpose()?;
            let may_s = doi_may.then(|| jsonb(&may_moi)).transpose()?;
            let id: i64 = r.try_get("id")?;
            sqlx::query(
                "UPDATE ra_soat_dong SET trang_thai = CASE WHEN $2 THEN $3 ELSE trang_thai END,
                        ghi_chu = CASE WHEN $4 THEN $5 ELSE ghi_chu END,
                        gia_tri = CASE WHEN $6 THEN $7::jsonb ELSE gia_tri END,
                        may = CASE WHEN $8 THEN $9::jsonb ELSE may END,
                        phien_ban = phien_ban + 1, sua_luc = now() WHERE id = $1",
            )
            .bind(id)
            .bind(tt_moi != trang_thai)
            .bind(&tt_moi)
            .bind(ghi_chu.as_deref() != Some(gc_moi.as_str()))
            .bind(&gc_moi)
            .bind(doi_gt)
            .bind(gt_s)
            .bind(doi_may)
            .bind(may_s)
            .execute(&mut *g.kn)
            .await?;
            kq.sua += 1;
        }
    }
    if !b.them.is_empty() {
        let mut da_co: HashSet<String> = sqlx::query_scalar("SELECT ma_dong FROM ra_soat_dong WHERE phien_ocr_id = $1 AND bang = $2")
            .bind(po_id)
            .bind(&b.ten)
            .fetch_all(&mut *g.kn)
            .await?
            .into_iter()
            .collect();
        for d in &b.them {
            if d.id.is_empty() || d.ma.is_empty() || da_co.contains(&d.id) {
                continue;
            }
            let tt = match &d.t {
                J::Chu(s) if STATUSES.contains(&s.as_ref()) => s.to_string(),
                _ => STATUS_CHUA.to_string(),
            };
            sqlx::query(
                "INSERT INTO ra_soat_dong (phien_ocr_id, bang, ma_dong, ma_ho_so, trang_thai, ghi_chu, gia_tri, may)
                 VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8::jsonb)",
            )
            .bind(po_id)
            .bind(&b.ten)
            .bind(&d.id)
            .bind(&d.ma)
            .bind(&tt)
            .bind(&d.ghi_chu)
            .bind(jsonb(&d.gia_tri)?)
            .bind(jsonb(&d.may)?)
            .execute(&mut *g.kn)
            .await?;
            da_co.insert(d.id.clone());
            kq.them += 1;
        }
    }
    Ok(kq)
}

/// `HQ.ap_doi`: dòng bỏ chỉ xóa khi vẫn trỏ đúng tệp lúc dựng; đường dẫn thêm đã có thì giữ bản đang có.
async fn ap_doi(g: &mut Ghi<'_>, dia_ban_id: i64, loai: &str, don_vi: &str, bo: &[TepNguon], them: &[TepNguon]) -> Kq<DemNguon> {
    let rows = sqlx::query("SELECT id, duong, tep_id FROM ho_so_quet WHERE dia_ban_id = $1 AND loai = $2 AND don_vi = $3 FOR UPDATE")
        .bind(dia_ban_id)
        .bind(loai)
        .bind(don_vi)
        .fetch_all(&mut *g.kn)
        .await?;
    let mut hien: HashMap<String, (i64, i64)> = HashMap::new();
    for r in &rows {
        hien.insert(r.try_get("duong")?, (r.try_get("id")?, r.try_get("tep_id")?));
    }
    let tep_ids: Vec<i64> = hien.values().map(|x| x.1).collect();
    let sha_cua: HashMap<i64, String> = sqlx::query_as::<_, (i64, String)>("SELECT id, sha256 FROM tep WHERE id = ANY($1)")
        .bind(&tep_ids)
        .fetch_all(&mut *g.kn)
        .await?
        .into_iter()
        .collect();
    let mut kq = DemNguon {
        bo: 0,
        them: 0,
        giu_cua_nguoi_khac: 0,
    };
    let mut xoa: Vec<i64> = Vec::new();
    for x in bo {
        let Some(&(hid, tid)) = hien.get(&x.duong) else { continue };
        if sha_cua.get(&tid) == Some(&x.sha) {
            xoa.push(hid);
            hien.remove(&x.duong);
        } else {
            kq.giu_cua_nguoi_khac += 1;
        }
    }
    if !xoa.is_empty() {
        sqlx::query("DELETE FROM ho_so_quet WHERE id = ANY($1)")
            .bind(&xoa)
            .execute(&mut *g.kn)
            .await?;
        kq.bo = i64::try_from(xoa.len()).unwrap_or(i64::MAX);
    }
    for x in them {
        if let Some(&(_, tid)) = hien.get(&x.duong) {
            if sha_cua.get(&tid) != Some(&x.sha) {
                kq.giu_cua_nguoi_khac += 1;
            }
            continue;
        }
        let tid = tep_id(g, &x.sha, x.co).await?;
        let hid: i64 = sqlx::query_scalar(
            "INSERT INTO ho_so_quet (dia_ban_id, loai, don_vi, duong, tep_id, nguoi_tao_id) VALUES ($1, $2, $3, $4, $5, $6) RETURNING id",
        )
        .bind(dia_ban_id)
        .bind(loai)
        .bind(don_vi)
        .bind(&x.duong)
        .bind(tid)
        .bind(g.ai.nguoi_id)
        .fetch_one(&mut *g.kn)
        .await?;
        hien.insert(x.duong.clone(), (hid, tid));
        kq.them += 1;
    }
    Ok(kq)
}
