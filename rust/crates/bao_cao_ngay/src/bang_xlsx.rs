//! Cầu crate `xlsx` ↔ mô hình [`crate::bang::So`] của báo cáo ngày (lệnh `banin bao-cao-ngay`, cửa máy chủ `may_chu`): dựng mô hình
//! từ file như `openpyxl.load_workbook` thấy (giá trị, kiểu ô — phông / nền / định dạng số / canh / viền / khóa, ô bị gộp, vùng gộp), và
//! áp danh sách `bang::Sua` vào file bằng các lệnh của crate `xlsx` cùng nghĩa lệnh openpyxl (`Sua::Kieu` thay nguyên thành phần, như
//! `cell.font = Font(…)`). Chỗ không chắc làm trùng → `Loi::KhongChac` (nơi gọi nhường bản Python).

use std::collections::{BTreeSet, HashMap};

use crate::bang::{self as b, Canh, GiaTri as G, Kieu as K, Nen, Phong, Sua, Vien};
use loi::{Kq, Loi};
use xlsx::xml::{Nut, The};
use xlsx::{GiaTri, Kieu, Luc, Sheet, So, Vung};

fn kc<T>(s: &'static str) -> Kq<T> {
    Err(Loi::KhongChac(s))
}

fn x<T>(r: xlsx::Kq<T>) -> Kq<T> {
    r.map_err(|_| Loi::KhongChac("thư viện xlsx báo lỗi"))
}

// ---------------------------------------------------------------- đọc
/// `<b/>`, `<b val="1"/>` → đúng; `val="0"` / "false" → sai
fn co(t: Option<&The>) -> Option<bool> {
    t.map(|t| !matches!(t.lay("val"), Some("0" | "false")))
}

fn phong(t: &The) -> Phong {
    let val = |ten: &str| t.con(ten).and_then(|x| x.lay("val")).map(str::to_string);
    Phong {
        ten: val("name"),
        co: val("sz").and_then(|s| s.parse().ok()),
        dam: Some(co(t.con("b")).unwrap_or(false)),
        mau: t.con("color").and_then(|c| c.lay("rgb")).map(str::to_string),
    }
}

fn nen(t: &The) -> Nen {
    match t.con("patternFill") {
        None => Nen { loai: None, mau: None },
        Some(p) => Nen {
            loai: p.lay("patternType").map(str::to_string),
            // Color() mặc định của PatternFill: '00000000'; màu theme: .rgb không phải chuỗi
            mau: match p.con("fgColor") {
                None => Some("00000000".to_string()),
                Some(c) => c.lay("rgb").map(str::to_string),
            },
        },
    }
}

fn vien(t: &The) -> Vien {
    let mot = |ten: &str| t.con(ten).and_then(|x| x.lay("style")).map(str::to_string);
    [mot("left"), mot("right"), mot("top"), mot("bottom")]
}

fn canh(xf: &The) -> Canh {
    let a = xf.con("alignment");
    let lay = |k: &str| a.and_then(|t| t.lay(k)).map(str::to_string);
    Canh {
        ngang: lay("horizontal"),
        doc: lay("vertical"),
        xuong_dong: a.and_then(|t| t.lay("wrapText")).map(|v| matches!(v, "1" | "true")),
    }
}

fn bao_ve(xf: &The) -> [Option<bool>; 2] {
    let p = xf.con("protection");
    let lay = |k: &str, md: bool| Some(p.and_then(|t| t.lay(k)).map_or(md, |v| matches!(v, "1" | "true")));
    [lay("locked", true), lay("hidden", false)]
}

fn so_cua(xf: &The, k: &str) -> usize {
    xf.lay(k).and_then(|v| v.trim().parse().ok()).unwrap_or(0)
}

/// Kiểu của xf `i` như openpyxl đọc
fn kieu_xf(k: &Kieu, i: usize) -> Kq<K> {
    let xf = x(k.xf(i))?;
    Ok(K {
        phong: phong(&x(k.phan("fonts", so_cua(&xf, "fontId")))?),
        nen: nen(&x(k.phan("fills", so_cua(&xf, "fillId")))?),
        dinh_dang: x(k.dang_so(i))?,
        canh: canh(&xf),
        vien: vien(&x(k.phan("borders", so_cua(&xf, "borderId")))?),
        bao_ve: bao_ve(&xf),
    })
}

