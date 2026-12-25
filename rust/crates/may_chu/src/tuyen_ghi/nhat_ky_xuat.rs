//! GET /api/v1/nhat-ky/xuat?<bộ lọc> (routers/nhat_ky.xuat, nhat_ky_xem.xuat_excel): file Excel của nhật ký theo bộ lọc, mỗi ô sửa một
//! dòng; quá 50.000 dòng → 422; ghi một dòng nhật ký `xuat_excel`. GET có ghi CSDL nên nằm ở bảng tuyến ghi.
//!
//! Hàng dựng như `_dong_excel` (lô 500 dòng nhật ký mới trước, lịch sử cùng lượt của cả lô, mỗi dòng lịch sử ra một lần). Sổ xlsx viết
//! như `openpyxl.Workbook(write_only=True)` 3.1.5 + lxml: cùng các phần, cùng thứ tự trong gói, cùng XML từng byte (chữ ngoài ASCII
//! viết `&#N;`, `\r` → `&#13;`, `xml:space="preserve"` khi `v != v.strip()`); chỉ giờ (docProps/core.xml, giờ của mục zip) và byte nén
//! khác. Ký tự lxml không nhận (U+FFFE, U+FFFF) → nhường (bản Python lỗi 500).

use std::collections::{HashMap, HashSet};
use std::fmt::Write as _;
use std::io::Write as _;

use hyper::StatusCode;
use sqlx::{Postgres, QueryBuilder, Row};
use zip::write::SimpleFileOptions;
use zip::{CompressionMethod, DateTime, ZipWriter};

use super::{Ghi, TraLoi, tra_tep};
use crate::bang_py::{COT_EXCEL_NHAT_KY, NHAT_KY_BANG_CUA, TEN_DOI_TUONG, TEN_HANH_DONG, TEN_NGUON, TEN_VIEC_LICH_SU};
use crate::csdl::json;
use crate::json_py::J;
use crate::loi_api::{Kq, Loi, api};
use crate::sql_gio_vn;
use crate::tuyen::TruyVan;
use crate::tuyen::nhat_ky::{cac_o, chu, dieu_kien, ten_bang, ten_o, trai};

/// nhat_ky_xem.TRAN_EXCEL
const TRAN_EXCEL: usize = 50_000;
/// nhat_ky_xem.LO_DOC
const LO_DOC: i64 = 500;
/// nhat_ky_xem.DAI_O
const DAI_O: usize = 32_000;
const XLSX: &str = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
/// openpyxl.writer.theme.theme_xml (file giữ xuống dòng LF; bỏ CR nếu git đổi khi checkout)
const THEME: &str = include_str!("../../mau/theme_openpyxl.xml");

/// Dòng nhật ký của một lô.
struct Dong {
    id: i64,
    luc: String,
    nguoi_dung_id: Option<i64>,
    thiet_bi_id: Option<i64>,
    dia_ban_id: Option<i64>,
    hanh_dong: String,
    doi_tuong: String,
    doi_tuong_id: Option<String>,
    truoc: J,
    sau: J,
    email: Option<String>,
    nguon: Option<String>,
    luot: Option<String>,
    ma: Option<String>,
}

/// Dòng lịch sử: (id, (bảng, khóa bản ghi), việc, mã, các ô [(tên, cũ, mới)]).
type LichSu = (i64, (String, Option<String>), String, String, Vec<(String, String, String)>);

