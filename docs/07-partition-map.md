# 分区表与启动链

## 1. eMMC 分区布局（约 14.7GiB / 25 分区）

| 分区 | 大小 | 本项目用途 | 能否动 |
|---|---|---|---|
| p1–p18 | 各不同 | 高通固件：sbl1 / tz / rpm / modem / persist / misc 等 | 🔴 绝对不动 |
| **p19** | 16MiB | **boot**：前 512KiB = lk2nd，其后 = 主线 boot 镜像 | ✅ 本项目刷写 |
| **p20** | 16MiB | **recovery**：放原厂 MIUI boot.img（音量上+电源引导） | ✅ 本项目刷写 |
| p21–p22 | — | 固件 / 其它 | 不动 |
| p23 | 1.5G | system（MIUI 本体） | 不动 |
| **p24** | 384MiB | cache：`/cache/ml-stage2.sh` 启动链中转 | ⚠️ 别在 MIUI/recovery 里清缓存 |
| **p25** | ≈13GiB | userdata：MIUI /data + `virgo-root.img`（10GiB loop，Alpine rootfs） | ✅ 只加 loop 文件，不动 MIUI 数据 |

> p24 与 p25 的 ext4 UUID 相同，**绝不能按 UUID 挂载**，一律按设备路径 `/dev/mmcblk0pNN`。

## 2. 启动链

```
原厂 SBL/LK → p19 前 512KiB 的 lk2nd
  ├─ 不按键（normal_boot）→ lk2nd_boot() 扫到主线 boot 镜像 → 主线 Linux 6.16.12
  │     └─ PID1 = /bin/sh /init (initramfs，内嵌 busybox)
  │           → 挂 p24 到 /cache → /cache/ml-stage2.sh
  │           → 挂 p25 上的 virgo-root.img loop → chroot → /usr/local/sbin/virgo-boot.sh
  │           → ml-wlan.sh（WiFi/SSH + 后台拉起各守护）
  └─ 音量上+电源（boot_into_recovery）→ 跳过 lk2nd → 原厂 aboot 读 p20 → 原厂 MIUI boot.img
```

要点：

- PID1 是 initramfs 里的 `/init`，**不读 `/etc/inittab`**。要注入开机逻辑，改 `ml-stage2.sh` → `virgo-boot.sh` 链，不要改 inittab。
- `ml-wlan.sh` 由 `ml-stage2.sh` 分离后台拉起；它在第 16/17 行后台调用 `virgo-boot.sh` 与 `virgo-pulseaudio.sh`。
- 息屏：`virgo-boot.sh` 调 `virgo-bl.sh off`，用「亮度 0→4095→0 + bl_power=4」制造 0↔非0 跨越，真正关闭 WLED 模块（只写一次 0 是"假关"）。

## 3. boot 镜像结构（boot-virgo-mainline-*.img）

```
[ ANDROID! header, 2048 B ]
  kernel_size  = 7730373   (zImage + appended DTB)
  ramdisk_size = 32768     (头字段沿用原厂；实际无独立 ramdisk 段，initramfs 内嵌在 zImage 里)
  dt_size      = 2512896   (原厂 QCDT blob；补丁版仅改表项 86 字节)
[ zImage (含内嵌 initramfs cpio.gz) ]
[ appended DTB (111301 B，含内存段/bootargs)   ← zImage 内相对偏移 7619072 / 文件偏移 7621120 ]
[ padding 到页对齐 ]
[ QCDT blob (2512896 B，QCDT magic "QCTD")   ← 文件偏移 7733248 ]
```

- `boot-virgo-mainline.img`（b2783fa6）：QCDT blob 原厂原样，原厂 LK 下 `fastboot boot` 用。
- `boot-virgo-mainline-qcdt.img`（5e456811）：QCDT 表项打补丁（platform_id/variant 覆盖更多组合），供 lk2nd 过 device-tree 匹配门；**双系统 p19 用这个**。

## 4. 回退路径

