#!/usr/bin/env python3
"""构造双系统 p19 镜像 = [lk2nd 补齐到 512KiB] + [主线 boot 镜像]。

用法:
  python3 make_p19_dual.py \
    --lk2nd build-inputs/lk2nd-msm8974.img \
    --boot  build-inputs/boot-virgo-mainline-qcdt.img \
    --out   /tmp/p19-dual.img

输出会校验:
  - lk2nd <= 512KiB；不足部分零填充
  - 最终镜像 offset 0 与 offset 512KiB 都是 Android boot magic 'ANDROID!'
  - 打印各段 md5，方便对照 releases/CHECKSUMS.md
"""
import argparse, hashlib, struct, sys

PAGE = 2048
LK_SLOT = 512 * 1024
MAGIC = b"ANDROID!"


def md5(b: bytes) -> str:
    return hashlib.md5(b).hexdigest()


def boot_header_ok(b: bytes, off: int) -> bool:
    return b[off:off + 8] == MAGIC


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lk2nd", required=True, help="lk2nd-msm8974.img")
    ap.add_argument("--boot", required=True, help="主线 boot 镜像 (推荐 -qcdt 版)")
    ap.add_argument("--out", required=True, help="输出 p19 组合镜像")
    a = ap.parse_args()

    lk = open(a.lk2nd, "rb").read()
    boot = open(a.boot, "rb").read()

    if len(lk) > LK_SLOT:
        print(f"ERROR: lk2nd {len(lk)}B > {LK_SLOT}B", file=sys.stderr)
        return 2
    if not boot_header_ok(boot, 0):
        print("ERROR: boot 镜像缺少 ANDROID! magic", file=sys.stderr)
        return 2

    lk_slot = lk + b"\x00" * (LK_SLOT - len(lk))
    out = lk_slot + boot

    # 校验两个 512KiB 边界
    ok0 = boot_header_ok(out, 0)
    ok1 = boot_header_ok(out, LK_SLOT)
    if not (ok0 and ok1):
        print(f"ERROR: magic check off0={ok0} off512K={ok1}", file=sys.stderr)
        return 2

    # 读出主线段 kernel/dt 大小供核对
    ks, rs, dts = struct.unpack("<III", boot[8:20]), None, struct.unpack("<I", boot[40:44])[0]
    open(a.out, "wb").write(out)

    print(f"lk2nd      : {len(lk)}B -> {LK_SLOT}B (zero-fill {LK_SLOT - len(lk)}B), md5={md5(lk)}")
    print(f"boot image : {len(boot)}B, kernel_size={ks[0]} dt_size={dts}, md5={md5(boot)}")
    print(f"p19 output : {len(out)}B ({len(out)/1024/1024:.2f}MiB), md5={md5(out)}")
    print(f"magic      : off0={out[:8].decode(errors='replace')} off512K={out[LK_SLOT:LK_SLOT+8].decode(errors='replace')}")
    print("OK: 可在原厂 fastboot 下 fastboot flash boot " + a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
