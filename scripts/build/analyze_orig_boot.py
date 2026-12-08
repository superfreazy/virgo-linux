#!/usr/bin/env python3
# 拆原厂 boot.img 的 ramdisk，找 MIUI 关机充电(charger mode)的实现痕迹
import struct, gzip, subprocess, os, re

p = os.path.expanduser('~/virgo_boot.img')
d = open(p, 'rb').read()
magic = d[:8]
kernel_size = struct.unpack_from('<I', d, 8)[0]
ramdisk_size = struct.unpack_from('<I', d, 16)[0]
page_size = struct.unpack_from('<I', d, 36)[0]
hdr_ver = struct.unpack_from('<I', d, 40)[0]
cmdline = d[64:576].split(b'\x00')[0].decode('latin1')

print('magic      :', magic)
print('page_size  :', page_size, ' header_ver:', hdr_ver)
print('kernel_size:', kernel_size, ' ramdisk_size:', ramdisk_size)
print('cmdline    :', cmdline[:240])

def align(x, a):
    return (x + a - 1) // a * a

off_r = page_size + align(kernel_size, page_size)
rd = d[off_r:off_r + ramdisk_size]
print('ramdisk off:', off_r, ' magic:', rd[:8].hex())

if rd[:2] == b'\x1f\x8b':
    raw = gzip.decompress(rd)
    print('decompress : gzip ->', len(raw), 'bytes')
elif rd[:6] in (b'070701', b'070702', b'070707'):
    raw = rd
    print('decompress : raw cpio ->', len(raw), 'bytes')
else:
    raw = None
    for cmd in (['lz4', '-d', '-c'], ['lzop', '-d', '-c']):
        try:
            r = subprocess.run(cmd, input=rd, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, timeout=20)
            if r.returncode == 0 and r.stdout[:6] in (b'070701', b'070702'):
                raw = r.stdout
                print('decompress :', cmd[0], '->', len(raw), 'bytes')
                break
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass
    if raw is None:
        print('!! 无法解压 ramdisk，magic=', rd[:16].hex())
        raise SystemExit(1)

print()
print('=== 关键字命中（cpio 里含文件正文）===')
for kw in (b'on charger', b'class_start charger', b'/charger', b'healthd',
           b'ro.boot.mode', b'androidboot.mode', b'battery-charging',
           b'sys/class/leds', b'offmode', b'charger_monitor'):
    n = raw.count(kw)
    print('%-24s count=%d' % (kw.decode('latin1'), n))
    for m in list(re.finditer(re.escape(kw), raw))[:2]:
        i = m.start()
        s = raw[max(0, i - 100):i + 180].decode('latin1')
        s = s.replace('\n', ' | ').replace('\x00', '')
        print('    ...', s)

print()
print('=== cpio 文件清单里含 charger/lights/health 的条目 ===')
try:
    r = subprocess.run(['cpio', '-t'], input=raw, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=20)
    names = r.stdout.decode('latin1', 'replace').splitlines()
    print('total entries:', len(names))
    for n in names:
        if re.search(r'charger|health|lights|battery|led', n, re.I):
            print('   ', n)
except (FileNotFoundError, subprocess.TimeoutExpired) as e:
    print('cpio 不可用:', e)
