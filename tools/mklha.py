#!/usr/bin/env python3
"""Write an LHA archive (-lh5- compression, level 1 headers, OS 'A' = Amiga).

mklha.py out.lha basedir file...

Each file is stored under the path it has relative to basedir; directories in
the path become level 1 directory extension headers, as Amiga LhA writes them.
"""
import heapq, os, struct, sys, time

DICBIT, MAXMATCH, THRESHOLD = 13, 256, 3
NC, NT, NP = 256 + MAXMATCH - THRESHOLD + 1, 19, DICBIT + 1
CBIT, TBIT, PBIT = 9, 5, 4


def crc16(data):
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


class Bits:
    def __init__(s):
        s.out, s.acc, s.n = bytearray(), 0, 0

    def put(s, n, v):
        for i in range(n - 1, -1, -1):
            s.acc = (s.acc << 1) | ((v >> i) & 1)
            s.n += 1
            if s.n == 8:
                s.out.append(s.acc); s.acc = s.n = 0

    def flush(s):
        if s.n:
            s.out.append(s.acc << (8 - s.n)); s.acc = s.n = 0
        return bytes(s.out)


def lengths(freq, limit=16):
    """Huffman code lengths; None for a single symbol (caller handles it)."""
    used = [i for i, f in enumerate(freq) if f]
    if len(used) < 2:
        return None
    f = list(freq)
    while True:
        heap = [(f[i], i, (i,)) for i in used]
        heapq.heapify(heap)
        ln = [0] * len(freq)
        k = len(freq)
        while len(heap) > 1:
            a, b = heapq.heappop(heap), heapq.heappop(heap)
            for s in a[2] + b[2]:
                ln[s] += 1
            heapq.heappush(heap, (a[0] + b[0], k, a[2] + b[2])); k += 1
        if max(ln) <= limit:
            return ln
        f = [(x + 1) // 2 if x else 0 for x in f]


def codes(ln):
    """Canonical codes in the order LHA's make_table expects."""
    code, nxt = [0] * len(ln), 0
    for L in range(1, 17):
        for i, l in enumerate(ln):
            if l == L:
                code[i] = nxt; nxt += 1
        nxt <<= 1
    return code


def lz77(data):
    """Greedy matching with hash chains: list of ('L', byte) / ('M', len, pos)."""
    out, head, prev, i, n = [], {}, {}, 0, len(data)
    window = 1 << DICBIT
    def insert(j):
        if j + 2 < n:
            k = data[j:j + 3]
            prev[j] = head.get(k); head[k] = j
    while i < n:
        best_len = best_pos = 0
        if i + 2 < n:
            j, chain = head.get(data[i:i + 3]), 0
            while j is not None and i - j <= window and chain < 256:
                l = 0
                while l < MAXMATCH and i + l < n and data[j + l] == data[i + l]:
                    l += 1
                if l > best_len:
                    best_len, best_pos = l, i - j - 1
                    if l == MAXMATCH:
                        break
                j, chain = prev.get(j), chain + 1
        if best_len >= THRESHOLD:
            out.append(('M', best_len, best_pos))
            for k in range(best_len):
                insert(i + k)
            i += best_len
        else:
            out.append(('L', data[i])); insert(i); i += 1
    return out


def lh5(data):
    toks, bits = lz77(data), Bits()
    for start in range(0, len(toks), 0xFFFF):
        block = toks[start:start + 0xFFFF]
        cf, pf = [0] * NC, [0] * NP
        for t in block:
            if t[0] == 'L':
                cf[t[1]] += 1
            else:
                cf[t[1] - THRESHOLD + 256] += 1
                pf[t[2].bit_length()] += 1
        bits.put(16, len(block))
        cl = lengths(cf)
        if cl is None:                                   # one C symbol
            sym = [i for i, f in enumerate(cf) if f][0]
            bits.put(TBIT, 0); bits.put(TBIT, 0); bits.put(CBIT, 0); bits.put(CBIT, sym)
            cl, cc = [0] * NC, [0] * NC
        else:
            cc = codes(cl)
            n = NC
            while n > 0 and cl[n - 1] == 0:
                n -= 1
            # run-length coding of the C lengths -> T symbols
            tsyms, i = [], 0
            while i < n:
                k = cl[i]; i += 1
                if k == 0:
                    cnt = 1
                    while i < n and cl[i] == 0:
                        i += 1; cnt += 1
                    if cnt <= 2:
                        tsyms += [(0, None)] * cnt
                    elif cnt <= 18:
                        tsyms.append((1, (4, cnt - 3)))
                    elif cnt == 19:
                        tsyms += [(0, None), (1, (4, 15))]
                    else:
                        tsyms.append((2, (CBIT, cnt - 20)))
                else:
                    tsyms.append((k + 2, None))
            tf = [0] * NT
            for s, _ in tsyms:
                tf[s] += 1
            tl = lengths(tf)
            if tl is None:
                tsym = [i for i, f in enumerate(tf) if f][0]
                bits.put(TBIT, 0); bits.put(TBIT, tsym)
                tl, tc = [0] * NT, [0] * NT
            else:
                tc = codes(tl)
                write_pt_len(bits, tl, NT, TBIT, 3)
            bits.put(CBIT, n)
            for s, extra in tsyms:
                bits.put(tl[s], tc[s])
                if extra:
                    bits.put(*extra)
        pl = lengths(pf)
        if pl is None:
            used = [i for i, f in enumerate(pf) if f]
            bits.put(PBIT, 0); bits.put(PBIT, used[0] if used else 0)
            pl, pc = [0] * NP, [0] * NP
        else:
            pc = codes(pl)
            write_pt_len(bits, pl, NP, PBIT, -1)
        for t in block:
            if t[0] == 'L':
                bits.put(cl[t[1]], cc[t[1]])
            else:
                c = t[1] - THRESHOLD + 256
                bits.put(cl[c], cc[c])
                p = t[2].bit_length()
                bits.put(pl[p], pc[p])
                if p > 1:
                    bits.put(p - 1, t[2] & ((1 << (p - 1)) - 1))
    return bits.flush()


def write_pt_len(bits, ln, n, nbit, special):
    while n > 0 and ln[n - 1] == 0:
        n -= 1
    bits.put(nbit, n)
    i = 0
    while i < n:
        k = ln[i]; i += 1
        if k <= 6:
            bits.put(3, k)
        else:
            bits.put(k - 3, (1 << (k - 3)) - 2)
        if i == special:
            while i < 6 and ln[i] == 0:
                i += 1
            bits.put(2, (i - 3) & 3)


def dostime(t):
    lt = time.localtime(t)
    return ((lt.tm_year - 1980) << 25 | lt.tm_mon << 21 | lt.tm_mday << 16 |
            lt.tm_hour << 11 | lt.tm_min << 5 | lt.tm_sec // 2)


def entry(path, name, dirpath):
    data = open(path, 'rb').read()
    packed, method = lh5(data), b'-lh5-'
    if len(packed) >= len(data):                 # incompressible: store
        packed, method = data, b'-lh0-'
    # optional directory extended header: type 2, path with $ff separators,
    # then the size of the next extended header (0 = none)
    ext = b''
    if dirpath:
        ext = b'\x02' + dirpath.encode('latin-1').replace(b'/', b'\xff') + b'\xff' + b'\0\0'
    fn = name.encode('latin-1')
    # level 1 base header (after the size and checksum bytes); the skip size
    # covers the extended headers plus the packed data
    base = (method + struct.pack('<IIIBB', len(ext) + len(packed), len(data),
                                 dostime(os.path.getmtime(path)), 0x00, 1)
            + bytes([len(fn)]) + fn + struct.pack('<H', crc16(data)) + b'A'
            + struct.pack('<H', len(ext)))
    out = bytes([len(base), sum(base) & 0xFF]) + base + ext + packed
    return out, method.decode(), len(data), len(packed)


def main(out, basedir, *files):
    blob = b''
    for f in files:
        rel = os.path.relpath(f, basedir).replace(os.sep, '/')
        d, _, name = rel.rpartition('/')
        e, m, ul, pl = entry(f, name, d)
        blob += e
        print('%-6s %6d -> %6d  %s' % (m, ul, pl, rel))
    open(out, 'wb').write(blob + b'\0')
    print('wrote', out, len(blob) + 1, 'bytes')


if __name__ == '__main__':
    main(*sys.argv[1:])