/// `datetime.isoformat()`
fn iso_gio(n: xlsx::ngay::NgayGio) -> String {
    let g = n.gio;
    let mut s = format!("{}T{:02}:{:02}:{:02}", n.ngay.iso(), g.gio, g.phut, g.giay);
    if g.micro > 0 {
        s += &format!(".{:06}", g.micro);
    }
    s
}

/// Giá trị ô của xlsx → giá trị như openpyxl trả
pub fn gia_tri(v: GiaTri) -> Kq<G> {
    Ok(match v {
        GiaTri::Rong => G::Rong,
        GiaTri::Chu(s) | GiaTri::CongThuc(s) | GiaTri::Loi(s) => G::Chu(s),
        GiaTri::Nguyen(n) => G::Nguyen(i64::try_from(n).or_else(|_| kc("số quá 64 bit"))?),
        GiaTri::Thuc(f) => G::Thuc(f),
        GiaTri::Dung(d) => G::Dung(d),
        GiaTri::Luc(Luc::NgayGio(n)) => G::Gio(iso_gio(n)),
        GiaTri::Luc(Luc::Ngay(n)) => G::Gio(format!("{}T00:00:00", n.iso())),
        GiaTri::Luc(l @ Luc::Gio(g)) => G::Khac {
            chu: l.to_string(),
            dung: (g.gio, g.phut, g.giay, g.micro) != (0, 0, 0, 0),
        },
        GiaTri::Luc(l @ Luc::Khoang(us)) => G::Khac {
            chu: l.to_string(),
            dung: us != 0,
        },
        GiaTri::DoiTuong => return kc("ô công thức mảng"),
    })
}

/// Mô hình của sổ `so` (mở riêng để đọc: hàm có thể thêm kiểu vào bảng kiểu). `nho`: giá trị tính sẵn (data_only).
pub fn mo_hinh(so: &mut So<'_>, nho: bool) -> Kq<b::So> {
    let md = {
        let k = so.kieu();
        K {
            phong: phong(&x(k.phan("fonts", 0))?),
            nen: nen(&x(k.phan("fills", 0))?),
            dinh_dang: "General".to_string(),
            canh: Canh {
                ngang: None,
                doc: None,
                xuong_dong: None,
            },
            vien: vien(&x(k.phan("borders", 0))?),
            bao_ve: [Some(true), Some(false)],
        }
    };
    let cac: Vec<(String, bool)> = so.cac_sheet().iter().map(|m| (m.ten.clone(), m.la_sheet)).collect();
    let mut sheet = Vec::new();
    let mut nho_kieu: HashMap<usize, Option<K>> = HashMap::new();
    for (i, (ten, la_sheet)) in cac.into_iter().enumerate() {
        if !la_sheet {
            return kc("sheet biểu đồ");
        }
        let (ws, k) = x(so.sua(i))?;
        let mut sh = b::Sheet::moi(&ten);
        let mut o: BTreeSet<(u32, u32)> = ws.cac_o().into_iter().collect();
        for v in ws.vung_gop() {
            for h in v.hang.0..=v.hang.1 {
                for c in v.cot.0..=v.cot.1 {
                    o.insert((h, c));
                }
            }
            sh.gop.push(b::Vung::moi(v.hang.0, v.cot.0, v.hang.1, v.cot.1));
        }
        for (h, c) in o {
            let gop = ws.che(h, c);
            let v = if gop {
                G::Rong
            } else if nho {
                gia_tri(x(ws.gia_tri_nho(h, c))?)?
            } else {
                gia_tri(x(ws.gia_tri(h, c))?)?
            };
            let kieu = match x(ws.kieu_thay(k, h, c))? {
                None => None,
                Some(i) => match nho_kieu.get(&i) {
                    Some(kq) => kq.clone(),
                    None => {
                        let kq = Some(kieu_xf(k, i)?).filter(|kq| *kq != md);
                        nho_kieu.insert(i, kq.clone());
                        kq
                    }
                },
            };
            if v.la_rong() && kieu.is_none() && !gop {
                continue;
            }
            sh.o.insert((h, c), b::O { gia_tri: v, kieu, gop });
        }
        sheet.push(sh);
    }
    Ok(b::So::moi(sheet, 0, None, md))
}

// ---------------------------------------------------------------- ghi
/// `safe_string` của openpyxl cho số thực ("%.16g")
fn so_g(f: f64) -> String {
    if f.fract() == 0.0 && f.abs() < 1e15 {
        format!("{f:.0}")
    } else {
        loi::py::repr(f)
    }
}

