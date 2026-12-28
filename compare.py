# Are two ws.py files the same build? python3 compare.py ws.py dist/ws.py
# The bytes can differ between machines (zlib), so the embedded files are compared after decompression.
import base64, gzip, re, sys

ENTRY = re.compile(rb'^    "([^"\n]+)": "([A-Za-z0-9+/=]*)",\n', re.M)


def parts(path):
    """The Python part, byte for byte, and the embedded files by name."""
    with open(path, "rb") as f:
        s = f.read()
    a = s.find(b"\nASSETS.update({\n")
    if a < 0:
        sys.exit("%s is not a built ws.py (or it has Windows line ends)." % path)
    b = s.index(b"})\n", a)
    files = {"the Python part": s[:a] + ENTRY.sub(b"", s[a:b]) + s[b:]}
    for name, text in ENTRY.findall(s[a:b]):
        data = base64.b64decode(text)
        name = name.decode()
        if name in files:  # one would hide the other from the comparison
            sys.exit("%s: the name %r is there twice, or is not a file's name." % (path, name))
        files[name] = gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
    return files


def main(one, two):
    x, y = parts(one), parts(two)
    differ = sorted(n for n in set(x) | set(y) if x.get(n) != y.get(n))
    if differ:
        print("Different: " + ", ".join(differ))
        return 1
    print("Same content: the Python part and %d embedded files." % (len(x) - 1))
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 compare.py <ws.py> <other ws.py>")
    sys.exit(main(*sys.argv[1:]))