pub async fn xuat(g: &mut Ghi<'_>) -> Kq<TraLoi> {
    g.ai.chi_admin()?;
    let tv = TruyVan::cua(g.dau);
    // bộ lọc theo thứ tự tham số của _loc (khóa của `loc` trong nhật ký)
    let mut loc: Vec<(&str, String)> = Vec::new();
    for ten in ["nguoi_dung_id", "thiet_bi_id", "dia_ban_id"] {
        if let Some(v) = tv.so(ten)? {
            loc.push((ten, v.to_string()));
        }
    }
    for ten in ["doi_tuong", "hanh_dong", "nguon", "luot", "tim"] {
        if let Some(v) = tv.chu(ten)?.filter(|v| !v.is_empty()) {
            loc.push((ten, v.to_string()));
        }
    }
    let dia_ban_id = tv.so("dia_ban_id")?;
    let hang = match cac_hang(g, &tv).await? {
        Some(h) => h,
        None => {
            let cau = format!("Bộ lọc đang chọn ra hơn {} dòng — thu hẹp khoảng ngày rồi xuất lại.", "50.000");
            return Err(api(StatusCode::UNPROCESSABLE_ENTITY, "du_lieu_sai", &cau, None));
        }
    };
    let n = hang.len();
    let (gio_vn, gio_utc): (String, String) = sqlx::query_as(concat!(
        "SELECT ",
        sql_gio_vn!("clock_timestamp()", "YYYY-MM-DD HH24:MI:SS"),
        ", to_char(clock_timestamp() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')"
    ))
    .fetch_one(&mut *g.kn)
    .await?;
    let nd = tokio::task::block_in_place(|| so_xlsx(&hang, &gio_vn, &gio_utc))?;
    let mut sau = String::from("{\"so_dong\":");
    let _ = write!(sau, "{n},\"loc\":{{");
    for (i, (k, v)) in loc.iter().enumerate() {
        let _ = write!(sau, "{}{}:{}", if i > 0 { "," } else { "" }, chu_json(k)?, chu_json(v)?);
    }
    sau.push_str("}}");
    g.nhat_ky_v("xuat_excel", "nhat_ky", None, None, Some(sau), dia_ban_id).await?;
    // nhat_ky_<yyyy-mm-dd_HHMM>.xlsx theo giờ Việt Nam (ngày ISO cuối tên, docs/quy-uoc-ten-file.md)
    let ten = format!(
        "nhat_ky_{}_{}{}.xlsx",
        gio_vn.get(..10).unwrap_or_default(),
        gio_vn.get(11..13).unwrap_or_default(),
        gio_vn.get(14..16).unwrap_or_default()
    );
    Ok(tra_tep(
        vec![
            ("content-type", XLSX.to_string()),
            // filename ASCII + filename*=UTF-8'' như dau_ten_file Python (#1033/#1041) — trước chỉ filename= nên lệch parity (Kiểm tổng #760)
            ("content-disposition", crate::tep::dau_ten_file(&ten, "attachment")),
            // #1034: nhật ký quản trị chứa lịch sử sửa hồ sơ — không đệm như báo cáo
            ("cache-control", "private, no-store".to_string()),
        ],
        nd,
    ))
}

fn chu_json(s: &str) -> Kq<String> {
    serde_json::to_string(s).map_err(|_| Loi::Nhuong("không viết được JSON"))
}

