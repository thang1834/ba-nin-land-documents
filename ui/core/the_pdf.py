"""Thẻ CCCD từ PDF người dùng / điện thoại gửi (dời từ nhap_don_form 28/11/2026 — nhap_don_form vẫn giữ tên cũ): mô-đun nhẹ, chỉ nạp
pypdf / Pillow / pypdfium2 khi gọi, để máy chủ trung tâm chạy được trong tiến trình con giải mã (trung_tam/giai_ma — BM-11) mà không
nạp cả mẫu đơn (don_dang_ky, openpyxl, python-docx)."""

TI_LE_THE = (1.45, 1.75)          # rộng / cao của ảnh đã là tấm thẻ CCCD (85,6 × 54 mm ≈ 1,59)


def trang_dau_pdf(pdf):
    """Trang đầu của PDF quét thẻ CCCD → bytes PNG để KhoDon.luu_anh xử lý như ảnh chụp — thẻ chọn từ file PDF ở hộp Lưu (8501 và máy
    chủ trung tâm). Dựng như ocr/extract.render_pdf (pypdfium2, cùng tỉ lệ, cùng trần cạnh dài, PNG) nhưng CHỈ trang đầu, trong bộ nhớ
    (28/11/2026 — trước đó ghi PDF ra thư mục tạm rồi dựng mọi trang: PDF vài nghìn trang treo hàng phút). PDF hỏng / không có trang →
    ném lỗi (nơi gọi đổi thành câu 415)."""
    import io

    import pypdfium2 as pdfium

    import config
    from ocr import extract
    with config.KHOA_PDFIUM:
        doc = pdfium.PdfDocument(pdf)
        try:
            if not len(doc):
                raise ValueError('PDF không có trang nào')
            p = doc[0]
            sc = min(extract.RENDER_SCALE, extract.MAX_RENDER_SIDE / max(*p.get_size(), 1.0))
            b = io.BytesIO()
            p.render(scale=sc).to_pil().save(b, 'PNG')
            return b.getvalue()
        finally:
            doc.close()


def the_tu_gt_pdf(pdf, toi_da=2):
    """"<Mã> - GT.pdf" app Bá Nin Quét gửi (mỗi trang A4 một mặt thẻ app ĐÃ cắt, đặt giữa trang — PdfExport.writePdf) → [(bytes JPEG,
    la_the)] cho tối đa `toi_da` trang đầu (mặt trước, mặt sau): ảnh lớn nhất nhúng trong trang; la_the = ảnh có tỉ lệ tấm thẻ (dùng
    thẳng như ảnh đã xử lý, không cắt lại). Trang không có ảnh nhúng → render cả trang (la_the False: KhoDon.luu_anh cắt như ảnh chụp).
    PDF hỏng → ném lỗi (nơi gọi giữ GT.pdf như cũ)."""
    import io

    from PIL import Image
    from pypdf import PdfReader

    def jpeg(im):
        if im.mode in ('RGBA', 'LA', 'P'):                 # góc bo của thẻ trong suốt → nền trắng như giấy in
            im = im.convert('RGBA')
            nen = Image.new('RGB', im.size, (255, 255, 255))
            nen.paste(im, mask=im.getchannel('A'))
            im = nen
        b = io.BytesIO()
        im.convert('RGB').save(b, 'JPEG', quality=92)
        return b.getvalue()

    ra = []
    for i, trang in enumerate(PdfReader(io.BytesIO(pdf)).pages[:toi_da]):
        try:
            anh = [x.image for x in trang.images]
        except Exception:  # noqa: BLE001 — ảnh nhúng kiểu pypdf / Pillow không giải được: render trang
            anh = []
        anh = [a for a in anh if a is not None and a.width >= 200 and a.height >= 120]
        if anh:
            a = max(anh, key=lambda x: x.width * x.height)
            ra.append((jpeg(a), TI_LE_THE[0] <= a.width / a.height <= TI_LE_THE[1]))      # thẻ nằm ngang như app xoay
            continue
        import pypdfium2 as pdfium

        import config
        from ocr import extract
        with config.KHOA_PDFIUM:
            doc = pdfium.PdfDocument(pdf)
            try:
                p = doc[i]
                sc = min(extract.RENDER_SCALE, extract.MAX_RENDER_SIDE / max(*p.get_size(), 1.0))
                ra.append((jpeg(p.render(scale=sc).to_pil()), False))
            finally:
                doc.close()
    return ra