/// `Font(name=…, size=…, bold=…, color=…)` như openpyxl ghi
fn the_phong(p: &Phong) -> The {
    let mut f = The::moi("font");
    if let Some(t) = &p.ten {
        f.them(The::voi("name", &[("val", t)]));
    }
    if p.dam == Some(true) {
        f.them(The::voi("b", &[("val", "1")]));
    }
    if let Some(m) = &p.mau {
        f.them(The::voi("color", &[("rgb", m)]));
    }
    if let Some(c) = p.co {
        f.them(The::voi("sz", &[("val", &so_g(c))]));
    }
    f
}

fn the_nen(n: &Nen) -> The {
    let mut p = The::moi("patternFill");
    if let Some(l) = &n.loai {
        p.dat("patternType", l);
    }
    if let Some(m) = n.mau.as_deref().filter(|m| *m != "00000000") {
        p.them(The::voi("fgColor", &[("rgb", m)]));
    }
    let mut f = The::moi("fill");
    f.them(p);
    f
}

fn the_vien(v: &Vien) -> The {
    let mut t = The::moi("border");
    for (ten, s) in ["left", "right", "top", "bottom"].into_iter().zip(v) {
        t.them(match s {
            Some(s) => The::voi(ten, &[("style", s)]),
            None => The::moi(ten),
        });
    }
    t
}

fn the_canh(c: &Canh) -> The {
    let mut t = The::moi("alignment");
    if let Some(v) = &c.ngang {
        t.dat("horizontal", v);
    }
    if let Some(v) = &c.doc {
        t.dat("vertical", v);
    }
    if c.xuong_dong == Some(true) {
        t.dat("wrapText", "1");
    }
    t
}

/// `cell.value = v`
fn gia_tri_ghi(v: &G) -> Kq<GiaTri> {
    Ok(match v {
        G::Rong => GiaTri::Rong,
        G::Chu(s) => x(GiaTri::tu_chu(s))?,
        G::Nguyen(n) => GiaTri::Nguyen(i128::from(*n)),
        G::Thuc(f) => GiaTri::Thuc(*f),
        G::Dung(d) => GiaTri::Dung(*d),
        G::Gio(s) => match xlsx::ngay::tu_iso(s) {
            Some(l @ Luc::NgayGio(_)) => GiaTri::Luc(l),
            _ => return kc("ngày giờ lạ"),
        },
        G::Khac { .. } => return kc("ô giờ / khoảng thời gian"),
    })
}

fn vi_tri(so: &So<'_>, ten: &str) -> Kq<usize> {
    so.vi_tri(ten).map_or_else(|| kc("không có sheet"), Ok)
}

/// Cột `n` nằm giữa một dải `<col>` bắt đầu trước nó và chưa có `<col>` riêng (Excel lưu các cột liền nhau giống nhau thành một dải — H:I
/// ẩn của TỔNG HỢP): openpyxl coi `column_dimensions[chữ cột]` là chiều MỚI chỉ của cột đó (rộng mặc định 13) và giữ nguyên dải cũ, nên
/// file ra có hai `<col>` chồng nhau (Excel, LibreOffice vẫn mở bình thường); crate `xlsx` thì tách dải. Thêm `<col>` riêng ngay sau dải
/// như openpyxl để `rong_cot` / `an_cot` sửa đúng nó.
fn cot_rieng_nhu_openpyxl(ws: &mut Sheet, n: u32) {
    let so = |t: &The, k: &str| t.lay(k).and_then(|v| v.parse::<u32>().ok()).unwrap_or(0);
    let Some(cols) = ws.khoi("cols") else { return };
    if cols.cac().any(|t| so(t, "min") == n) {
        return;
    }
    let phu = |nut: &Nut| matches!(nut, Nut::The(t) if t.ten == "col" && so(t, "min") < n && so(t, "max") >= n);
    let Some(i) = cols.con.iter().rposition(phu) else { return };
    let moi = The::voi("col", &[("min", &n.to_string()), ("max", &n.to_string())]);
    ws.khoi_mut("cols").con.insert(i + 1, Nut::The(moi));
}

