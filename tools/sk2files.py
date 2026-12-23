#!/usr/bin/env python3
"""Skizzo Demo 2 file extractor (Tax / Gnu Design "Protection & Trackloader
System V5.1").

Usage: sk2files.py DISKDIR [OUTDIR]
  DISKDIR holds Skizzo2-1.adf .. Skizzo2-4.adf.
  Lists the directory and, with OUTDIR, writes every file (decrypted, header
  stripped; GP11-packed files also unpacked to NAME.unp).

Disk format, as read by the loader at $50000 (relocated to $5080):
  directory: disk 1, sectors 3-12 (not encrypted), $11c entries of $12 bytes
    +0 id (4 chars)  +4.w first sector  +6.w end sector (exclusive)
    +8.l checksum    +c.b disk ('1'-'4') +d.b memory type  +e.l size
    ends with id 'END!'
  file data: sectors [first, end) of that disk, every long XORed with 'SzII';
    first long is 'DSK'+disk; checksum = sum of all longs (incl. header) of
    the first (end-first)*512-4 bytes.
"""
import struct, sys, os

KEY = 0x537a4949  # 'SzII'

def load(d):
    return [open(os.path.join(d, 'Skizzo2-%d.adf' % i), 'rb').read() for i in range(1, 5)]

def directory(disks):
    raw = disks[0][3 * 512:13 * 512]
    out = []
    for i in range(0x11c):
        e = raw[i * 0x12:(i + 1) * 0x12]
        if e[:4] == b'END!':
            break
        fid, s, t, ck, dk, mt, sz = struct.unpack('>4sHHIBBI', e)
        out.append(dict(id=fid, first=s, end=t, ck=ck, disk=dk, mem=mt, size=sz))
    return out

def readfile(disks, e):
    img = disks[e['disk'] - 0x31]
    raw = img[e['first'] * 512:e['end'] * 512]
    longs = [struct.unpack('>I', raw[i:i + 4])[0] ^ KEY for i in range(0, len(raw), 4)]
    n = ((e['end'] - e['first']) * 512 - 4) // 4   # what the loader sums
    ck = sum(longs[:n + 1]) & 0xffffffff
    data = b''.join(struct.pack('>I', v) for v in longs)
    return data, ck

def gp11(p, size):
    """unpack a 'GP11' file: port of the decruncher at $510b8 (LZ stage read
    backwards from the end, then an optional RLE stage). Returns size bytes."""
    assert p[:4] == b'GP11'
    tab = p[4:8]                                    # $4-$7(a5)
    srcend, dst, lzend = struct.unpack('>III', p[8:20])  # $8/$c/$10(a5)
    esc0, esc1 = p[20], p[21]                       # $14/$15(a5)
    mem = bytearray(max(lzend, dst + size) + 16)
    st = {'a0': srcend, 'd5': 1}
    def getl():
        st['a0'] -= 4
        return struct.unpack('>I', p[st['a0']:st['a0'] + 4])[0]
    def bit():                       # lsr.l #1,d5 / bne / move.l -(a0),d5 / roxr.l #1,d5
        d5 = st['d5']; c = d5 & 1; d5 >>= 1
        if d5 == 0:
            v = getl(); c = v & 1; d5 = (v >> 1) | 0x80000000
        st['d5'] = d5
        return c
    def bits(n):
        v = 0
        for _ in range(n): v = (v << 1) | bit()
        return v
    d1 = getl()
    if d1 & 0xff:
        v = getl(); st['d5'] = ((v >> 1) | 0x80000000) >> (((d1 & 0xff) - 1) & 63)
    d1 >>= 8
    a3 = lzend; a2 = a3 - d1
    while True:
        if not bit():                               # literal run
            d2 = 0
            while True:
                v = bits(2); d2 += v
                if v != 3: break
            d2 += 1
            for _ in range(d2):
                a3 -= 1; mem[a3] = bits(8)
            if not a2 < a3: break
        idx = bits(2)                               # match
        d0 = tab[idx]; d2 = idx
        if idx == 3:
            if not bit(): d0 = 7
            d3 = bits(d0)
            while True:
                v = bits(3); d2 += v
                if v != 7: break
        else:
            d3 = bits(d0)
        d2 += 2
        a1 = a3 + d3 + 1
        for _ in range(d2):
            a1 -= 1; a3 -= 1; mem[a3] = mem[a1]
        if not a2 < a3: break
    if esc0 == esc1:
        return bytes(mem[a3:a3 + size])
    out = bytearray(); i = a3                      # RLE stage, a3 -> lzend
    while i < lzend and len(out) < size:
        b = mem[i]; i += 1
        if b == esc0:
            n = mem[i]; i += 1
            if n == 0: out.append(b); continue
            v = mem[i]; i += 1; out += bytes([v]) * (n + 1)
        elif b == esc1:
            n = mem[i]; i += 1
            if n == 0: out.append(b); continue
            out += bytes(n + 1)
        else:
            out.append(b)
    return bytes(out[:size])

def main():
    disks = load(sys.argv[1])
    outd = sys.argv[2] if len(sys.argv) > 2 else None
    for e in directory(disks):
        data, ck = readfile(disks, e)
        hdr = data[:4]
        body = data[4:(e['end'] - e['first']) * 512]
        ok = 'ok' if ck == e['ck'] and hdr == b'DSK' + bytes([e['disk']]) else 'BAD'
        print('%-4s disk %c sec %4d-%4d size %6x mem %02x ck %s  %s' % (
            e['id'].decode('latin1'), e['disk'], e['first'], e['end'], e['size'], e['mem'], ok, body[:4]))
        if outd:
            os.makedirs(outd, exist_ok=True)
            name = os.path.join(outd, e['id'].decode('latin1').replace('/', '_'))
            open(name, 'wb').write(body)
            if body[:4] == b'GP11':
                open(name + '.unp', 'wb').write(gp11(data[4:], e['size']))

if __name__ == '__main__':
    main()