- **回 MIUI（保留双系统）**：物理断电 → 音量上+电源。
- **彻底回原厂**：原厂 fastboot 下 `fastboot flash boot virgo_boot.img` + `flash recovery stock-recovery-virgo.img`。
  若卡在 lk2nd 环境，用 `scripts/flash/restore_stock.sh` 两段刷，重组 md5 应 = `890f3785…`。
- 原厂 boot 备份 md5 `890f3785ca45d8116792bcf94e8a5640`，recovery 备份 md5 `c1e5cef9a70f52fc15e722f9612b2b73`，
  两者是本项目的"后悔药"，任何刷写前都应先确认它们可用。

## 5. 原厂 boot / recovery 镜像是怎么来的

`releases/virgo_boot.img` 与 `releases/stock-recovery-virgo.img` **不是网上下载的，也不是从线刷包提取的**，
而是开发时直接从本项目那台 virgo 的 eMMC 分区 `dd` 读出来的原厂副本：

| 镜像 | 来源分区 | 大小 | md5 | 可信依据 |
|---|---|---|---|---|
| `virgo_boot.img` | `p19`（`/dev/mmcblk0p19`）前 14739456 B | 14739456 | `890f3785…` | 主线开发全程用 `fastboot boot` 临时启动，p19 从未刷写，故 dump 即出厂原厂 boot |
| `stock-recovery-virgo.img` | `p20`（`/dev/mmcblk0p20`）整分区 | 16777216 | `c1e5cef9…` | 与设备侧 p20 全分区 md5 逐字一致 |

两份都做了 VM + 本地 + 设备分区三方 md5 印证，镜像头是合法 `ANDROID!` boot image
（kernel / ramdisk / dt 2512896 的 QCDT 表）。版权归小米/高通，仓库附带仅为溯源与个人备份参考。

### 🔴 强烈建议：自己备份自己手机的镜像，不要用本仓库的备份去刷你的机器

原厂 boot/recovery 是**设备相关**的：不同生产批次、不同地区/运营商固件、不同 MIUI 版本的
kernel、ramdisk、QCDT 表都可能不同。本仓库这两份对应的是本项目那台 **6.0.1 / MIUI V9** 的 virgo，
md5 只对那台机器成立。**别人的机器刷错原厂 boot 可能起不来、充电/触摸异常，甚至丢数据。**

正确做法是在**动手刷任何东西之前**，先在**你自己手机的 MIUI 状态下**把 p19 / p20 原样 dump 出来保存：

```bash
# 前提：手机已 root（MIUI 下），能拿到 root shell；全程只读，不动分区
adb shell 'su -c "head -c 14739456 /dev/mmcblk0p19" ' > my-virgo-boot.img
adb shell 'su -c "cat /dev/mmcblk0p20" '            > my-virgo-recovery.img

# 或用 dd（p19 只读有效 boot 长度 14739456 B = 28788×512，p20 整分区）
adb shell 'su -c "dd if=/dev/mmcblk0p19 bs=512 count=28788" ' > my-virgo-boot.img
adb shell 'su -c "dd if=/dev/mmcblk0p20" '                     > my-virgo-recovery.img

# 校验：必须 magic = ANDROID!，并记下你自己这份的 md5（这是你唯一的后悔药）
md5sum my-virgo-boot.img my-virgo-recovery.img
```

> 分区号用 `adb shell 'su -c "cat /proc/partitions"'` 先核对：本项目 virgo 是 **p19=boot / p20=recovery**；
> 分区布局在不同机型/固件上可能不同，务必以你自己设备的 `/proc/partitions` 和 `ANDROID!` magic 为准。
> 备份文件至少留两份（本机 + 异地），刷写前再核一次 md5。

**避坑**：`/cache/saved.file` 名字和大小都像 boot dump（14743552 B、magic 也是 `ANDROID!`、只比原厂大 4096 B），
但 md5 是 `90f902dd…`、与 p19 不符、来源不明，**不是原厂 boot，绝不能用于回退**。只认你自己从 p19/p20 dump 的镜像。
