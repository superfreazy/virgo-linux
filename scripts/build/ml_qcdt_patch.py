#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ml_qcdt_patch.py — patch the QCDT entry table of boot-virgo-mainline.img so that
lk2nd's CAF aboot can pass device-tree matching.

WHY (source evidence, lk2nd 23.1):
  platform/msm_shared/dev_tree.c:1498-1509 platform_dt_absolute_match():
    cur_dt_msm_id   = platform_id & 0xffff      == board_platform_id() & 0xffff   (194)
    cur_dt_hw_platform = variant_id & 0xff      == board_hardware_id()            (8 on stock LK)
    cur_dt_hw_subtype  = board_hw_subtype & 0xff == board_hardware_subtype()       (0, from error log)
    cur_dt_hlos_ddr    = board_hw_subtype & 0x700 == target_get_hlos_subtype() & 0x700  (UNKNOWN)
    (variant_id & 0x00ffff00) <= (board_target_id() & 0x00ffff00)                  (0x00010000)
    soc_rev <= board_soc_version()                                                  (0x00010001)
  lk2nd error: (194/0x00010001/0x00010008/0)
  Only 4 entries have platform_id=194, with board_hw_subtype
  0x000/0x100/0x400/0x500 -> DDR bits 0x000/0x100/0x400/0x500.
  If lk2nd reports any other DDR subtype, all 25 entries fail.

STRATEGY:
  Rewrite the first 16 entry slots into candidate entries that keep
  platform_id=194, variant_id=8 (or 0 as fallback), soc_rev=0 and
  enumerate ALL 8 possible DDR subtype values (0x000..0x700).
  offset/size of every entry are left untouched, so all DTB payload bytes
  remain byte-identical. The remaining 9 entries are untouched.

  NOTE: kernel uses its own appended DTB (proven: this exact image boots fine
  under the stock LK), so whichever entry wins is irrelevant for the kernel.

