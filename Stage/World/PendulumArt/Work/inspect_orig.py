import pathlib
p = pathlib.Path(r"E:\Projects\ThreeBody\Source\ThreeBody\ThreeBodyWorldDirector.cpp")
b = p.read_bytes()
print("bytes", len(b), "bom", b[:3] == b"\xef\xbb\xbf", "crlf", b.count(b"\r\n"), "lf", b.count(b"\n"))
s = b.decode("utf-8-sig")
lines = s.splitlines()
for i in range(1076, 1150):
    print(f"{i+1:4d}|{lines[i]!r}")
