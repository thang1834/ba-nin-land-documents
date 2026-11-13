"""Generate only synthetic PDFs and ZIPs for CodexImportChecks.

Run python3 review-tests/make_import_fixtures.py <new-folder>, then point
SMARTDOC_LIBRARY_INPUTS at that folder. The destination must not already exist.
"""
from argparse import ArgumentParser
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def pdf(page_count, label):
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    pages = " ".join(f"{3 + 2 * index} 0 R" for index in range(page_count))
    objects.append(f"<< /Type /Pages /Kids [ {pages} ] /Count {page_count} >>".encode())
    font_id = 3 + 2 * page_count
    for index in range(page_count):
        content_id = 4 + 2 * index
        page = (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>")
        objects.append(page.encode())
        text = f"BT /F1 14 Tf 24 780 Td (Synthetic {label} - page {index + 1}) Tj ET\n".encode()
        objects.append(f"<< /Length {len(text)} >>\nstream\n".encode() + text + b"endstream")
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")

    document = bytearray(b"%PDF-1.4\n")
    offsets = []
    for object_id, content in enumerate(objects, 1):
        offsets.append(len(document))
        document.extend(f"{object_id} 0 obj\n".encode() + content + b"\nendobj\n")
    table_offset = len(document)
    table_size = len(offsets) + 1
    document.extend(f"xref\n0 {table_size}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        document.extend(f"{offset:010} 00000 n \n".encode())
    trailer = f"trailer\n<< /Size {table_size} /Root 1 0 R >>\nstartxref\n{table_offset}\n%%EOF\n"
    document.extend(trailer.encode())
    return bytes(document)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    destination = parser.parse_args().destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    root = destination / "Kho cũ"
    root.mkdir()
    first_lot = root / "Lô A"
    first_lot.mkdir()
    (first_lot / "AB 00001234-GCN.pdf").write_bytes(pdf(2, "A-GCN"))
    (first_lot / "AB 00001234-GT.pdf").write_bytes(pdf(4, "A-GT"))
    with ZipFile(root / "Lô A.zip", "w", ZIP_DEFLATED) as archive:
        for path in sorted(first_lot.iterdir()):
            archive.write(path, path.name)
    with ZipFile(root / "Lô B.zip", "w", ZIP_DEFLATED) as archive:
        archive.writestr("CD 00005678-GCN.pdf", pdf(3, "B-GCN"))
    (root / "Giấy rời.pdf").write_bytes(pdf(5, "loose"))
    (root / "Ghi chú.txt").write_text("Synthetic ignored note")
    maps = root / "Bản đồ"
    maps.mkdir()
    (maps / "example.dgn").write_bytes(b"ignored fixture")
    (root / "Empty").mkdir()

    # Same lot and file names, different PDF contents.
    other = destination / "Different" / "Lô A"
    other.mkdir(parents=True)
    (other / "AB 00001234-GCN.pdf").write_bytes(pdf(2, "other-GCN"))
    (other / "AB 00001234-GT.pdf").write_bytes(pdf(4, "other-GT"))
    with ZipFile(destination / "unsafe.zip", "w", ZIP_DEFLATED) as archive:
        archive.writestr("../escape.pdf", pdf(1, "escape"))

    outside = destination / "private-other.pdf"
    outside.write_bytes(pdf(1, "do not import"))
    links = destination / "Links"
    links.mkdir()
    (links / "EF 12345678-GCN.pdf").symlink_to(outside)
    (links / "sample.pdf").write_bytes(pdf(1, "safe"))


if __name__ == "__main__":
    main()
