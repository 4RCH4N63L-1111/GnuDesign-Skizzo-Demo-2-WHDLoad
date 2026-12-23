#!/usr/bin/env python3
"""Minimal DMS -> ADF converter (NOCOMP / SIMPLE / HEAVY1 / HEAVY2 only).
Usage: undms.py in.dms out.adf"""
import struct, sys

class Bits:
    def __init__(s, data): s.d = data; s.pos = 0          # bit position
    def peek(s, n):
        v = 0; p = s.pos
        for _ in range(n):
            byte = s.d[p >> 3] if (p >> 3) < len(s.d) else 0
            v = (v << 1) | ((byte >> (7 - (p & 7))) & 1); p += 1
        return v
    def drop(s, n): s.pos += n
    def get(s, n): v = s.peek(n); s.drop(n); return v

def canon(lens):
    """canonical (LHA style) code table: dict (len,code)->symbol"""
    tab = {}; code = 0
    for L in range(1, 33):
        for sym, l in enumerate(lens):
            if l == L: tab[(L, code)] = sym; code += 1
        code <<= 1
    return tab

def dec(bits, tab, single):
    if single is not None: return single
    code = 0
    for L in range(1, 33):
        code = (code << 1) | bits.get(1)
        s = tab.get((L, code))
        if s is not None: return s
    raise ValueError('bad huffman code')

class Heavy:
    def __init__(s): s.reset()
    def reset(s):
        s.text = bytearray(0x2000); s.loc = 0; s.lastlen = 0
        s.ct = s.cs = s.pt = s.ps = None
    def unpack(s, data, flags, size, heavy2):
        np, mask = (15, 0x1fff) if heavy2 else (14, 0x0fff)
        b = Bits(data); out = bytearray()
        if flags & 2:
            n = b.get(9)
            if n: s.ct = canon([b.get(5) for _ in range(n)] + [0]*(510-n)); s.cs = None
            else: s.cs = b.get(9)
            n = b.get(5)
            if n: s.pt = canon([b.get(4) for _ in range(n)] + [0]*(np-n)); s.ps = None
            else: s.ps = b.get(5)
        t = s.text
        while len(out) < size:
            c = dec(b, s.ct, s.cs)
            if c < 256:
                out.append(c); t[s.loc & mask] = c; s.loc += 1
            else:
                j = c - 253
                p = dec(b, s.pt, s.ps)
                if p != np - 1:
                    if p > 0: p = b.get(p - 1) | (1 << (p - 1))
                    s.lastlen = p
                i = s.loc - s.lastlen - 1
                for _ in range(j):
                    v = t[i & mask]; i += 1
                    out.append(v); t[s.loc & mask] = v; s.loc += 1
        return bytes(out[:size])

def unrle(d, size):
    out = bytearray(); i = 0
    while len(out) < size:
        a = d[i]; i += 1
        if a != 0x90: out.append(a); continue
        b = d[i]; i += 1
        if b == 0: out.append(0x90); continue
        a = d[i]; i += 1
        if b == 0xff: n = (d[i] << 8) | d[i+1]; i += 2
        else: n = b
        out += bytes([a]) * n
    return bytes(out)

def main(src, dst):
    d = open(src, 'rb').read()
    assert d[:4] == b'DMS!'
    info = struct.unpack('>I', d[8:12])[0]
    assert not info & 2, 'encrypted DMS not supported'
    adf = bytearray(80 * 11264); hv = Heavy(); p = 56; done = set()
    while p + 20 <= len(d) and d[p:p+2] == b'TR':
        tn, _, cl, ul1, ul2, fl, cm, usum, dsum, hsum = struct.unpack('>HHHHHBBHHH', d[p+2:p+20])
        pk = d[p+20:p+20+cl]; p += 20 + cl
        if not fl & 1: hv.reset()
        if cm == 0: u = pk[:ul2]
        elif cm == 1: u = unrle(pk, ul2)
        elif cm in (5, 6):
            u = hv.unpack(pk, fl, ul1 if fl & 4 else ul2, cm == 6)
            if fl & 4: u = unrle(u, ul2)
        else: raise SystemExit('unsupported mode %d' % cm)
        if sum(u) & 0xffff != usum: raise SystemExit('checksum error on track %d' % tn)
        if tn < 80 and ul2 == 11264: adf[tn*11264:(tn+1)*11264] = u; done.add(tn)
        else: print('skipping extra track', tn, 'len', ul2)
    open(dst, 'wb').write(adf)
    print('tracks ok:', len(done), 'missing:', sorted(set(range(80)) - done))

if __name__ == '__main__': main(*sys.argv[1:3])
