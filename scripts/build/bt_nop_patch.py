#!/usr/bin/env python3
# Generate btqcomsmd-nop.ko from the KNOWN-GOOD orig ko.
# ONLY 2 byte-level edits, with hard assertions:
#   1) setup() @vaddr 0x380: bl _set_bit (0xebfffffe) -> NOP (0xe320f000)
#   2) .rel.text entry r_offset=0x380 R_ARM_CALL(28) -> R_ARM_NONE(0)
# Nothing else touched: no CRC __versions, no symbol table, no ftrace entry.
import struct, hashlib, sys

SRC = "/home/osboxes/btqcomsmd-orig.ko"
DST = "/home/osboxes/btqcomsmd-nop.ko"

raw = open(SRC, "rb").read()
assert len(raw) == 341108, "unexpected orig size %d" % len(raw)
data = bytearray(raw)

e_shoff    = struct.unpack_from("<I", data, 0x20)[0]
e_shentsize= struct.unpack_from("<H", data, 0x2e)[0]
e_shnum    = struct.unpack_from("<H", data, 0x30)[0]
e_shstrndx = struct.unpack_from("<H", data, 0x32)[0]

def sh(i):
    o = e_shoff + i*e_shentsize
    return struct.unpack_from("<IIIIIIIIII", data, o)  # name,type,flags,addr,off,size,link,info,align,entsize

strtab = sh(e_shstrndx)
sb = strtab[4]
def sname(n):
    e = data.index(0, sb+n)
    return data[sb+n:e].decode()

secs = {}
for i in range(e_shnum):
    s = sh(i)
    secs[sname(s[0])] = s

text = secs[".text"]; reltext = secs[".rel.text"]
print("text: addr=0x%x off=0x%x size=0x%x" % (text[3], text[4], text[5]))
print("rel.text: off=0x%x size=0x%x" % (reltext[4], reltext[5]))
assert text[3] == 0, "text addr not 0"

# edit 1: NOP the set_bit call. vaddr 0x380 in .text (addr base 0)
insn_off = text[4] + 0x380
orig_insn = struct.unpack_from("<I", data, insn_off)[0]
print("insn @0x380 = 0x%08x (expect 0xebfffffe)" % orig_insn)
assert orig_insn == 0xebfffffe, "unexpected insn 0x%08x -- ABORT" % orig_insn
struct.pack_into("<I", data, insn_off, 0xe320f000)  # ARM NOP

# edit 2: neutralize the R_ARM_CALL relocation on 0x380
found = 0
for o in range(reltext[4], reltext[4]+reltext[5], 8):
    r_offset, r_info = struct.unpack_from("<II", data, o)
    typ = r_info & 0xff
    if r_offset == 0x380 and typ == 28:  # R_ARM_CALL
        print("reloc file+0x%x r_offset=0x%x r_info=0x%08x type=%d -> R_ARM_NONE" % (o, r_offset, r_info, typ))
        struct.pack_into("<I", data, o+4, (r_info & ~0xff) | 0)  # keep sym, type=0
        found += 1
assert found == 1, "expected exactly 1 matching reloc, got %d -- ABORT" % found

open(DST, "wb").write(data)
print("md5 orig =", hashlib.md5(raw).hexdigest())
print("md5 nop  =", hashlib.md5(data).hexdigest())
print("size nop =", len(data), "(unchanged)")
print("OK:", DST)