/// `_dong_excel` → các hàng (11 chữ đã qua `_o`: (chữ, có quotePrefix)); quá TRAN_EXCEL → None.
async fn cac_hang(g: &mut Ghi<'_>, tv: &TruyVan) -> Kq<Option<Vec<[(String, bool); 11]>>> {
    let ten_cua = |rows: Vec<(i64, Option<String>)>| rows.into_iter().collect::<HashMap<_, _>>();
    let nguoi = ten_cua(sqlx::query_as("SELECT id, email FROM nguoi_dung").fetch_all(&mut *g.kn).await?);
    let may = ten_cua(sqlx::query_as("SELECT id, ten FROM thiet_bi").fetch_all(&mut *g.kn).await?);
    let xa = ten_cua(sqlx::query_as("SELECT id, ten_xa FROM dia_ban").fetch_all(&mut *g.kn).await?);
    let goi = |ten: &HashMap<i64, Option<String>>, id: Option<i64>| match id {
        None => String::new(),
        Some(id) => ten
            .get(&id)
            .cloned()
            .flatten()
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| format!("số {id}")),
    };
    let mut ra = Vec::new();
    let mut da_ra: HashSet<i64> = HashSet::new();
    let mut truoc_id: Option<i64> = None;
    loop {
        let mut cau: QueryBuilder<Postgres> = QueryBuilder::new(concat!(
            "SELECT id, ",
            sql_gio_vn!("luc", "DD/MM/YYYY HH24:MI:SS"),
            " AS luc, nguoi_dung_id, thiet_bi_id, dia_ban_id, hanh_dong, doi_tuong, doi_tuong_id, truoc, sau, email, nguon, luot, ma
             FROM nhat_ky WHERE true"
        ));
        dieu_kien(tv, &mut cau)?;
        if let Some(t) = truoc_id {
            cau.push(" AND id < ").push_bind(t);
        }
        cau.push(" ORDER BY id DESC LIMIT ").push_bind(LO_DOC);
        let mut ds = Vec::new();
        for r in cau.build().fetch_all(&mut *g.kn).await? {
            ds.push(Dong {
                id: r.try_get("id")?,
                luc: r.try_get("luc")?,
                nguoi_dung_id: r.try_get("nguoi_dung_id")?,
                thiet_bi_id: r.try_get("thiet_bi_id")?,
                dia_ban_id: r.try_get("dia_ban_id")?,
                hanh_dong: r.try_get("hanh_dong")?,
                doi_tuong: r.try_get("doi_tuong")?,
                doi_tuong_id: r.try_get("doi_tuong_id")?,
                truoc: J::cot(json(&r, "truoc")?)?,
                sau: J::cot(json(&r, "sau")?)?,
                email: r.try_get("email")?,
                nguon: r.try_get("nguon")?,
                luot: r.try_get("luot")?,
                ma: r.try_get("ma")?,
            });
        }
        let Some(cuoi) = ds.last() else { return Ok(Some(ra)) };
        truoc_id = Some(cuoi.id);
        // _lich_su_theo_luot
        let mut luot: Vec<String> = ds.iter().filter_map(|d| d.luot.clone()).collect();
        luot.sort_unstable();
        luot.dedup();
        let mut theo_luot: HashMap<String, Vec<LichSu>> = HashMap::new();
        let mut so_o = 0usize;
        for r in sqlx::query(
            "SELECT id, luot, bang, ban_ghi_id::text AS ban_ghi, ma, viec, truoc, sau FROM lich_su WHERE luot = ANY($1) ORDER BY id",
        )
        .bind(&luot)
        .fetch_all(&mut *g.kn)
        .await?
        {
            let bang: String = r.try_get("bang")?;
            let ma: Option<String> = r.try_get("ma")?;
            let o = cac_o(&J::cot(json(&r, "truoc")?)?, &J::cot(json(&r, "sau")?)?, &bang)?;
            so_o += o.len();
            if so_o > TRAN_EXCEL {
                return Ok(None);
            }
            // str(ban_ghi_id): NULL → 'None'
            let khoa = if bang == "quy_chu_sua" {
                ma.clone()
            } else {
                Some(r.try_get::<Option<String>, _>("ban_ghi")?.unwrap_or_else(|| "None".to_string()))
            };
            let lt: String = r.try_get("luot")?;
            theo_luot.entry(lt).or_default().push((
                r.try_get("id")?,
                (bang, khoa),
                r.try_get("viec")?,
                ma.unwrap_or_default(),
                o.into_iter().map(|x| (x.ten, x.cu, x.moi)).collect(),
            ));
        }
        let luot_co: Vec<&String> = theo_luot.keys().collect();
        let loai: Vec<&str> = NHAT_KY_BANG_CUA.iter().map(|x| x.0).collect();
        let mut rieng: HashSet<(String, String, Option<String>)> = HashSet::new();
        for (lt, dt, khoa) in sqlx::query_as::<_, (Option<String>, String, Option<String>)>(
            "SELECT luot, doi_tuong, doi_tuong_id FROM nhat_ky WHERE luot = ANY($1) AND doi_tuong = ANY($2)",
        )
        .bind(&luot_co)
        .bind(&loai)
        .fetch_all(&mut *g.kn)
        .await?
        {
            if let (Some(lt), Some(b)) = (lt, bang_cua(&dt)) {
                rieng.insert((lt, b.to_string(), khoa));
            }
        }
        for d in &ds {
            let ten_nguoi = d
                .email
                .clone()
                .filter(|s| !s.is_empty())
                .unwrap_or_else(|| goi(&nguoi, d.nguoi_dung_id));
            let dau = [
                d.luc.clone(),
                if ten_nguoi.is_empty() {
                    "lệnh trên máy chủ".to_string()
                } else {
                    ten_nguoi
                },
                goi(&may, d.thiet_bi_id),
                goi(&xa, d.dia_ban_id),
                match &d.nguon {
                    Some(n) => tra(TEN_NGUON, n).unwrap_or(n).to_string(),
                    None => String::new(),
                },
            ];
            let viec = tra(TEN_HANH_DONG, &d.hanh_dong).unwrap_or(&d.hanh_dong);
            let cua_dong = (bang_cua(&d.doi_tuong), d.doi_tuong_id.as_deref());
            let mut co_o = false;
            for (id, khoa, viec_o, ma, o) in d.luot.as_ref().and_then(|l| theo_luot.get(l)).map_or(&[][..], Vec::as_slice) {
                let cung = cua_dong.0 == Some(khoa.0.as_str()) && cua_dong.1 == khoa.1.as_deref();
                let cua_rieng = d
                    .luot
                    .as_ref()
                    .is_some_and(|l| rieng.contains(&(l.clone(), khoa.0.clone(), khoa.1.clone())));
                if da_ra.contains(id) || (!cung && cua_rieng) {
                    continue;
                }
                da_ra.insert(*id);
                let ten_viec = if *viec_o == d.hanh_dong {
                    viec.to_string()
                } else {
                    let ten = tra(TEN_VIEC_LICH_SU, viec_o).ok_or(Loi::Nhuong("việc lịch sử lạ (KeyError ở bản Python)"))?;
                    format!("{viec} · {ten}")
                };
                for (ten, cu, moi) in o {
                    co_o = true;
                    if ra.len() >= TRAN_EXCEL {
                        return Ok(None);
                    }
                    ra.push(hang(&dau, [&ten_viec, ten_bang(&khoa.0), ma, ten, cu, moi])?);
                }
            }
            if !co_o {
                if ra.len() >= TRAN_EXCEL {
                    return Ok(None);
                }
                let ma =
                    d.ma.as_deref()
                        .filter(|s| !s.is_empty())
                        .or(d.doi_tuong_id.as_deref())
                        .unwrap_or_default();
                let loai = tra(TEN_DOI_TUONG, &d.doi_tuong).unwrap_or(&d.doi_tuong);
                ra.push(hang(&dau, [viec, loai, ma, "", &tom_tat(&d.truoc)?, &tom_tat(&d.sau)?])?);
            }
        }
    }
}

