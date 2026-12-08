#!/usr/bin/env python3
"""Build and BYTE-VERIFY the p19 image for the lk2nd offline dual-boot layout.

Layout chosen by the user (2026-11-14): default boot = mainline Linux,
"volume up + power" = stock MIUI via the stock LK loading p20 directly.

p19 (boot, 32 MiB):
    [0 .. 329744)          lk2nd-msm8974.img (official 23.1)
    [329744 .. 524288)     zero padding to the 512 KiB offset
    [524288 .. 10770432)   boot-virgo-mainline.img (the Linux boot image)
p20 (recovery, 16 MiB) is NOT touched in this file. It stays the stock
recovery (md5 c1e5cef9...) as the last independent safety net until the
p19 chain has been proven with logs.

This script performs NO device operation. It reads the three source images
from the VM over SFTP, builds the combined image in memory, writes it back
to the VM, then READS IT BACK and compares byte for byte. It also builds the
two rollback fragments (stock boot split at 512 KiB) used to restore p19
from *inside lk2nd's* fastboot, where "flash boot" means p19+512KiB.
"""
import hashlib
import os
import paramiko
import sys

VM, USER, PASS = '192.168.26.128', 'osboxes', 'osboxes.org'
D = '/home/osboxes/'
LK = 'lk2nd-msm8974.img'
MAIN = 'boot-virgo-mainline.img'
STOCK = 'virgo_boot.img'
COMBINED = 'virgo-lk2nd-combined.img'
HEAD = 'virgo_boot_head512.img'
TAIL = 'virgo_boot_tail.img'
OFFSET = 512 * 1024
P19_SIZE = 32 * 1024 * 1024
P20_SIZE = 16 * 1024 * 1024

LK_SHA = 'dee885042b96a774889ca1498d20802bd6abd51684a7bbaaedde39d104b6c80c'
MAIN_MD5 = 'b2783fa689cc09cc2ea549ac404c039f'
STOCK_MD5 = '890f3785ca45d8116792bcf94e8a5640'
LOCAL_DIR = r'C:\Users\wangshangce\WorkBuddy\小米note'


def md5(b):
    return hashlib.md5(b).hexdigest()


def sha(b):
    return hashlib.sha256(b).hexdigest()


c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect(VM, username=USER, password=PASS, look_for_keys=False,
          allow_agent=False, timeout=10)
sftp = c.open_sftp()


def ex(cmd, t=30):
    _, o, e = c.exec_command(cmd, timeout=t)
    return (o.read().decode(errors='replace') + e.read().decode(errors='replace')).strip()


def fail(msg):
    print('>>> BUILD FAILED: ' + msg)
    print('>>> Nothing was written to the phone.')
    c.close()
    sys.exit(2)


def read_vm(name):
    with sftp.open(D + name, 'rb') as f:
        return f.read()


print('=== STAGE 1: READ SOURCE IMAGES FROM VM (read-only) ===')
lk = read_vm(LK)
main = read_vm(MAIN)
stock = read_vm(STOCK)
print('  %-28s %9d B  sha256=%s' % (LK, len(lk), sha(lk)))
print('  %-28s %9d B  md5   =%s' % (MAIN, len(main), md5(main)))
print('  %-28s %9d B  md5   =%s' % (STOCK, len(stock), md5(stock)))
if sha(lk) != LK_SHA:
    fail('lk2nd sha256 mismatch')
if md5(main) != MAIN_MD5:
    fail('mainline boot image md5 mismatch')
if md5(stock) != STOCK_MD5:
    fail('stock boot md5 mismatch')
if len(stock) > P20_SIZE:
    fail('stock boot does not fit p20 (16 MiB)')

print()
print('=== STAGE 2: BUILD COMBINED p19 IMAGE ===')
combined = lk + b'\x00' * (OFFSET - len(lk)) + main
print('  offset          : %d (512 KiB)' % OFFSET)
print('  lk2nd payload   : %d B' % len(lk))
print('  zero padding    : %d B' % (OFFSET - len(lk)))
print('  linux payload   : %d B' % len(main))
print('  total           : %d B' % len(combined))
print('  p19 capacity    : %d B' % P19_SIZE)
print('  FITS_P19        : %s' % (len(combined) <= P19_SIZE))
print('  STOCK_FITS_P20  : %s' % (len(stock) <= P20_SIZE))
if len(combined) > P19_SIZE:
    fail('combined image is larger than p19')

head, tail = stock[:OFFSET], stock[OFFSET:]
print('  rollback head   : %d B' % len(head))
print('  rollback tail   : %d B' % len(tail))
print('  ROLLBACK_UNSPLIT: %s' % (head + tail == stock))

print()
print('=== STAGE 3: WRITE TO VM + LOCAL ARCHIVE ===')
for name, data in ((COMBINED, combined), (HEAD, head), (TAIL, tail)):
    with sftp.open(D + name, 'wb') as f:
        f.write(data)
    local = os.path.join(LOCAL_DIR, name)
    with open(local, 'wb') as f:
        f.write(data)
    print('  wrote VM   %-30s %d B' % (D + name, len(data)))
    print('  wrote local %s' % local)

print()
print('=== STAGE 4: READ BACK AND VERIFY BYTE FOR BYTE (evidence) ===')
checks = []


def check(name, ok, detail=''):
    checks.append((name, ok))
    print('  %-38s %s  %s' % (name, 'OK' if ok else 'FAIL', detail))


rb_comb = read_vm(COMBINED)
rb_head = read_vm(HEAD)
rb_tail = read_vm(TAIL)
check('combined size == expected', len(rb_comb) == OFFSET + len(main),
      '%d' % len(rb_comb))
check('combined md5 == local', md5(rb_comb) == md5(combined), md5(rb_comb))
check('combined[:len(lk)] == lk2nd', rb_comb[:len(lk)] == lk)
check('padding is all zero', all(x == 0 for x in rb_comb[len(lk):OFFSET]))
check('combined[512KiB:] == mainline', rb_comb[OFFSET:] == main)
check('rollback head+tail == stock boot', rb_head + rb_tail == stock)
check('rollback head == stock[:512KiB]', rb_head == head)
check('rollback tail == stock[512KiB:]', rb_tail == tail)

vm_md5 = ex('cd %s && md5sum %s %s %s %s' % (D, COMBINED, HEAD, TAIL, STOCK))
print('  --- VM md5sum (independent read-back) ---')
for line in vm_md5.splitlines():
    print('  ' + line)
check('VM md5sum reports combined md5', md5(combined) in vm_md5)
check('VM md5sum reports stock md5', STOCK_MD5 in vm_md5)

print()
print('=== STAGE 5: DEVICE STATE IS UNTOUCHED (read-only) ===')
print(ex('adb devices 2>&1; echo ---; timeout 3 fastboot devices 2>&1; '
         'echo ---; lsusb 2>&1 | grep -iE "2717|18d1"', 20))

bad = [n for n, ok in checks if not ok]
print()
print('=== VERDICT ===')
print('  combined md5      : %s' % md5(combined))
print('  combined sha256   : %s' % sha(combined))
print('  checks passed     : %d / %d' % (len(checks) - len(bad), len(checks)))
print('  phone partitions  : NOT TOUCHED (no fastboot command issued here)')
if bad:
    fail('read-back verification failed: ' + ', '.join(bad))
print('=== BUILD_VERIFIED ===')
sftp.close()
c.close()
