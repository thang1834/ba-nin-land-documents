"""Generate only synthetic PDFs and ZIPs for CodexImportChecks.

Run python3 review-tests/make_import_fixtures.py <new-folder>, then point
SMARTDOC_LIBRARY_INPUTS at that folder. The destination must not already exist.
"""
from argparse import ArgumentParser
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def pdf(n, tag):
    obj = [b'<< /Type /Catalog /Pages 2 0 R >>']
    refs = ' '.join(f'{3 + 2*i} 0 R' for i in range(n))
    obj.append(f'<< /Type /Pages /Kids [ {refs} ] /Count {n} >>'.encode())
    font = 3 + 2*n
    for i in range(n):
        obj.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 {font} 0 R >> >> /Contents {4+2*i} 0 R >>'.encode())
        payload=f'BT /F1 14 Tf 24 780 Td (Synthetic {tag} - page {1+i}) Tj ET\n'.encode()
        obj.append(f'<< /Length {len(payload)} >>\nstream\n'.encode()+payload+b'endstream')
    obj.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    out=bytearray(b'%PDF-1.4\n'); offsets=[0]
    for i, data in enumerate(obj,1):
        offsets.append(len(out)); out.extend(f'{i} 0 obj\n'.encode()+data+b'\nendobj\n')
    start=len(out)
    out.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for off in offsets[1:]: out.extend(f'{off:010} 00000 n \n'.encode())
    out.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode())
    return bytes(out)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    destination = parser.parse_args().destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    root = destination / "Kho cũ"
    root.mkdir()
    a = root/'Lô A'; a.mkdir()
    (a/'AB 00001234-GCN.pdf').write_bytes(pdf(2,'A-GCN'))
    (a/'AB 00001234-GT.pdf').write_bytes(pdf(4,'A-GT'))
    with ZipFile(root/'Lô A.zip','w',ZIP_DEFLATED) as z:
        for path in a.iterdir(): z.write(path,path.name)
    with ZipFile(root/'Lô B.zip','w',ZIP_DEFLATED) as z:
        z.writestr('CD 00005678-GCN.pdf',pdf(3,'B-GCN'))
    loose = root/'Giấy rời.pdf'; loose.write_bytes(pdf(5,'loose'))
    (root/'Ghi chú.txt').write_text('Synthetic ignored note')
    (root/'Bản đồ').mkdir();(root/'Bản đồ'/'example.dgn').write_bytes(b'ignored fixture')
    (root/'Empty').mkdir()
    # Additional independent selections to exercise same labels but different PDF contents.
    other=destination/'Different'/'Lô A'; other.mkdir(parents=True)
    (other/'AB 00001234-GCN.pdf').write_bytes(pdf(2,'other-GCN'))
    (other/'AB 00001234-GT.pdf').write_bytes(pdf(4,'other-GT'))
    bad = destination/'unsafe.zip'
    with ZipFile(bad,'w',ZIP_DEFLATED) as z:
        z.writestr('../escape.pdf',pdf(1,'escape'))
    outside = destination/'private-other.pdf'; outside.write_bytes(pdf(1,'do not import'))
    links = destination/'Links'; links.mkdir()
    (links/'EF 12345678-GCN.pdf').symlink_to(outside.resolve())
    (links/'sample.pdf').write_bytes(pdf(1,'safe'))


if __name__ == "__main__":
    main()