/// openpyxl lưu sổ đã mở thì bỏ mọi giá trị tính sẵn của ô công thức (chỉ ghi công thức); crate `xlsx` giữ nguyên ô không đụng tới. Sổ
/// đã qua Excel (người dùng mở, sửa, lưu) có giá trị tính sẵn cũ: LibreOffice (tính thử, người mở bằng LibreOffice) dùng luôn số cũ thay vì
/// tính lại. Sheet có ô công thức còn giá trị tính sẵn thì ghi lại mọi ô công thức của nó (công thức, không giá trị) như openpyxl; sheet
/// không có ô nào như vậy thì không đụng.
pub fn bo_gia_tri_nho(so: &mut So<'_>) -> xlsx::Kq<()> {
    let la_sheet: Vec<bool> = so.cac_sheet().iter().map(|m| m.la_sheet).collect();
    for (i, la) in la_sheet.into_iter().enumerate() {
        if !la {
            continue;
        }
        let ws = so.sheet(i)?;
        let (mut sua, mut co_so) = (Vec::new(), false);
        for (h, c) in ws.cac_o() {
            if ws.che(h, c) {
                continue;
            }
            if let GiaTri::CongThuc(f) = ws.gia_tri(h, c)? {
                co_so |= !matches!(ws.gia_tri_nho(h, c)?, GiaTri::Rong);
                sua.push((h, c, f));
            }
        }
        // ghi lại MỌI ô công thức của sheet (như openpyxl), kẻo ô công thức dùng chung (t="shared") mất ô gốc
        if !co_so {
            continue;
        }
        let (ws, k) = so.sua(i)?;
        for (h, c, f) in sua {
            ws.dat(k, h, c, GiaTri::CongThuc(f))?;
        }
    }
    Ok(())
}

