#!/usr/bin/env python3
"""dis68k.py file fileoffset loadaddr length  -- 68000 disassembly via system libcapstone"""
import ctypes, sys
cs = ctypes.CDLL('libcapstone.so')
class Insn(ctypes.Structure):
    _fields_ = [('id', ctypes.c_uint), ('address', ctypes.c_uint64), ('size', ctypes.c_uint16),
                ('bytes', ctypes.c_ubyte*24), ('mnemonic', ctypes.c_char*32), ('op_str', ctypes.c_char*160),
                ('detail', ctypes.c_void_p)]
CS_ARCH_M68K = 8
def dis(code, addr):
    h = ctypes.c_size_t()
    assert cs.cs_open(CS_ARCH_M68K, ctypes.c_int((1 << 31 | 1 << 1) - (1 << 32)), ctypes.byref(h)) == 0   # BE | M68K_000
    out = []; off = 0
    while off < len(code):
        p = ctypes.POINTER(Insn)()
        n = cs.cs_disasm(h, code[off:], ctypes.c_size_t(len(code)-off), ctypes.c_uint64(addr+off), ctypes.c_size_t(0), ctypes.byref(p))
        for i in range(n):
            x = p[i]
            out.append('%06x  %-20s %s %s' % (x.address, bytes(x.bytes[:x.size]).hex(), x.mnemonic.decode(), x.op_str.decode()))
        done = (p[n-1].address + p[n-1].size - addr) if n else off
        if n: cs.cs_free(p, ctypes.c_size_t(n))
        off = done
        if off < len(code):
            out.append('%06x  %-20s dc.w $%s' % (addr+off, code[off:off+2].hex(), code[off:off+2].hex())); off += 2
    return out
if __name__ == '__main__':
    f, fo, la, ln = sys.argv[1], *(int(a, 0) for a in sys.argv[2:5])
    d = open(f, 'rb').read()[fo:fo+ln]
    print('\n'.join(dis(d, la)))
