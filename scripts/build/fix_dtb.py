#!/usr/bin/env python3
"""Produce virgo_final.dts: mainline DTB made self-sufficient for appended-DTB boot.

Why: CONFIG_ARM_APPENDED_DTB forces the kernel to use the DTB appended to zImage
(head.S: `mov r8, r6 @ use the appended device tree`), overriding everything LK
passes. CONFIG_ARM_ATAG_DTB_COMPAT is off and CONFIG_CMDLINE is empty, so the
appended DTB MUST carry: real memory banks, bootargs, and initrd location.

Memory banks measured from the device itself via v26's /proc/iomem:
  00000000-059fffff, 0d200000-0f9fffff, 0ff00000-5fffffff, 80000000-de6fffff

Persistent boot log (the whole point of this round):
  The stock 3.4 kernel reserves the last 2 MB of DRAM for ram_console
  (board-8974.c: ram_console_debug_reserve(SZ_1M*2) -> 0xde500000-0xde6fffff)
  and exposes the previous boot's ringbuffer at /proc/last_kmsg.
  Both 3.4 and 6.16 use the SAME struct persistent_ram_buffer
  (sig/start/size/data[]) with PERSISTENT_RAM_SIG 0x43474244, ECC disabled.
  6.16 ramoops passes sig=0 for dmesg/console prz, which is exactly that value.
  postcore_initcall(ramoops_init) registers early enough to capture most
  printk output. Setting record-size=0 makes ramoops skip the dmesg prz
  WITHOUT advancing paddr, so the console prz lands at offset 0 -- exactly
  where 3.4's ram_console reads it.
"""
import subprocess

K = '/home/osboxes/mainline-virgo/linux-src/linux-6.16.12-msm8974'
SRC = K + '/arch/arm/boot/dts/qcom/qcom-msm8974pro-xiaomi-virgo.dtb'
DTS = '/home/osboxes/virgo_final.dts'

subprocess.check_call(['dtc', '-I', 'dtb', '-O', 'dts', '-o', DTS, SRC])
s = open(DTS).read()

# 1) stock match IDs (harmless; keeps LK happy if it ever inspects this DTB)
marker = '/ {'
i = s.find(marker)
assert i >= 0
i += len(marker)
s = (s[:i] + '\n'
     + '\tqcom,msm-id = <0xc2 0x10000 0xd2 0x10000 0xd5 0x10000 0xd8 0x10000>;\n'
     + '\tqcom,board-id = <0x08 0x01>;\n'
     + s[i:])

# 2) real memory banks (device-measured), replaces the empty placeholder
old_mem = ('\tmemory@0 {\n'
           '\t\tdevice_type = "memory";\n'
           '\t\treg = <0x00 0x00>;\n'
           '\t};')
new_mem = ('\tmemory@0 {\n'
           '\t\tdevice_type = "memory";\n'
           '\t\treg = <0x00000000 0x05a00000\n'
           '\t\t       0x0d200000 0x02800000\n'
           '\t\t       0x0ff00000 0x50100000\n'
           '\t\t       0x80000000 0x5e700000>;\n'
           '\t};')
assert old_mem in s, 'memory@0 placeholder not found'
s = s.replace(old_mem, new_mem)

# 3) chosen: bootargs + initrd. Placeholders 0xAAAAAAAA / 0xDEADBEEF are
#    replaced by build_all.py with the real initrd start / end.
#    ramdisk at 0x4000000 is clear of the decompressed kernel (ends 0x17c4dd0).
old_ch = ('\tchosen {\n'
          '\t\tstdout-path = "serial0:115200n8";\n'
          '\t};')
new_ch = ('\tchosen {\n'
          '\t\tstdout-path = "serial0:115200n8";\n'
          '\t\tbootargs = "console=ttyGS0,115200n8 loglevel=8 ignore_loglevel '
          'initcall_debug rdinit=/init";\n'
          '\t};')
assert old_ch in s, 'chosen node not found'
s = s.replace(old_ch, new_ch)

# 4) ramoops: APPEND into the EXISTING reserved-memory node.
#    msm8974.dtsi already defines one (#address-cells=1, #size-cells=1, ranges),
#    so creating a second one makes dtc fail with "Duplicate node name".
start = s.find('\treserved-memory {')
assert start >= 0, 'existing reserved-memory node not found'
end = s.find('\n\t};', start)
assert end > start, 'reserved-memory closing brace not found'
ramoops = ('\n\t\tramoops@de500000 {\n'
           '\t\t\tcompatible = "ramoops";\n'
           '\t\t\treg = <0xde500000 0x200000>;\n'
           '\t\t\trecord-size = <0x00000000>;\n'
           '\t\t\tconsole-size = <0x001f0000>;\n'
           '\t\t};')
s = s[:end] + ramoops + s[end:]

open(DTS, 'w').write(s)

# syntax check with dummy initrd addresses
probe = s.replace('0xAAAAAAAA', '0x04000000').replace('0xDEADBEEF', '0x04100000')
open('/tmp/virgo_syntax.dts', 'w').write(probe)
subprocess.check_call(['dtc', '-I', 'dts', '-O', 'dtb', '-o', '/tmp/virgo_syntax.dtb',
                       '/tmp/virgo_syntax.dts'])
print('OK wrote', DTS)
for key in ['qcom,msm-id', 'bootargs', 'linux,initrd-start', '0x05a00000',
            'reserved-memory', 'ramoops@de500000', 'initcall_debug']:
    print('  contains', key, ':', key in s)