/// dict.get của bảng cặp
fn tra<'a>(bang: &[(&str, &'a str)], khoa: &str) -> Option<&'a str> {
    bang.iter().find(|x| x.0 == khoa).map(|x| x.1)
}

/// nhat_ky_xem.BANG_CUA.get
fn bang_cua(doi_tuong: &str) -> Option<&'static str> {
    tra(NHAT_KY_BANG_CUA, doi_tuong)
}

fn hang(dau: &[String; 5], sau: [&str; 6]) -> Kq<[(String, bool); 11]> {
    let [a, b, c, d, e] = dau;
    let [f, g, h, i, j, k] = sau;
    Ok([o(a)?, o(b)?, o(c)?, o(d)?, o(e)?, o(f)?, o(g)?, o(h)?, o(i)?, o(j)?, o(k)?])
}

/// nhat_ky_xem._tom_tat
fn tom_tat(v: &J) -> Kq<String> {
    let J::Dict(ds) = v else { return chu(v) };
    let mut phang = Vec::new();
    trai(ds, "", &mut phang);
    let mut ra = Vec::new();
    for (k, x) in &phang {
        let c = chu(x)?;
        if !c.is_empty() {
            ra.push(format!("{}: {c}", ten_o(k, "")));
        }
    }
    Ok(ra.join("; "))
}

/// nhat_ky_xem._o: bỏ ký tự openpyxl cấm (ILLEGAL_CHARACTERS_RE), cắt DAI_O ký tự; chữ bắt đầu bằng = + - @ # thì quotePrefix.
fn o(v: &str) -> Kq<(String, bool)> {
    let s: String = v
        .chars()
        .filter(|c| !matches!(*c, '\0'..='\u{8}' | '\u{b}' | '\u{c}' | '\u{e}'..='\u{1f}'))
        .take(DAI_O)
        .collect();
    if s.contains(['\u{fffe}', '\u{ffff}']) {
        return Err(Loi::Nhuong("ký tự lxml không nhận (bản Python lỗi 500)"));
    }
    let q = s.starts_with(['=', '+', '-', '@', '#']);
    Ok((s, q))
}

