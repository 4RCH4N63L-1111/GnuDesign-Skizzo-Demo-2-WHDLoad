#!/usr/bin/env python3
"""Minimal two-pass 68000 assembler for the WHDLoad slaves (Neverwhere, Skizzo Demo 2).

Handles exactly the instruction forms and directives the slave sources use
and refuses anything else.  Constants come from the official whdload.i.
Output: AmigaDOS hunk executable with a single code hunk and no relocations
(the slave only uses PC-relative references to itself).

asm68k.py source.asm whdload.i out.slave [listing.txt]
"""
import re, struct, sys

# ---------------------------------------------------------------- constants
def whdload_constants(path):
    c = {}
    off = None
    for line in open(path, errors='replace'):
        line = line.split(';')[0].rstrip()
        m = re.match(r'\s*BITDEF\s+WHDL,(\w+),(\d+)', line)
        if m: c['WHDLF_' + m.group(1)] = 1 << int(m.group(2)); continue
        m = re.match(r'(TDREASON_\w+)\s*=\s*(-?\d+)', line)
        if m: c[m.group(1)] = int(m.group(2)); continue
        m = re.match(r'\s*STRUCTURE\s+ResidentLoader\s*,\s*0', line)
        if m: off = 0; continue
        if off is not None:
            m = re.match(r'\s*ULONG\s+(resload_\w+)', line)
            if m: c[m.group(1)] = off; off += 4; continue
            if re.match(r'\s*LABEL\s', line): off = None
    return c

# ---------------------------------------------------------------- helpers
DREG = {'d%d' % i: i for i in range(8)}
AREG = {'a%d' % i: i for i in range(8)}; AREG['sp'] = 7
SIZES = {'b': 0, 'w': 1, 'l': 2}

