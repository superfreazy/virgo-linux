#!/usr/bin/env python3
"""Pack boot-virgo-mainline.img -- embedded-initramfs variant.

Evidence (from the FIRST real kernel log, /proc/last_kmsg after a mainline boot):
  Linux 6.16.12 booted fully to 2.49 s, then
    "Kernel panic - not syncing: VFS: Unable to mount root fs on unknown-block(0,0)"
  init/initramfs.c: with CONFIG_BLK_DEV_RAM=y, a FAILED unpack_to_rootfs()
  is silent and gets redirected to populate_initrd_image() (/dev/ram0), so
  /init never appeared in rootfs and prepare_namespace() panicked.

Fix (this variant):
  - CONFIG_INITRAMFS_SOURCE embeds the cpio in vmlinux -> /init always exists.
  - CONFIG_BLK_DEV_RAM disabled -> any future unpack failure is printed loudly.
  - NO external ramdisk at all: header ramdisk_size=0, no ramdisk segment,
    and no linux,initrd-* properties in the appended DTB.

Layout: page-aligned stock header, pad(zImage + appended DTB), stock QCDT blob.
The dt blob is byte-identical to the original (LK is guaranteed to accept it).
"""
import struct, os, shutil, subprocess

HOME = '/home/osboxes'
K = HOME + '/mainline-virgo/linux-src/linux-6.16.12-msm8974'
ZIMG = K + '/arch/arm/boot/zImage'
FINAL_DTS = HOME + '/virgo_final.dts'
ORIG_BLOB = HOME + '/virgo_orig.dtblob'
BB = '/tmp/busybox-1.36.1/busybox'
ROOT = HOME + '/initramfs_root'
STAGE = HOME + '/initramfs_stage'
CPIO = HOME + '/initramfs.cpio.gz'
ORIG = HOME + '/virgo_boot.img'
OUT = HOME + '/boot-virgo-mainline.img'
PAGE = 2048


def pad(b):
    r = len(b) % PAGE
    return b if r == 0 else b + b'\x00' * (PAGE - r)


log = lambda *a: print(*a, flush=True)

# ---- 1) refresh initramfs cpio (idempotent; kernel links the same file) ----
if os.path.exists(STAGE):
    shutil.rmtree(STAGE)
for d in ['bin', 'sbin', 'dev', 'proc', 'sys', 'etc', 'cache']:
    os.makedirs(STAGE + '/' + d)
shutil.copy(BB, STAGE + '/bin/busybox')
os.chmod(STAGE + '/bin/busybox', 0o755)
APPL = ("sh ash mount umount mkdir ln ls cat echo cp mv rm chmod test printf sleep "
        "ifconfig ip telnetd getty cttyhack setsid mdev dmesg stty reboot poweroff "
        "hostname head seq grep uname sync awk cut find date od hexdump insmod "
        "lsmod modprobe tail dd")
for a in APPL.split():
    os.symlink('busybox', STAGE + '/bin/' + a)
for dev, maj, minr in [('console', 5, 1), ('null', 1, 3), ('zero', 1, 5), ('tty', 5, 0)]:
    os.mknod(STAGE + '/dev/' + dev, 0o600 | 0o020000, os.makedev(maj, minr))
shutil.copy(ROOT + '/init', STAGE + '/init')
os.chmod(STAGE + '/init', 0o755)
os.chdir(STAGE)
os.system('find . | cpio -o -H newc | gzip > ' + CPIO)
log('cpio (linked into kernel via INITRAMFS_SOURCE)', os.path.getsize(CPIO))

# ---- 2) appended DTB (no initrd properties now) ----
dts = open(FINAL_DTS).read()
open('/tmp/virgo_build.dts', 'w').write(dts)
subprocess.check_call(['dtc', '-I', 'dts', '-O', 'dtb', '-p', '0x10000',
                       '-o', '/tmp/virgo_build.dtb', '/tmp/virgo_build.dts'])
dtb = open('/tmp/virgo_build.dtb', 'rb').read()
log('appended dtb', len(dtb))

# ---- 3) zImage + appended DTB ----
zdtb = open(ZIMG, 'rb').read() + dtb
open(HOME + '/zImage-dtb', 'wb').write(zdtb)
log('zImage-dtb', len(zdtb))

# ---- 4) dt blob: stock QCDT, untouched ----
qcdt = open(ORIG_BLOB, 'rb').read()
assert qcdt[:4] == b'QCDT'
assert len(qcdt) % PAGE == 0
log('dt blob (stock)', len(qcdt))

# ---- 5) assemble: header + pad(kernel) + dt blob, NO ramdisk segment ----
orig = open(ORIG, 'rb').read()
assert orig[:8] == b'ANDROID!', 'orig not ANDROID!'
hdr = bytearray(orig[:PAGE])
struct.pack_into('<I', hdr, 8, len(zdtb))          # kernel_size
struct.pack_into('<I', hdr, 16, 0)                 # ramdisk_size = 0
struct.pack_into('<I', hdr, 20, 0x01000000)        # ramdisk_addr (stock, unused)
struct.pack_into('<I', hdr, 24, 0)                 # second_size
struct.pack_into('<I', hdr, 40, len(qcdt))         # dt_size (stock value)
cmd = b'console=ttyGS0,115200n8 loglevel=8 ignore_loglevel initcall_debug rdinit=/init'
cb = cmd[:511] + b'\x00'
hdr[64:576] = cb + b'\x00' * (512 - len(cb))
out = bytes(hdr) + pad(zdtb) + qcdt
open(OUT, 'wb').write(out)
log('WROTE', OUT, len(out))

d = open(OUT, 'rb').read(2048)
ks, ka, rs, ra, ss, sa, ta, ps, dtsize = struct.unpack('<IIIIIIIII', d[8:44])
log('verify: kernel=%d ramdisk=%d dt=%d kaddr=%#x raddr=%#x tags=%#x page=%d'
    % (ks, rs, dtsize, ka, ra, ta, ps))
# verify the dt blob really starts right after the padded kernel
o = PAGE + ((ks + PAGE - 1) // PAGE) * PAGE
log('dt blob offset', o, 'magic', out[o:o + 4])
