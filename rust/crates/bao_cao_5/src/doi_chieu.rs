//! `excel_report._ghi_doi_chieu`: sheet DoiChieu, mỗi dòng BIEU 01 một dòng truy vết + file bỏ qua / dòng loại bỏ.

use loi::gia::{Tu, V};
use loi::quy_tac::ly_do_xem_lai;
use xlsx::{Doi, GiaTri, So};

use crate::ghi::{ThongKe, cac_chu, chu_ngay, dat_gia_tri, gia_tri, lay, lay_hoac_trong, phong_tnr, sach_v};
use crate::{Kq, SHEET_CHUA_DAT, SHEET_DATA, SHEET_DOI_CHIEU, khong_chac, noi_khac};

const DONG_DAU: u32 = 6;
const COT: [(&str, u32); 14] = [
    ("STT BIEU 01", 8),
    ("Mã hồ sơ", 16),
    ("Họ và tên", 24),
    ("CCCD / số định danh", 16),
    ("Ngày sinh", 12),
    ("Ngày cấp GCN", 12),
    ("Tờ / thửa", 12),
    ("Diện tích (m²)", 12),
    ("File GCN", 26),
    ("File GT", 26),
    ("Số trang GCN / GT", 10),
    ("Phân loại theo C,D,I,J", 26),
    ("Thông tin cần đối chiếu", 90),
    ("Thời hạn trên GCN", 30),
];
const COT_DIEN_TICH: u32 = 8;

/// `stats.get(k, 0)` trong f-string.
fn so_dem(v: &V) -> Kq<String> {
    Ok(v.str()?)
}

/// `s or thay`
fn hoac(s: V, thay: V) -> V {
    if s.co() { s } else { thay }
}

/// 14 giá trị của một dòng; cột diện tích giữ nguyên giá trị AA.
fn dong(stt: usize, row: &Tu) -> Kq<Vec<V>> {
    let t = |k: &str| lay_hoac_trong(row, k);
    let to_thua = format!("{} / {}", t("T").str()?, t("U").str()?);
    let van_de = noi_khac(cac_chu(row, "_issues")?).join(" | ");
    Ok(vec![
        V::So(i64::try_from(stt).unwrap_or(0)),
        t("_ma_ho_so"),
        t("H"),
        t("I"),
        V::from(chu_ngay(lay(row, "J"))?),
        V::from(chu_ngay(lay(row, "D"))?),
        V::from(to_thua.trim_matches([' ', '/'])),
        t("AA"),
        t("_file_gcn"),
        t("_file_gt"),
        t("_so_trang"),
        hoac(V::from(ly_do_xem_lai(row)?.join("; ")), t("_phan_loai")),
        hoac(V::from(van_de), V::from("Không có vấn đề tự phát hiện; vẫn cần đối chiếu ảnh.")),
        hoac(t("_thoi_han"), V::from("Không đọc được")),
    ])
}