// ------------------------------------------------------------------------------------------------------------ sổ xlsx
/// Chữ trong `<t>` như lxml ghi trong xmlfile của openpyxl.
fn viet_chu(ra: &mut String, s: &str) {
    for c in s.chars() {
        match c {
            '&' => ra.push_str("&amp;"),
            '<' => ra.push_str("&lt;"),
            '>' => ra.push_str("&gt;"),
            '\r' => ra.push_str("&#13;"),
            c if c.is_ascii() => ra.push(c),
            c => {
                let _ = write!(ra, "&#{};", u32::from(c));
            }
        }
    }
}

/// `value != value.strip()` (khoảng trắng theo str.isspace của Python; \x1c–\x1f đã bị bỏ ở `o`).
fn can_giu_trang(s: &str) -> bool {
    s.trim() != s
}

fn cot_chu(j: usize) -> char {
    char::from(b'A' + u8::try_from(j).unwrap_or(0))
}

fn o_xml(ra: &mut String, cot: usize, dong: usize, v: &str, s: Option<u8>) {
    let _ = write!(ra, "<c r=\"{}{dong}\"", cot_chu(cot));
    if let Some(s) = s {
        let _ = write!(ra, " s=\"{s}\"");
    }
    ra.push_str(" t=\"inlineStr\">");
    if !v.is_empty() {
        ra.push_str(if can_giu_trang(v) {
            "<is><t xml:space=\"preserve\">"
        } else {
            "<is><t>"
        });
        viet_chu(ra, v);
        ra.push_str("</t></is>");
    }
    ra.push_str("</c>");
}

