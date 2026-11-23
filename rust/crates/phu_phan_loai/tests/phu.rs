//! Gói xlsx viết tay (dạng Excel: sharedStrings, spans, ô thiếu, công thức dùng chung, calcChain). Trùng bản Python trên file openpyxl
//! viết ra thì kiểm ở tests/may_chu_trung_tam/test_phu_rust.py.

#![allow(clippy::unwrap_used)]

use std::io::{Cursor, Read, Write};

use phu_phan_loai::{KetQua, QuyChu, phu};
use zip::write::SimpleFileOptions;
use zip::{ZipArchive, ZipWriter};

const NS: &str = r#"xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main""#;
const CHUNG: &str = concat!(
    "<si><t>Mã tờ-thửa</t></si><si><t xml:space=\"preserve\"> Tên chủ </t></si><si><t>Ghi chú</t></si>",
    "<si><t>1_2</t></si><si><t>a_x005F_b</t></si>",
    "<si><r><rPr><b/></rPr><t>Tên </t></r><r><t>giàu</t></r><rPh sb=\"0\" eb=\"1\"><t>bỏ</t></rPh></si><si/>"
);
const DONG_DAU: &str =
    r#"<row r="1" spans="1:4"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="D1" t="s"><v>2</v></c></row>"#;

fn goi(sheet: &str, workbook: &str) -> Vec<u8> {
    goi_sua(sheet, workbook, |_, x| x)
}