pub fn ghi(so: &mut So<'_>, rows: &[Tu], stats: &ThongKe, phien: &str, hom_nay: &str, can_xem: usize, n_cd: usize) -> Kq<()> {
    let i = so.them_sheet(SHEET_DOI_CHIEU, None)?;
    let n = rows.len();
    let mut xa = Vec::new();
    for b in rows.iter().map(|r| lay(r, "B")).filter(|b| b.co()) {
        xa.push(b.str()?);
    }
    xa.sort();
    xa.dedup();
    let xa = if xa.is_empty() {
        "chưa tra được".to_string()
    } else {
        xa.join(", ")
    };
    let chua_dat = if n_cd > 0 {
        format!(" • {n_cd} dòng chưa đạt chuẩn ở sheet \"{SHEET_CHUA_DAT}\", không có trong {SHEET_DATA}")
    } else {
        String::new()
    };
    let dau = [
        format!("ĐỐI CHIẾU KẾT QUẢ QUÉT OCR ({hom_nay}, phiên {phien})"),
        format!(
            "{} PDF hợp lệ • {} bỏ qua • {} lỗi • {} hồ sơ • {n} dòng người–thửa đạt chuẩn ở {SHEET_DATA} ({} hoàn chỉnh; {can_xem} cần bổ \
             sung, tô vàng){chua_dat}. Mã xã (cột B): {xa}. Hoàn chỉnh = đủ C, D, I, J, có địa chỉ thửa, bộ loại đất–diện tích đủ đôi; không \
             xác nhận nội dung đúng pháp lý.",
            so_dem(&stats.pdf_hop_le)?,
            so_dem(&stats.pdf_bo_qua)?,
            so_dem(&stats.pdf_loi)?,
            so_dem(&stats.ho_so)?,
            n - can_xem,
        ),
        "Mỗi người có tên trên GCN một dòng × mỗi thửa. Diện tích thửa lặp theo người, không cộng tổng diện tích theo số dòng. Giữ công \
         thức của mẫu (Y, AC, AD, AH, AI, AM, AN, AX, BA, BC, BD, BG, BI, BJ); BC/BD chỉ có khi I là CCCD 12 số. Dữ liệu OCR chỉ nhập sau khi \
         người kiểm đối chiếu ảnh."
            .to_string(),
    ];
    let (ws, k) = so.sua(i)?;
    let thuong = Doi::default().phong(phong_tnr("12", false));
    for (h, s) in (1..).zip(dau) {
        ws.dat(k, h, 1, GiaTri::tu_chu(&s)?)?;
        let to = Doi::default().phong(phong_tnr("14", true));
        ws.doi_kieu(k, h, 1, if h == 1 { &to } else { &thuong })?;
    }
    let tieu_de = Doi::default()
        .phong(phong_tnr("12", true))
        .vien("thin")
        .canh(Some("center"), Some("center"), true);
    for (c, (ten, rong)) in (1..).zip(COT) {
        ws.dat(k, DONG_DAU - 1, c, GiaTri::tu_chu(ten)?)?;
        ws.doi_kieu(k, DONG_DAU - 1, c, &tieu_de)?;
        ws.rong_cot(c, f64::from(rong));
    }
    let o = thuong.vien("thin").canh(None, Some("top"), true);
    let mut h = DONG_DAU;
    for (stt, row) in (1..).zip(rows) {
        for (c, v) in (1..).zip(dong(stt, row)?) {
            let dd = if c == COT_DIEN_TICH && !v.trong() {
                let (g, dd) = dat_gia_tri("AA", &v)?;
                ws.dat(k, h, c, g)?;
                dd
            } else {
                ws.dat(k, h, c, if v.trong() { GiaTri::Rong } else { gia_tri(&sach_v(&v))? })?;
                matches!(c, 2 | 4 | 5 | 6).then_some("@")
            };
            let d = match dd {
                Some(m) => o.clone().dang_so(m),
                None => o.clone(),
            };
            ws.doi_kieu(k, h, c, &d)?;
        }
        h += 1;
    }
    for sk in &stats.bo_qua {
        let chu = |k: &str| gia_tri(&sach_v(&lay_hoac_trong(sk, k)));
        let loai = lay(sk, "loai");
        if !matches!(loai, V::Rong | V::Chu(_)) {
            return khong_chac("loại file không phải chữ");
        }
        let cot_file = if loai.chu() == Some("GCN") { 9 } else { 10 };
        ws.dat(k, h, 2, chu("ma_ho_so")?)?;
        ws.dat(k, h, cot_file, chu("ten_file")?)?;
        ws.dat(k, h, 12, GiaTri::tu_chu("Bỏ qua / lỗi")?)?;
        ws.dat(k, h, 13, chu("ly_do")?)?;
        for c in (1..).take(COT.len()) {
            ws.doi_kieu(k, h, c, &o)?;
        }
        h += 1;
    }
    ws.khoa_khung(&format!("A{DONG_DAU}"))?;
    Ok(())
}