class Asm:
    def __init__(s, consts):
        s.sym = dict(consts); s.pass2 = False

    def val(s, expr, local):
        e = expr.strip()
        e = re.sub(r'(?<![\w.])\.(\w+)', lambda m: local + '.' + m.group(1), e)   # .x -> global.x
        def rep(m):
            t = m.group(0)
            if t.startswith('$'): return str(int(t[1:], 16))
            if t[0].isdigit(): return t
            if t in s.sym: return str(s.sym[t])
            if s.pass2: raise SystemExit('undefined symbol ' + t)
            return '0'
        e = re.sub(r'\$[0-9a-fA-F]+|[A-Za-z_][\w.]*|\d+', rep, e).replace('!', '|')
        if not re.fullmatch(r'[\d\s+\-|&*()<>~/]+', e): raise SystemExit('bad expression ' + expr)
        return int(eval(e))

    # ---------------------------------------------------------- operands
    def operand(s, o, local, pc):
        """returns (mode, reg, extension_bytes_function, kind)"""
        o = o.strip(); lo = o.lower()
        if lo in DREG: return ('d', DREG[lo])
        if lo in AREG: return ('a', AREG[lo])
        if lo == 'usp': return ('usp', 0)
        if lo == 'sr': return ('sr', 0)
        m = re.fullmatch(r'\((a[0-7]|sp)\)\+', lo)
        if m: return ('postinc', AREG[m.group(1)])
        m = re.fullmatch(r'-\((a[0-7]|sp)\)', lo)
        if m: return ('predec', AREG[m.group(1)])
        m = re.fullmatch(r'\((a[0-7]|sp)\)', lo)
        if m: return ('ind', AREG[m.group(1)])
        if o.startswith('#'): return ('imm', s.val(o[1:], local))
        m = re.fullmatch(r'(.*)\(pc\)', o, re.I)
        if m: return ('pcrel', s.val(m.group(1), local))
        m = re.fullmatch(r'(.*)\((a[0-7]|sp),(d[0-7])\.w\)', o, re.I)
        if m: return ('idx', AREG[m.group(2).lower()], s.val(m.group(1) or '0', local), DREG[m.group(3).lower()])
        m = re.fullmatch(r'(.+)\((a[0-7]|sp)\)', o, re.I)
        if m: return ('disp', AREG[m.group(2).lower()], s.val(m.group(1), local))
        m = re.fullmatch(r'(.+)\.w', o, re.I)
        if m: return ('absw', s.val(m.group(1), local))
        return ('absl', s.val(o, local))

    def ea(s, op, pc_ext, size):
        """mode/reg bits and extension words; pc_ext = address of the extension word"""
        k = op[0]
        if k == 'd': return 0, op[1], b''
        if k == 'a': return 1, op[1], b''
        if k == 'ind': return 2, op[1], b''
        if k == 'postinc': return 3, op[1], b''
        if k == 'predec': return 4, op[1], b''
        if k == 'disp':
            s.chk16(op[2]); return 5, op[1], struct.pack('>h', op[2])
        if k == 'idx':
            if not -128 <= op[2] <= 127: raise SystemExit('index displacement out of range')
            return 6, op[1], struct.pack('>H', (op[3] << 12) | (op[2] & 0xff))
        if k == 'absw': s.chk16(op[1]); return 7, 0, struct.pack('>h', op[1] if op[1] < 0x8000 else op[1] - 0x10000)
        if k == 'absl': return 7, 1, struct.pack('>I', op[1] & 0xffffffff)
        if k == 'pcrel':
            d = op[1] - pc_ext
            if s.pass2: s.chk16(d)
            return 7, 2, struct.pack('>h', d if -32768 <= d <= 32767 else 0)
        if k == 'imm':
            v = op[1]
            if size == 2: return 7, 4, struct.pack('>I', v & 0xffffffff)
            if size == 1: return 7, 4, struct.pack('>H', v & 0xffff)
            return 7, 4, struct.pack('>H', v & 0xff)
        raise SystemExit('unsupported operand ' + str(op))

    @staticmethod
    def chk16(v):
        if not -32768 <= v <= 65535: raise SystemExit('value does not fit 16 bits: %x' % v)

    @staticmethod
    def reglist(t):
        mask = 0
        for part in t.lower().split('/'):
            a, _, b = part.partition('-')
            ra = DREG.get(a, AREG.get(a, -1) + 8 if a in AREG else -1)
            rb = DREG.get(b, AREG.get(b, -1) + 8 if b in AREG else -1) if b else ra
            if ra < 0 or rb < 0: raise SystemExit('bad register list ' + t)
            for r in range(ra, rb + 1): mask |= 1 << r
        return mask

    # ---------------------------------------------------------- instructions
    def insn(s, mn, ops, local, pc):
        mn = mn.lower()
        base, _, sz = mn.partition('.')
        W = lambda *v: b''.join(struct.pack('>H', x & 0xffff) for x in v)

        if base == 'movem':                              # register list is not an expression
            assert sz == 'l'
            if re.fullmatch(r'[da][0-7](-[da][0-7])?(/[da][0-7](-[da][0-7])?)*', ops[0].lower()):
                mask = s.reglist(ops[0]); dst = s.operand(ops[1], local, pc)
                if dst[0] == 'predec': mask = int('{:016b}'.format(mask)[::-1], 2)
                m, r, ext = s.ea(dst, pc + 4, 2)
                return W(0x48c0 | (m << 3) | r, mask) + ext
            mask = s.reglist(ops[1]); src = s.operand(ops[0], local, pc)
            m, r, ext = s.ea(src, pc + 4, 2)
            return W(0x4cc0 | (m << 3) | r, mask) + ext

        O = [s.operand(o, local, pc) for o in ops]

        if base in ('rts', 'rte'): return W(0x4e75 if base == 'rts' else 0x4e73)

        if base in ('bra', 'bsr', 'bhi', 'bls', 'bcc', 'bcs', 'bne', 'beq', 'bpl', 'bmi', 'bge', 'blt', 'bgt', 'ble', 'dbf'):
            tgt = O[0][1] if base != 'dbf' else O[1][1]
            if base == 'dbf':
                d = tgt - (pc + 2)
                if s.pass2: s.chk16(d)
                return W(0x51c8 | O[0][1], d)
            cc = {'bra': 0, 'bsr': 1, 'bhi': 2, 'bls': 3, 'bcc': 4, 'bcs': 5, 'bne': 6, 'beq': 7,
                  'bpl': 10, 'bmi': 11, 'bge': 12, 'blt': 13, 'bgt': 14, 'ble': 15}[base]
            d = tgt - (pc + 2)
            if sz == 'b':
                if s.pass2 and not (-128 <= d <= 127 and d != 0): raise SystemExit('short branch out of range at %x' % pc)
                return W(0x6000 | (cc << 8) | (d & 0xff))
            if s.pass2: s.chk16(d)
            return W(0x6000 | (cc << 8), d)

        if base == 'moveq':
            assert O[0][0] == 'imm' and O[1][0] == 'd' and -128 <= O[0][1] <= 127
            return W(0x7000 | (O[1][1] << 9) | (O[0][1] & 0xff))

        if base in ('lea', 'pea', 'jsr', 'jmp'):
            src = O[0]
            if src[0] == 'imm': raise SystemExit(base + ' with immediate')
            if base == 'pea' and src[0] == 'absl' and -32768 <= src[1] <= 32767:
                src = ('absw', src[1] if src[1] >= 0 else src[1] + 0x10000)
            m, r, ext = s.ea(src, pc + 2, 2)
            op = {'lea': 0x41c0 | (O[1][1] << 9) if base == 'lea' else 0, 'pea': 0x4840, 'jsr': 0x4e80, 'jmp': 0x4ec0}[base]
            if base == 'lea': assert O[1][0] == 'a'
            return W(op | (m << 3) | r) + ext

        if base == 'move' and O[1][0] == 'sr':          # move #imm,sr / move <ea>,sr
            m, r, ext = s.ea(O[0], pc + 2, 1)
            return W(0x46c0 | (m << 3) | r) + ext

        if base == 'move' and O[0][0] == 'sr':          # move sr,<ea>
            m, r, ext = s.ea(O[1], pc + 2, 1)
            return W(0x40c0 | (m << 3) | r) + ext

        if base == 'nop': return W(0x4e71)

        if base == 'swap':
            assert O[0][0] == 'd'; return W(0x4840 | O[0][1])

        if base == 'ext':
            assert O[0][0] == 'd'; return W((0x4880 if sz == 'w' else 0x48c0) | O[0][1])

        if base == 'clr':
            size = SIZES[sz]
            m, r, ext = s.ea(O[0], pc + 2, size)
            return W(0x4200 | (size << 6) | (m << 3) | r) + ext

        if base in ('st', 'sf'):
            m, r, ext = s.ea(O[0], pc + 2, 0)
            return W((0x50c0 if base == 'st' else 0x51c0) | (m << 3) | r) + ext

        if base in ('lsl', 'lsr', 'asl', 'asr', 'rol'):    # #imm,Dn or Dm,Dn
            size = SIZES[sz]
            t = {'asr': (0, 0), 'asl': (0, 1), 'lsr': (1, 0), 'lsl': (1, 1), 'rol': (3, 1)}[base]
            assert O[1][0] == 'd'
            if O[0][0] == 'imm':
                assert 1 <= O[0][1] <= 8
                cnt, ir = O[0][1] & 7, 0
            else:
                assert O[0][0] == 'd'; cnt, ir = O[0][1], 1
            return W(0xe000 | (cnt << 9) | (t[1] << 8) | (size << 6) | (ir << 5) | (t[0] << 3) | O[1][1])

        if base == 'subq':
            v = O[0][1]; assert 1 <= v <= 8
            m, r, ext = s.ea(O[1], pc + 2, SIZES[sz])
            return W(0x5100 | ((v & 7) << 9) | (SIZES[sz] << 6) | (m << 3) | r) + ext

        if base == 'sub' and O[1][0] == 'a':            # suba.l
            assert sz == 'l'
            m, r, ext = s.ea(O[0], pc + 2, 2)
            return W(0x91c0 | (O[1][1] << 9) | (m << 3) | r) + ext

        if base == 'cmp' and O[1][0] == 'a':            # cmpa.l
            assert sz == 'l'
            m, r, ext = s.ea(O[0], pc + 2, 2)
            return W(0xb1c0 | (O[1][1] << 9) | (m << 3) | r) + ext

        if base in ('eor', 'or', 'and', 'add', 'sub') and O[0][0] == 'd' and O[1][0] != 'd' or base == 'eor' and O[0][0] == 'd':
            size = SIZES[sz]                            # Dn,<ea>
            m, r, ext = s.ea(O[1], pc + 2, size)
            op = {'eor': 0xb100, 'or': 0x8100, 'and': 0xc100, 'add': 0xd100, 'sub': 0x9100}[base]
            return W(op | (O[0][1] << 9) | (size << 6) | (m << 3) | r) + ext

        if base in ('and', 'or') and O[1][0] == 'd' and O[0][0] != 'imm':    # <ea>,Dn
            size = SIZES[sz]
            m, r, ext = s.ea(O[0], pc + 2, size)
            return W((0xc000 if base == 'and' else 0x8000) | (O[1][1] << 9) | (size << 6) | (m << 3) | r) + ext

        if base in ('bset', 'bclr', 'bchg') and O[0][0] == 'imm':
            m, r, ext = s.ea(O[1], pc + 4, 0)
            op = {'bchg': 0x0840, 'bclr': 0x0880, 'bset': 0x08c0}[base]
            return W(op | (m << 3) | r, O[0][1]) + ext

        if base == 'move' and O[1][0] == 'usp':
            assert O[0][0] == 'a'; return W(0x4e60 | O[0][1])

        if base == 'move':
            size = SIZES[sz]; code = {0: 0x1000, 1: 0x3000, 2: 0x2000}[size]
            sm, sr, sext = s.ea(O[0], pc + 2, size)
            dm, dr, dext = s.ea(O[1], pc + 2 + len(sext), size)
            return W(code | (dr << 9) | (dm << 6) | (sm << 3) | sr) + sext + dext

        if base == 'add' and O[1][0] == 'a':            # adda
            assert sz == 'l'
            m, r, ext = s.ea(O[0], pc + 2, 2)
            return W(0xd1c0 | (O[1][1] << 9) | (m << 3) | r) + ext

        if base == 'addq':
            v = O[0][1]; assert 1 <= v <= 8
            m, r, ext = s.ea(O[1], pc + 2, SIZES[sz])
            return W(0x5000 | ((v & 7) << 9) | (SIZES[sz] << 6) | (m << 3) | r) + ext

        if base in ('and', 'or', 'cmp', 'add', 'sub', 'eor') and O[0][0] == 'imm' and O[1][0] != 'a':   # andi/ori/cmpi/addi/subi/eori
            size = SIZES[sz]
            imm = s.ea(O[0], 0, size)[2]
            m, r, ext = s.ea(O[1], pc + 2 + len(imm), size)
            op = {'and': 0x0200, 'or': 0x0000, 'cmp': 0x0c00, 'add': 0x0600, 'sub': 0x0400, 'eor': 0x0a00}[base]
            return W(op | (size << 6) | (m << 3) | r) + imm + ext

        if base in ('add', 'sub') and O[1][0] == 'd':  # add/sub <ea>,Dn
            size = SIZES[sz]
            m, r, ext = s.ea(O[0], pc + 2, size)
            return W((0xd000 if base == 'add' else 0x9000) | (O[1][1] << 9) | (size << 6) | (m << 3) | r) + ext

        if base == 'cmp' and O[1][0] == 'd':
            size = SIZES[sz]
            m, r, ext = s.ea(O[0], pc + 2, size)
            return W(0xb000 | (O[1][1] << 9) | (size << 6) | (m << 3) | r) + ext

        if base in ('tst', 'not'):
            size = SIZES[sz]
            m, r, ext = s.ea(O[0], pc + 2, size)
            return W((0x4a00 if base == 'tst' else 0x4600) | (size << 6) | (m << 3) | r) + ext

        if base == 'ror':
            assert O[0][0] == 'imm' and O[1][0] == 'd' and 1 <= O[0][1] <= 8
            return W(0xe018 | ((O[0][1] & 7) << 9) | (SIZES[sz] << 6) | O[1][1])

        if base == 'mulu':
            m, r, ext = s.ea(O[0], pc + 2, 1)
            return W(0xc0c0 | (O[1][1] << 9) | (m << 3) | r) + ext

        if base == 'btst':
            assert O[0][0] == 'imm'
            m, r, ext = s.ea(O[1], pc + 4, 0)
            return W(0x0800 | (m << 3) | r, O[0][1]) + ext

        raise SystemExit('unsupported instruction: %s %s' % (mn, ','.join(ops)))

    # ---------------------------------------------------------- source
    def run(s, lines):
        for p in (1, 2):
            s.pass2 = p == 2; pc = 0; out = bytearray(); local = ''; lst = []
            skip = 0
            for n, raw in enumerate(lines, 1):
                line = s.strip_comment(raw)
                if not line.strip(): continue
                m = re.match(r'([A-Za-z_.][\w.]*)?(?::)?(\s+(.*))?$', line)
                label, rest = m.group(1), (m.group(3) or '').strip()
                if line[0] in ' \t': label, rest = None, line.strip()
                parts = rest.split(None, 1)
                mn = parts[0] if parts else ''
                args = parts[1].strip() if len(parts) > 1 else ''
                if mn.upper() == 'ENDC': skip = max(0, skip - 1); continue
                if skip:
                    if mn.upper().startswith('IF'): skip += 1
                    continue
                if mn.upper() == 'IFD': skip = 0 if args in s.sym else 1; continue
                m2 = re.match(r'([A-Za-z_]\w*)\s*=\s*(.+)$', line.strip())
                if m2:
                    s.sym[m2.group(1)] = s.val(m2.group(2), local); continue
                if label:
                    if not label.startswith('.'): local = label
                    full = label if not label.startswith('.') else local + label
                    if p == 1 and full in s.sym and s.sym[full] != pc: raise SystemExit('label twice ' + full)
                    s.sym[full] = pc
                if not mn: continue
                U = mn.upper()
                if U in ('INCDIR', 'INCLUDE', 'OUTPUT', 'BOPT', 'SUPER'): continue
                if U == 'END': break
                start = pc
                if U == 'SLAVE_HEADER': b = struct.pack('>HH', 0x70ff, 0x4e75) + b'WHDLOADS'
                elif U == 'EVEN': b = b'\0' * (pc & 1)
                elif U.startswith('DC.'):
                    b = s.dc(U[3].lower(), args, local)
                else:
                    if pc & 1: raise SystemExit('odd address for code at line %d' % n)
                    ops = s.split_ops(args)
                    b = s.insn(mn, ops, local, pc)
                out += b; pc += len(b)
                lst.append((start, b, raw.rstrip()))
        return bytes(out), lst

    @staticmethod
    def strip_comment(raw):
        out = []; q = False
        for ch in raw:
            if ch == '"': q = not q
            if ch == ';' and not q: break
            out.append(ch)
        return ''.join(out).rstrip()

    @staticmethod
    def split_ops(a):
        ops, depth, cur, q = [], 0, '', False
        for ch in a:
            if ch == '"': q = not q
            if ch == '(' and not q: depth += 1
            if ch == ')' and not q: depth -= 1
            if ch == ',' and depth == 0 and not q: ops.append(cur); cur = ''; continue
            cur += ch
        if cur.strip(): ops.append(cur)
        return [o.strip() for o in ops]

    def dc(s, size, args, local):
        b = b''
        for item in s.split_ops(args):
            if item.startswith('"'):
                assert size == 'b'; b += item.strip('"').encode('latin-1'); continue
            v = s.val(item, local)
            b += {'b': lambda v: struct.pack('>B', v & 0xff), 'w': lambda v: struct.pack('>H', v & 0xffff),
                  'l': lambda v: struct.pack('>I', v & 0xffffffff)}[size](v)
        return b

def hunk(code):
    code += b'\0' * (-len(code) % 4); n = len(code) // 4
    return struct.pack('>6I', 0x3f3, 0, 1, 0, 0, n) + struct.pack('>2I', 0x3e9, n) + code + struct.pack('>I', 0x3f2)

if __name__ == '__main__':
    src, inc, out = sys.argv[1:4]
    a = Asm(whdload_constants(inc))
    code, lst = a.run(open(src, errors='replace').read().splitlines())
    open(out, 'wb').write(hunk(code))
    if len(sys.argv) > 4:
        with open(sys.argv[4], 'w') as f:
            for pc, b, raw in lst: f.write('%06x  %-24s %s\n' % (pc, b.hex() if len(b) <= 12 else b[:12].hex() + '..', raw))
    print('code %d bytes -> %s' % (len(code), out))