SAFETY: pure file operation. NO device command, NO fastboot, NO adb, NO flash.
"""
import hashlib
import os
import struct
import sys

import paramiko

LOCAL_DIR = os.path.dirname(os.path.abspath(__file__))
SRC = 'boot-virgo-mainline.img'
DST = 'boot-virgo-mainline-qcdt.img'
LOG = 'qcdt-patch-20261114.log'

VM_HOST, VM_USER, VM_PASS = '192.168.26.128', 'osboxes', 'osboxes.org'
VM_DIR = '/home/osboxes/'

lines = []


def out(s=''):
    print(s)
    lines.append(s)


def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    src_path = os.path.join(LOCAL_DIR, SRC)
    out('=== ml_qcdt_patch.py  (PURE FILE OPERATION, ZERO DEVICE COMMANDS) ===')
    if not os.path.isfile(src_path):
        out('  local source missing -> pulling %s%s from VM (SFTP, no device command)' % (VM_DIR, SRC))
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect(VM_HOST, username=VM_USER, password=VM_PASS,
                  look_for_keys=False, allow_agent=False, timeout=12)
        sftp = c.open_sftp()
        with sftp.open(VM_DIR + SRC, 'rb') as f:
            pulled = f.read()
        sftp.close()
        _, so, se = c.exec_command('md5sum %s%s' % (VM_DIR, SRC), timeout=25)
        vm_src_md5 = so.read().decode(errors='replace').split()[0]
        c.close()
        with open(src_path, 'wb') as f:
            f.write(pulled)
        rb = open(src_path, 'rb').read()
        out('  pulled %d B, local md5 %s, VM md5 %s, MATCH=%s'
            % (len(rb), md5(rb), vm_src_md5, md5(rb) == vm_src_md5))
        if md5(rb) != vm_src_md5:
            out('FATAL: pulled copy does not match VM source')
            return 1
    orig = open(src_path, 'rb').read()
    out('  source          : %s (%d B, md5 %s)' % (SRC, len(orig), md5(orig)))

    # ---- parse Android boot image header (v0) ----
    magic = orig[:8]
    kernel_sz, kernel_addr, ramdisk_sz, ramdisk_addr, second_sz = struct.unpack_from('<5I', orig, 8)
    # Android boot header v0: 28=second_addr, 32=tags_addr, 36=page_size,
    # 40=unused[0] which CAF repurposes as dt_size (QCDT blob length).
    second_addr = struct.unpack_from('<I', orig, 28)[0]
    tags_addr = struct.unpack_from('<I', orig, 32)[0]
    page_sz = struct.unpack_from('<I', orig, 36)[0]
    dt_sz = struct.unpack_from('<I', orig, 40)[0]
    out('  magic           : %r' % magic)
    out('  kernel_sz       : %d  addr 0x%x' % (kernel_sz, kernel_addr))
    out('  ramdisk_sz      : %d' % ramdisk_sz)
    out('  second_sz       : %d  second_addr 0x%x' % (second_sz, second_addr))
    out('  page_sz         : %d  tags_addr 0x%x' % (page_sz, tags_addr))
    out('  dt_sz           : %d' % dt_sz)
    out('  header u32@28..40 : %s' % str(struct.unpack_from('<4I', orig, 28)))
    if magic[:8] != b'ANDROID!':
        out('FATAL: not an Android boot image')
        return 1

    def pages(n):
        return ((n + page_sz - 1) // page_sz) * page_sz

    dt_off = page_sz + pages(kernel_sz) + pages(ramdisk_sz) + pages(second_sz)
    out('  computed dt_off : %d (0x%x)' % (dt_off, dt_off))
    if dt_off + dt_sz != len(orig):
        out('FATAL: dt_off + dt_sz (%d) != file size (%d)' % (dt_off + dt_sz, len(orig)))
        return 1
    if orig[dt_off:dt_off + 4] != b'QCDT':
        out('FATAL: QCDT magic not at dt_off, got %r' % orig[dt_off:dt_off + 4])
        return 1
    out('  QCDT magic at dt_off : OK')

    qcdt = bytearray(orig[dt_off:dt_off + dt_sz])
    qmagic, qver, qnum = struct.unpack_from('<3I', qcdt, 0)
    out('  QCDT header     : magic=0x%08x version=%d entries=%d' % (qmagic, qver, qnum))
    if qver != 2 or qnum != 25:
        out('FATAL: expected version 2 / 25 entries')
        return 1

    orig_entries = []
    for i in range(qnum):
        o = 12 + i * 24
        orig_entries.append(struct.unpack_from('<6I', qcdt, o))
    out('  original plat=194 entries:')
    for i, e in enumerate(orig_entries):
        if e[0] == 194:
            out('    #%02d plat=%d var=0x%08x subtype=0x%08x soc=0x%08x off=0x%08x size=%d'
                % (i, e[0], e[1], e[2], e[3], e[4], e[5]))

    # ---- build candidate entries ----
    # Three hw_platform candidates x all 8 DDR subtype values:
    #   variant 8           -> stock LK board_hardware_id() (<=0xff branch)
    #   variant 0           -> fallback if lk2nd reports hw platform 0
    #   variant 0x00010008  -> Huawei-style branch (board_hardware_id() > 0xff)
    #                          where cur_dt_hw_platform becomes the FULL variant_id;
    #                          board_target_id() was logged as 0x00010008.
    ddr_values = [0x000, 0x100, 0x200, 0x300, 0x400, 0x500, 0x600, 0x700]
    variants = [8, 0, 0x00010008]
    n_patch = len(ddr_values) * len(variants)   # 24
    out('  patching slots  : 0..%d (%d candidates, %d slots left untouched)'
        % (n_patch - 1, n_patch, qnum - n_patch))

    new_entries = []
    k = 0
    for var in variants:
        for ddr in ddr_values:
            e = orig_entries[k]
            new_e = (194, var, ddr, 0, e[4], e[5])   # keep offset/size
            new_entries.append(new_e)
            k += 1

    patched = bytearray(orig)
    for i, e in enumerate(new_entries):
        o = dt_off + 12 + i * 24
        struct.pack_into('<6I', patched, o, *e)

    # ---- byte-level diff evidence ----
    diffs = [j for j in range(len(orig)) if orig[j] != patched[j]]
    out('  changed bytes   : %d (min=0x%x max=0x%x)' % (len(diffs), min(diffs), max(diffs)))
    out('  all changes inside dt entry table : %s'
        % (max(diffs) < dt_off + 12 + qnum * 24))
    out('  kernel+ramdisk region untouched   : %s'
        % all(orig[j] == patched[j] for j in range(dt_off)))
    out('  DTB payload untouched             : %s'
        % (orig[dt_off + 12 + qnum * 24:] == patched[dt_off + 12 + qnum * 24:]))

    out('  patched entry table (%d candidates):' % n_patch)
    for i, e in enumerate(new_entries):
        out('    #%02d plat=%d var=0x%08x subtype=0x%08x soc=0x%08x off=0x%08x size=%d'
            % (i, e[0], e[1], e[2], e[3], e[4], e[5]))

    dst_path = os.path.join(LOCAL_DIR, DST)
    with open(dst_path, 'wb') as f:
        f.write(patched)
    reread = open(dst_path, 'rb').read()
    local_md5 = md5(reread)
    out('  WROTE %s (%d B, md5 %s)' % (DST, len(reread), local_md5))
    out('  local write->read-back : %s' % (reread == bytes(patched)))

    # ---- sanity re-parse of the written file ----
    rq = reread[dt_off:dt_off + dt_sz]
    rq_magic, rq_ver, rq_num = struct.unpack_from('<3I', rq, 0)
    reparsed = [struct.unpack_from('<6I', rq, 12 + i * 24) for i in range(n_patch)]
    out('  re-parsed header : magic=0x%08x ver=%d entries=%d' % (rq_magic, rq_ver, rq_num))
    out('  re-parsed %d candidates match plan : %s' % (n_patch, reparsed == new_entries))
    out('  header fields unchanged : %s' % (reread[:64] == orig[:64]))

    # ---- upload to VM and read back ----
    try:
        c = paramiko.SSHClient()
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        c.connect(VM_HOST, username=VM_USER, password=VM_PASS,
                  look_for_keys=False, allow_agent=False, timeout=12)
        sftp = c.open_sftp()
        with sftp.open(VM_DIR + DST, 'wb') as f:
            f.write(reread)
        sftp.close()
        _, o, e = c.exec_command('md5sum %s%s; stat -c "%%s %%n" %s%s'
                                 % (VM_DIR, DST, VM_DIR, DST), timeout=25)
        vm_out = o.read().decode(errors='replace').strip()
        vm_err = e.read().decode(errors='replace').strip()
        c.close()
        out('  VM md5/stat     : %s' % vm_out.replace('\n', ' | '))
        if vm_err:
            out('  VM stderr       : %s' % vm_err)
        out('  VM md5 == local : %s' % vm_out.startswith(local_md5))
    except Exception as ex:
        out('  VM upload FAILED: %r' % ex)

    # ---- static simulation of lk2nd's platform_dt_absolute_match() ----
    # Reproduces dev_tree.c:1498-1509 with the IDs from the real error log
    # (194/0x00010001/0x00010008/0). pmic_rev comparisons are always true for
    # v2 entries because LK fills them with board_pmic_target() at runtime.
    def sim(entries, hw_id, hlos_ddr):
        n = 0
        for (p, v, b, s, _off, _sz) in entries:
            cur_msm = p & 0xffff
            cur_hw = v & 0xff
            if hw_id > 0xff:
                cur_hw = v                      # Huawei-style branch
            cur_sub = b & 0xff
            cur_ddr = b & 0x700
            if (cur_msm == (194 & 0xffff) and
                    cur_hw == hw_id and
                    cur_sub == 0 and
                    cur_ddr == hlos_ddr and
                    (v & 0x00ffff00) <= (0x00010008 & 0x00ffff00) and
                    s <= 0x00010001):
                n += 1
        return n

    patched_entries = new_entries + orig_entries[n_patch:]
    hw_ids = [0, 8, 0x100, 0x00010008]
    ddrs = [0x000, 0x100, 0x200, 0x300, 0x400, 0x500, 0x600, 0x700]
    out('')
    out('=== STATIC MATCH SIMULATION (source formula, no device involved) ===')
    out('  hw_id \\ ddr   ' + ' '.join('%03x' % d for d in ddrs))
    for label, tbl in [('ORIGINAL', orig_entries), ('PATCHED ', patched_entries)]:
        hits = 0
        for h in hw_ids:
            row = [sim(tbl, h, d) for d in ddrs]
            hits += sum(1 for r in row if r > 0)
            out('  %s %08x  %s' % (label, h, ' '.join('%3d' % r for r in row)))
        out('  %s coverage: %d/%d (hw_id x ddr) combinations have >=1 match'
            % (label.strip(), hits, len(hw_ids) * len(ddrs)))

    out('')
    out('=== VERDICT ===')
    out('  patched image   : %s' % DST)
    out('  local md5       : %s' % local_md5)
    out('  device commands : NONE (no adb / fastboot / flash / reboot)')
    out('=== COMPLETE ===')

    with open(os.path.join(LOCAL_DIR, LOG), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
