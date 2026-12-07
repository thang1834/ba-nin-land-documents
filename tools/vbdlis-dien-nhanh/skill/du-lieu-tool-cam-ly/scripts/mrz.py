# Ngày sinh + giới tính từ dòng MRZ của CCCD kẹp trong đơn đăng ký (PDF)
# Dùng: python3 mrz.py "<đơn.pdf>" <CCCD 12 số>   → in "dd/mm/yyyy Nam|Nữ" hoặc "None"
import re, subprocess, sys, tempfile, os
import pypdfium2 as pdfium
W = [7, 3, 1]
cd = lambda s: str(sum(int(c) * W[i % 3] for i, c in enumerate(s)) % 10)
fix = lambda s: s.replace('O', '0').replace('Q', '0').replace('D', '0')
def mrz(pdf_path, cccd):
    pdf = pdfium.PdfDocument(pdf_path)
    tmp = os.path.join(tempfile.gettempdir(), '_mrz.png')
    for i in range(len(pdf) - 1, -1, -1):
        im = pdf[i].render(scale=4).to_pil().convert('L'); w, h = im.size
        for crop in (im, im.crop((0, h // 2, w, h)), im.crop((0, 0, w, h // 2))):
            crop.save(tmp)
            t = subprocess.run(['tesseract', tmp, '-', '--psm', '6'], capture_output=True, text=True).stdout
            s = t.upper().replace(' ', '')
            for m in re.finditer(r'([0-9OQD]{6})([0-9OQD])([MF])([0-9OQD]{6})([0-9OQD])VNM', s):
                d = fix(m.group(1))
                if cd(d) == fix(m.group(2)) and d[:2] == cccd[4:6]:
                    nam = ('19' if int(cccd[3]) < 2 else '20') + d[:2]
                    return f'{d[4:6]}/{d[2:4]}/{nam}', ('Nam' if m.group(3) == 'M' else 'Nữ')
    return None
if __name__ == '__main__':
    print(mrz(sys.argv[1], sys.argv[2]))