/// Như `goi`, `sua(tên phần, nội dung)` đổi từng phần trước khi nén.
fn goi_sua(sheet: &str, workbook: &str, sua: impl Fn(&str, String) -> String) -> Vec<u8> {
    let rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
    let mut w = ZipWriter::new(Cursor::new(Vec::new()));
    let ds = [
        (
            "[Content_Types].xml",
            concat!(
                r#"<Types xmlns="ct"><Override PartName="/xl/worksheets/sheet1.xml" ContentType="x"/>"#,
                r#"<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>"#,
                r#"<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>"#,
                r#"<Override PartName="/xl/calcChain.xml" ContentType="y"/></Types>"#
            )
            .to_string(),
        ),
        (
            "_rels/.rels",
            format!(r#"<Relationships><Relationship Id="r" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>"#),
        ),
        (
            "xl/workbook.xml",
            format!(r#"<workbook {NS} xmlns:r="{rel}">{workbook}</workbook>"#),
        ),
        (
            "xl/_rels/workbook.xml.rels",
            format!(
                concat!(
                    r#"<Relationships><Relationship Id="rId1" Type="{0}/worksheet" Target="worksheets/sheet1.xml"/>"#,
                    r#"<Relationship Id="rId2" Type="{0}/styles" Target="styles.xml"/><Relationship Id="rId3" Type="{0}/sharedStrings" "#,
                    r#"Target="sharedStrings.xml"/><Relationship Id="rId4" Type="{0}/calcChain" Target="calcChain.xml"/><Relationship Id="rId5" Type="x" Target="u" TargetMode="External"/></Relationships>"#
                ),
                rel
            ),
        ),
        (
            "xl/styles.xml",
            format!(
                concat!(
                    r#"<styleSheet {}><fonts count="1"><font/></fonts><fills count="1"><fill/></fills><cellXfs count="2"><xf numFmtId="0" "#,
                    r#"fontId="0" fillId="0"/><xf numFmtId="14" fontId="0" fillId="0"/></cellXfs></styleSheet>"#
                ),
                NS
            ),
        ),
        ("xl/sharedStrings.xml", format!("<sst {NS}>{CHUNG}</sst>")),
        ("xl/calcChain.xml", "<calcChain/>".to_string()),
        ("xl/media/anh.bin", "giữ nguyên".to_string()),
        (
            "xl/worksheets/sheet1.xml",
            format!("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<worksheet {NS}><dimension ref=\"A1:D9\"/><sheetData>{DONG_DAU}{sheet}"),
        ),
    ];
    for (ten, x) in ds {
        w.start_file(ten, SimpleFileOptions::default()).unwrap();
        w.write_all(sua(ten, x).as_bytes()).unwrap();
    }
    w.finish().unwrap().into_inner()
}

const SO: &str =
    r#"<bookViews><workbookView activeTab="0"/></bookViews><sheets><sheet name="A" sheetId="3" r:id="rId1"/></sheets><extLst/>"#;

fn doc(b: &[u8], ten: &str) -> Option<String> {
    let mut z = ZipArchive::new(Cursor::new(b)).unwrap();
    let mut s = String::new();
    z.by_name(ten).ok()?.read_to_string(&mut s).unwrap();
    Some(s)
}

fn chay(sheet: &str, qc: &str) -> Result<(String, KetQua), String> {
    let b = goi(&format!("{sheet}</sheetData></worksheet>"), SO);
    let (ra, kq) = phu(&b, &QuyChu::doc(qc.as_bytes()).unwrap()).map_err(|e| e.to_string())?;
    Ok((doc(&ra, "xl/worksheets/sheet1.xml").unwrap(), kq))
}

#[test]
fn chi_sua_dong_can_giu_nguyen_phan_khac() {
    let khac = r#"<row r="2"  ht='20'><c r="A2"><v>1</v></c><!-- chú thích --><c r="B2" t="s"><v>6</v></c></row>"#;
    let duoi = "<row r=\"5\"/></sheetData><autoFilter ref=\"A1:D5\"/><extLst><ext uri='x'/></extLst></worksheet>";
    let b = goi(
        &format!(r#"{khac}<row r="3" spans="1:1" ht="9"><c r="A3" s="1" t="s"><v>3</v></c><c r="F3"><f>1+1</f><v>2</v></c></row>{duoi}"#),
        SO,
    );
    let qc = QuyChu::doc(r#"{"can":{"1_2":{"Ghi chú":"a\r\n<b>"}},"ho_so":{"1_2":"HS"},"ngoai":{}}"#.as_bytes()).unwrap();
    let (ra, kq) = phu(&b, &qc).unwrap();
    assert_eq!(kq.json(), r#"{"o": 1, "thua": 1, "thieu": 0, "ho_so": 1}"#);
    let x = doc(&ra, "xl/worksheets/sheet1.xml").unwrap();
    // ô vàng tới cột D (hết tiêu đề); B, C, D chưa có trong XML được tạo; F ngoài tiêu đề giữ nguyên, giá trị công thức đã tính còn
    let sua = concat!(
        r#"<row r="3" ht="9"><c r="A3" s="2" t="s"><v>3</v></c><c r="B3" s="3"/><c r="C3" s="3"/>"#,
        r#"<c r="D3" s="4" t="inlineStr"><is><t>a&#13;"#,
        "\n&lt;b&gt;</t></is></c>",
        r#"<c r="F3"><f>1+1</f><v>2</v></c></row>"#
    );
    assert!(x.ends_with(&format!("{khac}{sua}{duoi}")), "{x}");
    let k = doc(&ra, "xl/styles.xml").unwrap();
    assert!(k.contains(r#"<xf numFmtId="14" fontId="0" fillId="1" applyFill="1"/><xf numFmtId="0" fontId="0" fillId="1" borderId="0" xfId="0" applyFill="1"/><xf numFmtId="0" fontId="1" fillId="1" borderId="0" xfId="0" applyFill="1" applyFont="1"/>"#), "{k}");
    assert_eq!(doc(&ra, "xl/media/anh.bin").as_deref(), Some("giữ nguyên"));
    // thứ tự tính cũ bỏ đi, mở file là tính lại; calcPr đứng trước extLst
    assert!(doc(&ra, "xl/calcChain.xml").is_none());
    assert!(!doc(&ra, "xl/_rels/workbook.xml.rels").unwrap().contains("calcChain"));
    let loai = doc(&ra, "[Content_Types].xml").unwrap();
    assert!(!loai.contains("calcChain") && loai.contains(r#"PartName="/xl/worksheets/sheet2.xml""#));
    let wb = doc(&ra, "xl/workbook.xml").unwrap();
    assert!(
        wb.contains(
            r#"name="Quy chủ trên bản đồ" sheetId="4" state="visible" r:id="rId6"/></sheets><calcPr fullCalcOnLoad="1"/><extLst/>"#
        ),
        "{wb}"
    );
    let tab = doc(&ra, "xl/worksheets/sheet2.xml").unwrap();
    assert!(tab.contains(r#"<c r="F2" t="inlineStr"><is><t>Có</t></is></c>"#) && !tab.contains(r#"r="B2""#));
}

#[test]
fn gia_tri_da_dung_thi_giu() {
    let qc = r#"{"can":{"1_2":{"Tên chủ":"Tên giàu","Ghi chú":"ab"}}}"#;
    // chữ nhiều đoạn định dạng: gộp một đoạn (như openpyxl) để chữ đỏ đậm của ô hiện; 'a_x005F_b' openpyxl đọc thành 'a_b'
    let (x, kq) = chay(
        r#"<row><c t="s"><v>3</v></c><c t="s"><v>5</v></c><c r="D2" t="s"><v>4</v></c></row>"#,
        qc,
    )
    .unwrap();
    assert_eq!((kq.o, kq.thua), (2, 1));
    assert!(x.contains(r#"<row><c t="s"><v>3</v></c><c r="B2" s="2" t="inlineStr"><is><t>Tên giàu</t></is></c><c r="D2" s="2" t="inlineStr"><is><t>ab</t></is></c></row>"#), "{x}");
    let qc = r#"{"can":{"1_2":{"Tên chủ":"","Ghi chú":"a_b"}}}"#;
    let (x, _) = chay(
        r#"<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2" t="s"><v>6</v></c><c r="D2" t="s"><v>4</v></c></row>"#,
        qc,
    )
    .unwrap();
    assert!(
        x.contains(r#"<c r="B2" t="s" s="2"><v>6</v></c><c r="D2" t="s" s="2"><v>4</v></c>"#),
        "{x}"
    );
}

#[test]
fn khong_chac_thi_loi() {
    let qc = r#"{"can":{"1_2":{"Ghi chú":"=A1"},"7":{"Ghi chú":"x"}}}"#;
    let ma = r#"<row r="2"><c r="A2" t="s"><v>3</v></c>"#;
    for (sheet, cau) in [
        (
            format!(r#"{ma}<c r="D2"><f t="shared" si="0"/><v>1</v></c></row>"#),
            "công thức dùng chung",
        ),
        (r#"<row r="2"><c r="A2" s="1"><v>7</v></c></row>"#.to_string(), "có thể là ngày"),
        (r#"<row r="2"><c r="A2" t="d"><v>2026-01-01</v></c></row>"#.to_string(), "ngày ISO"),
        (r#"<row r="3"/><row r="2"><c r="A2"/></row>"#.to_string(), "tăng dần"),
        (r#"<row r="2"><c r="B2"/><c r="A2"/></row>"#.to_string(), "thứ tự"),
        (r#"<row r="2"><c r="A2" t="s"><v>99</v></c></row>"#.to_string(), "ô hỏng"),
        (r#"<row r="2"><c r="A2"><v>x</v></c></row>"#.to_string(), "ô số hỏng"),
        (format!("{ma}<c r=\"D2\" s=\"9\"/></row>"), "cellXfs"),
        (
            format!("{ma}</row></sheetData><mergeCells><mergeCell ref=\"B2:C2\"/></mergeCells><sheetData>"),
            "ô gộp",
        ),
    ] {
        let loi = chay(&sheet, qc).map(|_| ()).unwrap_err();
        assert!(loi.contains(cau), "{loi} / {cau}");
    }
    let qc = r#"{"can":{"1_2":{"Ghi chú":"khác"}}}"#;
    let loi = chay(&format!(r#"{ma}<c r="D2"><f t="shared" ref="D2:D3" si="0">A1</f></c></row>"#), qc)
        .map(|_| ())
        .unwrap_err();
    assert!(loi.contains("gốc của công thức"), "{loi}");
    // ô theo công thức dùng chung thì ghi đè được
    assert!(
        chay(&format!(r#"{ma}<c r="D2"><f t="shared" si="0"/></c></row>"#), qc)
            .unwrap()
            .0
            .contains("<t>khác</t>")
    );
    assert!(phu(b"khong phai zip", &QuyChu::doc(b"{}").unwrap()).is_err());
}

#[test]
fn tab_cu_bi_thay() {
    let so = concat!(
        r#"<bookViews><workbookView activeTab="0"/></bookViews><sheets><sheet name="Quy chủ trên bản đồ" sheetId="1" r:id="rId1"/></sheets>"#,
        r#"<definedNames><definedName name="a" localSheetId="0">1</definedName><definedName name="b">2</definedName></definedNames><calcPr calcId="1"/>"#
    );
    let b = goi("</sheetData></worksheet>", so);
    let (ra, kq) = phu(&b, &QuyChu::doc(b"{}").unwrap()).unwrap();
    assert_eq!(
        kq,
        KetQua {
            o: 0,
            thua: 0,
            thieu: 0,
            ho_so: 0
        }
    );
    let wb = doc(&ra, "xl/workbook.xml").unwrap();
    assert!(wb.contains(r#"r:id="rId6"/></sheets><definedNames><definedName name="b">2</definedName></definedNames><calcPr calcId="1" fullCalcOnLoad="1"/>"#), "{wb}");
    assert_eq!(wb.matches("<sheet ").count(), 1);
    assert!(doc(&ra, "xl/worksheets/sheet1.xml").is_none() && doc(&ra, "xl/worksheets/sheet2.xml").is_some());
}

type SuaPhan = dyn Fn(&str, String) -> String;

/// openpyxl đọc theo [Content_Types].xml, theo không gian tên, bỏ phần tử lạ: chỗ hai cách đọc có thể khác thì lỗi để Python làm.
#[test]
fn goi_doc_khac_openpyxl_thi_loi() {
    let qc = QuyChu::doc(r#"{"can":{"1_2":{"Ghi chú":"x"}}}"#.as_bytes()).unwrap();
    let dong = r#"<row r="2"><c r="A2" t="s"><v>3</v></c></row></sheetData></worksheet>"#;
    let ns_sai = SO.replace(r#"r:id="rId1""#, r#"xmlns:q="khac" q:id="rId1""#);
    let cac: [(&str, Box<SuaPhan>, &str); 6] = [
        (
            "[Content_Types].xml",
            Box::new(|t, x| {
                if t == "[Content_Types].xml" {
                    x.replace("sheet.main+xml", "sheet.macroEnabled.main+xml")
                } else {
                    x
                }
            }),
            "workbook",
        ),
        (
            "[Content_Types].xml",
            Box::new(|t, x| {
                if t == "[Content_Types].xml" {
                    x.replace(r#"PartName="/xl/sharedStrings.xml""#, r#"PartName="/xl/khac.xml""#)
                } else {
                    x
                }
            }),
            "sharedStrings",
        ),
        (
            "styles",
            Box::new(|t, x| {
                if t == "xl/styles.xml" {
                    x.replace("<cellXfs count=\"2\">", "<cellXfs count=\"2\"><row/>")
                } else {
                    x
                }
            }),
            "<xf> lạ",
        ),
        (
            "styles",
            Box::new(|t, x| {
                if t == "xl/styles.xml" {
                    x.replace(r#"numFmtId="14" fontId="0" fillId="0""#, r#"numFmtId="14" fontId="0" fillId="1_0""#)
                } else {
                    x
                }
            }),
            "fillId",
        ),
        (
            ".rels",
            Box::new(|t, x| {
                if t == "xl/_rels/workbook.xml.rels" {
                    x.replace(r#"<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>"#, r#"<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"></Relationship>"#)
                } else {
                    x
                }
            }),
            ".rels lạ",
        ),
        ("r:id", Box::new(|_, x| x), "r:id"),
    ];
    for (i, (ten, sua, cau)) in cac.iter().enumerate() {
        let so = if i == 5 { ns_sai.as_str() } else { SO };
        let loi = phu(&goi_sua(dong, so, sua), &qc).map(|_| ()).expect_err(ten).to_string();
        assert!(loi.contains(cau), "{ten}: {loi}");
    }
    // phần tử lạ trong <sheets> (openpyxl đọc là sheet), sheet trỏ phần không có
    for (so, cau) in [
        (
            SO.replace("</sheets>", r#"<la name="B" sheetId="4" r:id="rId1"/></sheets>"#),
            "lạ trong <sheets>",
        ),
        (
            SO.replace("</sheets>", r#"<sheet name="B" sheetId="4" r:id="rId9"/></sheets>"#),
            "không có phần",
        ),
    ] {
        let loi = phu(&goi(dong, &so), &qc).map(|_| ()).unwrap_err().to_string();
        assert!(loi.contains(cau), "{loi}");
    }
    let b = goi_sua(dong, SO, |t, x| {
        if t == "xl/_rels/workbook.xml.rels" {
            x.replace("worksheets/sheet1.xml", "worksheets/khong.xml")
        } else {
            x
        }
    });
    assert!(phu(&b, &qc).map(|_| ()).unwrap_err().to_string().contains("không có trong gói"));
    // kiểu ô "-1" / "1_0" / ngoài bảng (openpyxl đọc thành xf khác khi bảng có thêm xf), không gian tên lạ
    for (sheet, cau) in [
        (r#"<row r="2" s="-1"><c r="A2" t="s"><v>3</v></c></row>"#, "ngoài bảng cellXfs"),
        (
            r#"<row r="2"><c r="A2" t="s"><v>3</v></c><c r="B2" s = '1_0'/></row>"#,
            "ngoài bảng cellXfs",
        ),
        (
            r#"<row r="2"><c r="A2" t="s"><v>3</v></c></row><row r="3"><c r="A3" style="2"/></row>"#,
            "ngoài bảng cellXfs",
        ),
    ] {
        let b = goi(&format!("{sheet}</sheetData></worksheet>"), SO);
        let loi = phu(&b, &qc).map(|_| ()).unwrap_err().to_string();
        assert!(loi.contains(cau), "{loi}");
    }
    for (phan, cu) in [
        (
            "xl/worksheets/sheet1.xml",
            "<worksheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"",
        ),
        (
            "xl/sharedStrings.xml",
            "<sst xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"",
        ),
        (
            "xl/styles.xml",
            "<styleSheet xmlns=\"http://schemas.openxmlformats.org/spreadsheetml/2006/main\"",
        ),
    ] {
        let b = goi_sua(dong, SO, |t, x| {
            if t == phan {
                x.replace(cu, "<x xmlns=\"khac\"")
                    .replacen("<x", cu.split(' ').next().unwrap_or(""), 1)
            } else {
                x
            }
        });
        assert!(phu(&b, &qc).is_err(), "{phan}");
    }
    // <col> hỏng: openpyxl sửa lại khi ghi, bản phủ chép nguyên
    let b = goi_sua(dong, SO, |t, x| {
        if t == "xl/worksheets/sheet1.xml" {
            x.replace("<sheetData>", r#"<cols><col min="4" max="0" width="9"/></cols><sheetData>"#)
        } else {
            x
        }
    });
    assert!(phu(&b, &qc).map(|_| ()).unwrap_err().to_string().contains("<col> hỏng"));
    // quan hệ kiểu lạ không phải chartsheet: openpyxl vẫn đọc là worksheet
    let b = goi_sua(dong, SO, |t, x| {
        if t == "xl/_rels/workbook.xml.rels" {
            x.replacen("/worksheet\"", "/la\"", 1)
        } else {
            x
        }
    });
    assert_eq!(phu(&b, &qc).unwrap().1.thua, 1);
}
