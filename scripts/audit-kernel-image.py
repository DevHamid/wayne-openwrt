#!/usr/bin/env python3
"""Audit an Image.gz-dtb: decompress the gzip stream, parse the appended DTB,
and grep the decompressed Image for marker strings / report symbol addresses.

Image.gz-dtb layout (Linux 4.19 arm64, appended-dtb):
  [ gzip stream ][ pad to 8 ][ FDT blob (FDT_MAGIC 0xd00dfeed) ]

Plain gzip.decompress() fails because of the trailing DTB, so the stream is
decompressed incrementally with zlib.decompressobj and its eof/unused_data.
"""
import sys, zlib, struct, re, hashlib

FDT_MAGIC = 0xD00DFEED


def split_image(data):
    d = zlib.decompressobj(31)
    image = d.decompress(data)
    image += d.flush()
    if not d.eof:
        raise SystemExit("gzip stream did not reach eof")
    used = len(data) - len(d.unused_data)
    # appended DTB: scan forward from gzip end for the FDT magic (big endian)
    dtb = None
    off = None
    pos = used
    while pos + 4 <= len(data):
        if struct.unpack(">I", data[pos:pos + 4])[0] == FDT_MAGIC:
            dtb, off = data[pos:], pos
            break
        pos += 4
    return image, dtb, used, off


def dtb_size(dtb):
    return struct.unpack(">I", dtb[4:8])[0]


def dtb_model(dtb):
    size = dtb_size(dtb)
    blob = dtb[:size]
    strings_off, strings_len = struct.unpack(">II", blob[12:20])
    strings = blob[strings_off:strings_off + strings_len]
    off = struct.unpack(">I", blob[8:12])[0]  # off_dt_struct
    while off < len(blob):
        tok = struct.unpack(">I", blob[off:off + 4])[0]
        off += 4
        if tok == 1:  # FDT_BEGIN_NODE
            end = blob.index(b"\0", off)
            off = (end + 1 + 3) & ~3
        elif tok == 3:  # FDT_PROP
            ln, nameoff = struct.unpack(">II", blob[off:off + 8])
            off += 8
            val = blob[off:off + ln]
            off = (off + ln + 3) & ~3
            name = strings[nameoff:strings.index(b"\0", nameoff)].decode()
            if name == "model":
                return val.rstrip(b"\0").decode()
        elif tok == 4:  # FDT_END_NODE
            continue
        elif tok == 9:  # FDT_END
            break
    return "?"


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        print("usage: audit-kernel-image.py <Image.gz-dtb> [marker ...]")
        sys.exit(0)
    path = sys.argv[1]
    markers = sys.argv[2:]
    data = open(path, "rb").read()
    print(f"file={path} size={len(data)} sha256={hashlib.sha256(data).hexdigest()}")
    image, dtb, used, off = split_image(data)
    print(f"gzip_stream_bytes={used} image_bytes={len(image)} "
          f"image_sha256={hashlib.sha256(image).hexdigest()}")
    if dtb is None:
        print("dtb=NOT FOUND")
    else:
        print(f"dtb_offset={off} dtb_size={dtb_size(dtb)} model={dtb_model(dtb)}")
    for m in markers:
        needle = m.encode()
        hits = [x.start() for x in re.finditer(re.escape(needle), image)]
        print(f"marker {m!r}: {'FOUND' if hits else 'MISSING'} "
              f"count={len(hits)} offsets={[hex(h) for h in hits[:4]]}")
    out = path + ".Image"
    open(out, "wb").write(image)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