/// Áp danh sách sửa (theo thứ tự) vào sổ
pub fn ap(so: &mut So<'_>, sua: &[Sua]) -> Kq<()> {
    for s in sua {
        match s {
            Sua::ThemSheet { ten } => {
                x(so.them_sheet(ten, None))?;
            }
            Sua::XoaSheet { ten } => {
                let i = vi_tri(so, ten)?;
                x(so.xoa_sheet(i))?;
            }
            Sua::DoiTenSheet { cu, moi } => {
                let i = vi_tri(so, cu)?;
                x(so.doi_ten(i, moi))?;
            }
            Sua::SheetMo { vi_tri } => so.dat_dang_mo(*vi_tri),
            Sua::TinhLaiKhiMo => so.dat_tinh_lai(),
            Sua::Dat { sheet, dong, cot, gia_tri } => {
                let i = vi_tri(so, sheet)?;
                let v = gia_tri_ghi(gia_tri)?;
                let (ws, k) = x(so.sua(i))?;
                x(ws.dat(k, *dong, *cot, v))?;
            }
            Sua::DatChu { sheet, dong, cot, gia_tri } => {
                let i = vi_tri(so, sheet)?;
                // `excel_io.chu_thuan`: chuỗi "=…" là ô chữ (xlsx::GiaTri::chu_thuan), thứ khác như `cell.value = v`
                let v = match gia_tri_ghi(gia_tri)? {
                    GiaTri::CongThuc(s) => GiaTri::Chu(s),
                    v => v,
                };
                let (ws, k) = x(so.sua(i))?;
                x(ws.dat(k, *dong, *cot, v))?;
            }
            Sua::Kieu { sheet, dong, cot, doi } => {
                let i = vi_tri(so, sheet)?;
                let (ws, k) = x(so.sua(i))?;
                let (p, n, v, c) = (
                    doi.phong.as_ref().map(the_phong),
                    doi.nen.as_ref().map(the_nen),
                    doi.vien.as_ref().map(the_vien),
                    doi.canh.as_ref().map(the_canh),
                );
                let moi = x(k.thay(
                    ws.kieu(*dong, *cot),
                    p.as_ref(),
                    n.as_ref(),
                    v.as_ref(),
                    doi.dinh_dang.as_deref(),
                    c.as_ref().map(Some),
                ))?;
                ws.dat_kieu(*dong, *cot, Some(moi));
            }
            Sua::Gop { sheet, vung } => {
                let i = vi_tri(so, sheet)?;
                let (ws, k) = x(so.sua(i))?;
                let v = Vung {
                    hang: (vung.dong1, vung.dong2),
                    cot: (vung.cot1, vung.cot2),
                };
                let da_co = ws
                    .vung_gop()
                    .iter()
                    .any(|g| g.hang.0 <= v.hang.0 && v.hang.1 <= g.hang.1 && g.cot.0 <= v.cot.0 && v.cot.1 <= g.cot.1);
                if da_co {
                    return kc("gộp vùng đã gộp");
                }
                x(ws.gop(k, v))?;
            }
            Sua::CaoDong { sheet, dong, cao } => {
                let i = vi_tri(so, sheet)?;
                x(so.sua(i))?.0.cao_dong(*dong, *cao);
            }
            Sua::RongCot { sheet, cot, rong } => {
                let i = vi_tri(so, sheet)?;
                let ws = x(so.sua(i))?.0;
                cot_rieng_nhu_openpyxl(ws, *cot);
                ws.rong_cot(*cot, *rong);
            }
            Sua::AnCot { sheet, cot } => {
                let i = vi_tri(so, sheet)?;
                let ws = x(so.sua(i))?.0;
                cot_rieng_nhu_openpyxl(ws, *cot);
                ws.an_cot(*cot);
            }
            Sua::KhoaKhung { sheet, o } => {
                let i = vi_tri(so, sheet)?;
                x(x(so.sua(i))?.0.khoa_khung(o))?;
            }
            Sua::TrangIn { sheet } => {
                let i = vi_tri(so, sheet)?;
                let ws = x(so.sua(i))?.0;
                ws.trang_in(&[("orientation", "landscape"), ("fitToWidth", "1"), ("fitToHeight", "0")]);
                ws.vua_trang();
            }
        }
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn so_g_nhu_openpyxl() {
        assert_eq!(so_g(11.0), "11");
        assert_eq!(so_g(10.5), "10.5");
    }

    #[test]
    fn mo_hinh_so_moi_va_ap() {
        let mut so = So::moi("Sheet").unwrap();
        let mut m = b::So::openpyxl();
        m.doi_ten("Sheet", "TỔNG HỢP").unwrap();
        m.dat("TỔNG HỢP", 1, 1, "x").unwrap();
        m.to_nen("TỔNG HỢP", 2, 2, "EDEDED").unwrap();
        m.gop("TỔNG HỢP", b::Vung::moi(3, 1, 3, 3)).unwrap();
        let sua = m.lay_sua();
        ap(&mut so, &sua).unwrap();
        let nd = so.xong().unwrap();
        let mut so2 = So::mo(&nd[..]).unwrap();
        let m2 = mo_hinh(&mut so2, false).unwrap();
        let sh = m2.sh("TỔNG HỢP").unwrap();
        assert_eq!(sh.gt(1, 1), &G::Chu("x".to_string()));
        assert_eq!(
            sh.o(2, 2).and_then(|o| o.kieu.as_ref()).and_then(|k| k.nen.mau.clone()),
            Some("00EDEDED".to_string())
        );
        assert!(sh.o(3, 2).is_some_and(|o| o.gop));
    }

    /// `_o(…, chu=True)`: chữ "=…" (tên thôn, ô sheet phụ) ghi là ô chữ — không thẻ `<f>`, đọc lại nguyên văn; `dat` thường vẫn là công thức
    #[test]
    fn dat_chu_la_o_chu() {
        let mut so = So::moi("Sheet").unwrap();
        let mut m = b::So::openpyxl();
        m.dat_chu("Sheet", 1, 1, "=IMPORTXML(\"http://x.invalid\",\"//a\")").unwrap();
        m.dat_chu("Sheet", 2, 1, "Thôn A").unwrap();
        m.dat_chu("Sheet", 3, 1, G::Nguyen(5)).unwrap();
        m.dat("Sheet", 4, 1, "=SUM(1,2)").unwrap();
        ap(&mut so, &m.lay_sua()).unwrap();
        let nd = so.xong().unwrap();
        let mut so2 = So::mo(&nd[..]).unwrap();
        let ws = so2.sheet(0).unwrap();
        assert_eq!(
            ws.gia_tri(1, 1).unwrap(),
            GiaTri::Chu("=IMPORTXML(\"http://x.invalid\",\"//a\")".to_string())
        );
        assert_eq!(ws.gia_tri(2, 1).unwrap(), GiaTri::Chu("Thôn A".to_string()));
        assert_eq!(ws.gia_tri(3, 1).unwrap(), GiaTri::Nguyen(5));
        assert_eq!(ws.gia_tri(4, 1).unwrap(), GiaTri::CongThuc("=SUM(1,2)".to_string()));
    }
}
