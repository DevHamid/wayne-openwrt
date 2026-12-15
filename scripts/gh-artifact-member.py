#!/usr/bin/env python3
"""Fetch ONE member of a GitHub Actions artifact by HTTP range requests.

The `wayne-openwrt` artifact is ~250 MB; the only member this repo ever needs
is `kernel/out/arch/arm64/boot/Image.gz-dtb` (~15 MB). This reads the zip
central directory and streams just that member, so no full artifact is ever
written to disk (the host disk is the constraint on the Wayne work).

usage: gh_artifact_file.py <owner/repo> <run_id> <artifact_name> <member> <out>
       gh_artifact_file.py ... <member> -      # list matching member names
"""
import json, struct, subprocess, sys, urllib.request, zlib


def opener():
    # follow the redirect WITHOUT the Authorization header: the signed blob URL
    # rejects a foreign Authorization header
    class NoAuthRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return urllib.request.Request(newurl, method=req.get_method())
    return urllib.request.build_opener(NoAuthRedirect)


def main():
    repo, run_id, art_name, member, out = sys.argv[1:6]
    meta = json.loads(subprocess.check_output([
        "gh", "api", f"repos/{repo}/actions/runs/{run_id}/artifacts",
        "--jq", f'.artifacts[]|select(.name=="{art_name}")']))
    tok = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
    op = opener()
    resp = op.open(urllib.request.Request(
        meta["archive_download_url"],
        headers={"Authorization": f"token {tok}"}))
    final = resp.geturl()
    resp.close()

    def rng(a, b):
        return op.open(urllib.request.Request(
            final, headers={"Range": f"bytes={a}-{b}"})).read()

    total = int(op.open(urllib.request.Request(
        final, method="HEAD")).headers["Content-Length"])
    print("artifact_bytes", total)
    tail = rng(max(0, total - 66000), total - 1)
    i = tail.rfind(b"PK\x05\x06")
    cd_size, cd_off = struct.unpack("<II", tail[i + 12:i + 20])
    cd = rng(cd_off, cd_off + cd_size - 1)
    pos, found, names = 0, None, []
    while pos < len(cd) and cd[pos:pos + 4] == b"PK\x01\x02":
        nlen, elen, clen = struct.unpack("<HHH", cd[pos + 28:pos + 34])
        name = cd[pos + 46:pos + 46 + nlen].decode()
        lho = struct.unpack("<I", cd[pos + 42:pos + 46])[0]
        names.append(name)
        if name == member:
            found = lho
            break
        pos += 46 + nlen + elen + clen
    if out == "-" or not found:
        for n in names:
            if "Image" in n or "kernel-source" in n:
                print(" ", n)
        if not found:
            sys.exit(1)
        return

    lh = rng(found, found + 59)
    lnlen, lelen = struct.unpack("<HH", lh[26:30])
    start = found + 30 + lnlen + lelen
    # flag 0x8 (data descriptor) makes the central-directory csize unreliable:
    # stream forward and stop at the deflate end-of-stream marker
    d = zlib.decompressobj(-15)
    inbuf, chunks, pos = b"", [], start
    while not d.eof:
        inbuf += rng(pos, pos + 262143)
        pos += 262144
        chunks.append(d.decompress(inbuf))
        inbuf = d.unconsumed_tail
    chunks.append(d.flush())
    data = b"".join(chunks)
    open(out, "wb").write(data)
    print(f"member={member} wrote={out} bytes={len(data)}")


if __name__ == "__main__":
    main()
