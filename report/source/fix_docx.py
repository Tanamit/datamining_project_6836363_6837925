import re, sys, zipfile, shutil
src = sys.argv[1]
tmp = src + ".tmp"
zin = zipfile.ZipFile(src)
zout = zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED)
for item in zin.infolist():
    data = zin.read(item.filename)
    if item.filename == "word/document.xml":
        x = data.decode("utf-8")
        def fix(m):
            t = m.group(0)
            parts = {k: re.search(r"<w:%s\b[^>]*/>" % k, t) for k in ("top", "left", "bottom", "right")}
            return "<w:pBdr>" + "".join(parts[k].group(0) for k in ("top", "left", "bottom", "right") if parts[k]) + "</w:pBdr>"
        x = re.sub(r"<w:pBdr>.*?</w:pBdr>", fix, x)
        data = x.encode("utf-8")
    zout.writestr(item, data)
zout.close(); zin.close()
shutil.move(tmp, src)
print("fixed")