fn so_xlsx(hang: &[[(String, bool); 11]], gio_vn: &str, gio_utc: &str) -> Kq<Vec<u8>> {
    let mut sheet = String::from(concat!(
        r#"<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetPr><outlinePr summaryBelow="1" summaryRight="1"/>"#,
        r#"<pageSetUpPr/></sheetPr><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" "#,
        r#"state="frozen"/><selection pane="bottomLeft" activeCell="A1" sqref="A1"/></sheetView></sheetViews>"#,
        r#"<sheetFormatPr baseColWidth="8" defaultRowHeight="15"/><cols>"#
    ));
    for (j, (_, rong)) in COT_EXCEL_NHAT_KY.iter().enumerate() {
        let _ = write!(sheet, "<col width=\"{rong}\" customWidth=\"1\" min=\"{0}\" max=\"{0}\"/>", j + 1);
    }
    sheet.push_str("</cols><sheetData><row r=\"1\">");
    for (j, (ten, _)) in COT_EXCEL_NHAT_KY.iter().enumerate() {
        o_xml(&mut sheet, j, 1, ten, Some(1));
    }
    sheet.push_str("</row>");
    let mut co_quote = false;
    for (i, h) in hang.iter().enumerate() {
        let _ = write!(sheet, "<row r=\"{}\">", i + 2);
        for (j, (v, q)) in h.iter().enumerate() {
            co_quote |= *q;
            o_xml(&mut sheet, j, i + 2, v, q.then_some(2));
        }
        sheet.push_str("</row>");
    }
    sheet.push_str(concat!(
        r#"</sheetData><pageMargins left="0.75" right="0.75" top="1" bottom="1" header="0.5" footer="0.5"/>"#,
        "</worksheet>"
    ));
    let xf = |q: u8, font: u8| {
        format!(r#"<xf numFmtId="0" fontId="{font}" fillId="0" borderId="0" pivotButton="0" quotePrefix="{q}" xfId="0"/>"#)
    };
    let styles = format!(
        "{}<cellXfs count=\"{}\">{}{}{}</cellXfs>{}",
        STYLES_DAU,
        if co_quote { 3 } else { 2 },
        xf(0, 0),
        xf(0, 1),
        if co_quote { xf(1, 0) } else { String::new() },
        STYLES_CUOI
    );
    let core = format!(
        concat!(
            r#"<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties">"#,
            r#"<dc:creator xmlns:dc="http://purl.org/dc/elements/1.1/">openpyxl</dc:creator>"#,
            r#"<dcterms:created xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" "#,
            r#"xsi:type="dcterms:W3CDTF">{0}</dcterms:created><dcterms:modified xmlns:dcterms="http://purl.org/dc/terms/" "#,
            r#"xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xsi:type="dcterms:W3CDTF">{0}</dcterms:modified>"#,
            "</cp:coreProperties>"
        ),
        gio_utc
    );
    let theme = THEME.replace("\r\n", "\n");
    let phan: [(&str, &[u8]); 9] = [
        ("docProps/app.xml", APP.as_bytes()),
        ("docProps/core.xml", core.as_bytes()),
        ("xl/theme/theme1.xml", theme.as_bytes()),
        ("xl/worksheets/sheet1.xml", sheet.as_bytes()),
        ("xl/styles.xml", styles.as_bytes()),
        ("_rels/.rels", RELS.as_bytes()),
        ("xl/workbook.xml", WORKBOOK.as_bytes()),
        ("xl/_rels/workbook.xml.rels", WORKBOOK_RELS.as_bytes()),
        ("[Content_Types].xml", CONTENT_TYPES.as_bytes()),
    ];
    let so = |a: usize, b: usize| gio_vn.get(a..b).and_then(|s| s.parse::<u16>().ok()).unwrap_or(0);
    let luc = DateTime::from_date_and_time(
        so(0, 4),
        u8::try_from(so(5, 7)).unwrap_or(1),
        u8::try_from(so(8, 10)).unwrap_or(1),
        u8::try_from(so(11, 13)).unwrap_or(0),
        u8::try_from(so(14, 16)).unwrap_or(0),
        u8::try_from(so(17, 19)).unwrap_or(0),
    )
    .unwrap_or_default();
    let tuy = SimpleFileOptions::default()
        .compression_method(CompressionMethod::Deflated)
        .last_modified_time(luc)
        .unix_permissions(0o600);
    let mut w = ZipWriter::new(std::io::Cursor::new(Vec::new()));
    let hong = |_| Loi::Nhuong("không ghi được gói xlsx");
    for (ten, b) in phan {
        w.start_file(ten, tuy).map_err(hong)?;
        w.write_all(b).map_err(|_| Loi::Nhuong("không ghi được gói xlsx"))?;
    }
    Ok(w.finish().map_err(hong)?.into_inner())
}

const APP: &str = concat!(
    r#"<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">"#,
    "<Application>Microsoft Excel Compatible / Openpyxl 3.1.5</Application><AppVersion>3.1</AppVersion></Properties>"
);
const STYLES_DAU: &str = concat!(
    r#"<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="0"/><fonts count="2"><font>"#,
    r#"<name val="Calibri"/><family val="2"/><color theme="1"/><sz val="11"/><scheme val="minor"/></font><font><b val="1"/></font>"#,
    r#"</fonts><fills count="2"><fill><patternFill/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1">"#,
    r#"<border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" "#,
    r#"fillId="0" borderId="0"/></cellStyleXfs>"#
);
const STYLES_CUOI: &str = concat!(
    r#"<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0" hidden="0"/></cellStyles><tableStyles count="0" "#,
    r#"defaultTableStyle="TableStyleMedium9" defaultPivotStyle="PivotStyleLight16"/><colors><indexedColors>"#,
    r#"<rgbColor rgb="00000000"/><rgbColor rgb="00FFFFFF"/><rgbColor rgb="00FF0000"/><rgbColor rgb="0000FF00"/><rgbColor rgb="000000FF"/>"#,
    r#"<rgbColor rgb="00FFFF00"/><rgbColor rgb="00FF00FF"/><rgbColor rgb="0000FFFF"/><rgbColor rgb="00000000"/><rgbColor rgb="00FFFFFF"/>"#,
    r#"<rgbColor rgb="00FF0000"/><rgbColor rgb="0000FF00"/><rgbColor rgb="000000FF"/><rgbColor rgb="00FFFF00"/><rgbColor rgb="00FF00FF"/>"#,
    r#"<rgbColor rgb="0000FFFF"/><rgbColor rgb="00800000"/><rgbColor rgb="00008000"/><rgbColor rgb="00000080"/><rgbColor rgb="00808000"/>"#,
    r#"<rgbColor rgb="00800080"/><rgbColor rgb="00008080"/><rgbColor rgb="00C0C0C0"/><rgbColor rgb="00808080"/><rgbColor rgb="009999FF"/>"#,
    r#"<rgbColor rgb="00993366"/><rgbColor rgb="00FFFFCC"/><rgbColor rgb="00CCFFFF"/><rgbColor rgb="00660066"/><rgbColor rgb="00FF8080"/>"#,
    r#"<rgbColor rgb="000066CC"/><rgbColor rgb="00CCCCFF"/><rgbColor rgb="00000080"/><rgbColor rgb="00FF00FF"/><rgbColor rgb="00FFFF00"/>"#,
    r#"<rgbColor rgb="0000FFFF"/><rgbColor rgb="00800080"/><rgbColor rgb="00800000"/><rgbColor rgb="00008080"/><rgbColor rgb="000000FF"/>"#,
    r#"<rgbColor rgb="0000CCFF"/><rgbColor rgb="00CCFFFF"/><rgbColor rgb="00CCFFCC"/><rgbColor rgb="00FFFF99"/><rgbColor rgb="0099CCFF"/>"#,
    r#"<rgbColor rgb="00FF99CC"/><rgbColor rgb="00CC99FF"/><rgbColor rgb="00FFCC99"/><rgbColor rgb="003366FF"/><rgbColor rgb="0033CCCC"/>"#,
    r#"<rgbColor rgb="0099CC00"/><rgbColor rgb="00FFCC00"/><rgbColor rgb="00FF9900"/><rgbColor rgb="00FF6600"/><rgbColor rgb="00666699"/>"#,
    r#"<rgbColor rgb="00969696"/><rgbColor rgb="00003366"/><rgbColor rgb="00339966"/><rgbColor rgb="00003300"/><rgbColor rgb="00333300"/>"#,
    r#"<rgbColor rgb="00993300"/><rgbColor rgb="00993366"/><rgbColor rgb="00333399"/><rgbColor rgb="00333333"/></indexedColors></colors>"#,
    "</styleSheet>"
);
const RELS: &str = concat!(
    r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship "#,
    r#"Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml" Id="rId1"/>"#,
    r#"<Relationship Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" "#,
    r#"Target="docProps/core.xml" Id="rId2"/><Relationship "#,
    r#"Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml" "#,
    r#"Id="rId3"/></Relationships>"#
);
const WORKBOOK: &str = concat!(
    r#"<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><workbookPr/><workbookProtection/><bookViews>"#,
    r#"<workbookView visibility="visible" minimized="0" showHorizontalScroll="1" showVerticalScroll="1" showSheetTabs="1" "#,
    r#"tabRatio="600" firstSheet="0" activeTab="0" autoFilterDateGrouping="1"/></bookViews><sheets><sheet "#,
    r#"xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" name="Nhật ký" sheetId="1" state="visible" "#,
    r#"r:id="rId1"/></sheets><definedNames/><calcPr calcId="124519" fullCalcOnLoad="1"/></workbook>"#
);
const WORKBOOK_RELS: &str = concat!(
    r#"<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship "#,
    r#"Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="/xl/worksheets/sheet1.xml" "#,
    r#"Id="rId1"/><Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml" "#,
    r#"Id="rId2"/><Relationship Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" "#,
    r#"Target="theme/theme1.xml" Id="rId3"/></Relationships>"#
);
const CONTENT_TYPES: &str = concat!(
    r#"<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" "#,
    r#"ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>"#,
    r#"<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>"#,
    r#"<Override PartName="/xl/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>"#,
    r#"<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>"#,
    r#"<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>"#,
    r#"<Override PartName="/xl/worksheets/sheet1.xml" "#,
    r#"ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/workbook.xml" "#,
    r#"ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>"#
);

#[cfg(test)]
mod test {
    use super::*;

    #[test]
    fn chu_trong_o_nhu_lxml() {
        let mut s = String::new();
        viet_chu(&mut s, "a & <b> \"c\" 'd'\r\n\tÚ😀");
        assert_eq!(s, "a &amp; &lt;b&gt; \"c\" 'd'&#13;\n\t&#218;&#128512;");
        assert!(can_giu_trang(" x") && can_giu_trang("x\u{a0}") && can_giu_trang("\u{2028}") && !can_giu_trang("x y"));
    }

    #[test]
    fn o_bo_ky_tu_cam_va_quote() {
        assert_eq!(o("a\u{1}b\u{1f}\tc").unwrap(), ("ab\tc".to_string(), false));
        assert!(o("=1+1").unwrap().1);
        assert!(o("#N/A").unwrap().1);
        assert_eq!(o(&"é".repeat(40_000)).unwrap().0.chars().count(), DAI_O);
        assert!(o("x\u{fffe}").is_err());
    }
}
