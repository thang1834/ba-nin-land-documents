"""Thẻ CCCD từ PDF người dùng / điện thoại gửi (dời từ nhap_don_form 28/11/2026 — nhap_don_form re-export): mô-đun nhẹ, chỉ nạp
pypdf / Pillow / pypdfium2 khi gọi, để máy chủ trung tâm chạy được trong tiến trình con giải mã (trung_tam/giai_ma — BM-11) mà không
nạp cả mẫu đơn (don_dang_ky, openpyxl, python-docx)."""

CARD_RATIO_RANGE = (1.45, 1.75)          # rộng / cao của ảnh đã là tấm thẻ CCCD (85,6 × 54 mm ≈ 1,59)


def first_page_png(pdf):
    """Trang đầu của PDF quét thẻ CCCD → bytes PNG để KhoDon.save_image xử lý như ảnh chụp — thẻ chọn từ file PDF ở hộp Lưu (8501 và máy
    chủ trung tâm). Dựng như ocr/extract.render_pdf (pypdfium2, cùng tỉ lệ, cùng trần cạnh dài, PNG) nhưng CHỈ trang đầu, trong bộ nhớ
    (28/11/2026 — trước đó ghi PDF ra thư mục tạm rồi dựng mọi trang: PDF vài nghìn trang treo hàng phút). PDF hỏng / không có trang →
    ném lỗi (nơi gọi đổi thành câu 415)."""
    import io

    import pypdfium2 as pdfium

    import config
    from ocr import extract
    with config.PDFIUM_LOCK:
        document = pdfium.PdfDocument(pdf)
        try:
            if not len(document):
                raise ValueError('PDF không có trang nào')
            page = document[0]
            scale = min(extract.RENDER_SCALE, extract.MAX_RENDER_SIDE / max(*page.get_size(), 1.0))
            buffer = io.BytesIO()
            page.render(scale=scale).to_pil().save(buffer, 'PNG')
            return buffer.getvalue()
        finally:
            document.close()


def card_images_from_gt_pdf(pdf, max_pages=2):
    """"<Mã> - GT.pdf" app Bá Nin Quét gửi (mỗi trang A4 một mặt thẻ app ĐÃ cắt, đặt giữa trang — PdfExport.writePdf) → [(bytes JPEG,
    la_the)] cho tối đa `max_pages` trang đầu (mặt trước, mặt sau): ảnh lớn nhất nhúng trong trang; la_the = ảnh có tỉ lệ tấm thẻ (dùng
    thẳng như ảnh đã xử lý, không cắt lại). Trang không có ảnh nhúng → render cả trang (la_the False: KhoDon.save_image cắt như ảnh chụp).
    PDF hỏng → ném lỗi (nơi gọi giữ GT.pdf như cũ)."""
    import io

    from PIL import Image
    from pypdf import PdfReader

    def jpeg(image):
        if image.mode in ('RGBA', 'LA', 'P'):                 # góc bo của thẻ trong suốt → nền trắng như giấy in
            image = image.convert('RGBA')
            background = Image.new('RGB', image.size, (255, 255, 255))
            background.paste(image, mask=image.getchannel('A'))
            image = background
        buffer = io.BytesIO()
        image.convert('RGB').save(buffer, 'JPEG', quality=92)
        return buffer.getvalue()

    results = []
    for index, page_obj in enumerate(PdfReader(io.BytesIO(pdf)).pages[:max_pages]):
        try:
            embedded = [embedded.image for embedded in page_obj.images]
        except Exception:  # noqa: BLE001 — ảnh nhúng kiểu pypdf / Pillow không giải được: render trang
            embedded = []
        embedded = [largest for largest in embedded if largest is not None and largest.width >= 200 and largest.height >= 120]
        if embedded:
            largest = max(embedded, key=lambda image: image.width * image.height)
            results.append((jpeg(largest), CARD_RATIO_RANGE[0] <= largest.width / largest.height <= CARD_RATIO_RANGE[1]))      # thẻ nằm ngang như app xoay
            continue
        import pypdfium2 as pdfium

        import config
        from ocr import extract
        with config.PDFIUM_LOCK:
            document = pdfium.PdfDocument(pdf)
            try:
                page = document[index]
                scale = min(extract.RENDER_SCALE, extract.MAX_RENDER_SIDE / max(*page.get_size(), 1.0))
                results.append((jpeg(page.render(scale=scale).to_pil()), False))
            finally:
                document.close()
    return results
