# virgo-linux

> 把一台 2014 年的小米 Note（代号 **virgo**，骁龙 801 / MSM8974）改造成 7×24 内网 Linux 服务器：
> 主线 Linux 6.16.12 + Alpine 3.19 armhf + WiFi/SSH + Docker/Portainer + 蓝牙 A2DP + 呼吸灯 + 息屏 + 85–95% 充电保护。
>
> 本仓库提供**可复现的编译链**、**已在真机验证的最终产物**，以及**两套刷机流程**：
> ① 下载源码自己编译；② 用我们编译好的产物快速刷机。

## 这是什么 / 不是什么

- **是**：一套在真机上验证过的移植与刷机配方（recipe），产物可下载、流程可复现，可作为从零移植 MSM8974 机型的参考。
- **不是**：Android ROM，不是一键 root 工具，也不是通用高通刷机教程。它只针对小米 Note LTE（virgo / MSM8974Pro / armv7）。
- **风险**：涉及 boot 分区写入与双系统布局，操作不当会变砖。动手前请完整备份，理解每一步。本项目按原样提供，不附带任何担保。

## 目标机与最终状态

| 项目 | 值 |
|---|---|
| 机型 | 小米 Note LTE（virgo，MSM8974Pro / 骁龙 801，Krait 400，**32 位 ARMv7 → armhf**），3GB RAM |
| 内核 | 主线 Linux **6.16.12**（fork：`msm8974-mainline/linux`，分支 `qcom-msm8974-6.16.y`）；clang/LLVM 编译 |
| 系统 | Alpine 3.19.x armhf，rootfs 在 p25 上的 `virgo-root.img` loop 镜像（10GiB） |
| 引导 | **双系统**：p19 = lk2nd + 主线 Linux（默认开机进），p20 = 原厂 MIUI boot（音量上+电源进） |
| 网络 | WiFi `wlan0` 192.168.31.128/24（网关 192.168.31.1）；SSH `root` / `virgo2026`（首次登录后请改密） |
| 容器 | Docker 25.0.5 + Portainer CE 2.45.3，bridge + iptables NAT，overlay2 |
| 蓝牙 | WCN3680 (SMD，非 UART)，BlueZ 5.70 + **PulseAudio**（`avrcp_absolute_volume=false`）A2DP source |
| 已知短板 | 主线 DRM/msm 未 probe 出显示管线，屏幕停在 bootloader 残帧（开机脚本强制息屏）；Suspend 不可用；modem/通话未通 |

## 两条路线（按目标选一条）

| 路线 | 适合谁 | 文档 |
|---|---|---|
| **A. 用预编译产物快速刷机** | 只想让机器跑起来、不关心内核编译 | [`docs/03-flash-prebuilt.md`](docs/03-flash-prebuilt.md) |
| **B. 下载源码自己编译** | 要改 DTS / 内核配置 / 设备脚本 | [`docs/04-build-from-source.md`](docs/04-build-from-source.md) |

两条路线最终汇合于同一套双系统布局：p19 放 lk2nd + 主线，p20 放原厂 MIUI boot。
编译路线只是多出"产出 boot 镜像与 DTB"的前半段。

## 下载预编译产物

最终镜像**不放在 Git 仓库里**，而是作为 **GitHub Releases 资产**分发（参照 A688T-Linux，仓库保持纯文本）：

- 最新发布：<https://github.com/superfreazy/virgo-linux/releases/latest>
- 本配方对应版本 `v1.0.0`：<https://github.com/superfreazy/virgo-linux/releases/tag/v1.0.0>

下载下列资产到仓库的 `releases/` 目录，然后按 [`releases/CHECKSUMS.md`](releases/CHECKSUMS.md) 校验 md5/sha256 后再刷：

| Release 资产 | 用途 |
|---|---|
| `p19-dual.img` | **刷 p19 的成品**：lk2nd + 主线 qcdt 已拼好，原厂 fastboot 下一条命令写入 |
| `virgo_boot.img` | 原厂 MIUI boot，放 p20 / 回退用 |
| `stock-recovery-virgo.img` | 原厂 recovery，回退用 |
| `btqcomsmd-nop.ko` | 蓝牙最终模块 |

`build-inputs/` 的原料镜像（lk2nd、主线 boot、DTB、原版 ko）同样作为 Release 资产提供，仅自行编译/重新拼接时才需下载，正常刷机不用。rootfs 没有二进制成品，按 [`docs/08-rootfs-production.md`](docs/08-rootfs-production.md) 在设备上在线增量构建（含每台机器的 SSH key / 凭据 / 容器数据，不适合公开分发）。

> 🔴 **boot 镜像不含 rootfs**：两条路线刷完 boot 后，能否进 6.16 + SSH 取决于目标机 p25 上是否
> 已有 `/mnt/p25/virgo-root.img`（`/cache/ml-stage2.sh` 从这里挂根）。**全新 MIUI 机器须先建好 rootfs
> 再刷 boot**，否则只会落到 initramfs 应急 shell。详见 [`docs/03`](docs/03-flash-prebuilt.md) 开头前提
> 与 [`docs/08`](docs/08-rootfs-production.md) 第 0.1 节。

刷机前务必按 [`releases/CHECKSUMS.md`](releases/CHECKSUMS.md) 校验 MD5/SHA256。

> 🔴 **先备份你自己的原厂镜像**：`virgo_boot.img` / `stock-recovery-virgo.img` 是从项目那台 virgo 的 p19/p20
> dump 出来的、设备相关，别直接用它刷你的机器。刷机前请在自己手机的 MIUI 状态下 dump 一份 p19/p20 保存，
> 方法与 `saved.file` 陷阱见 [`docs/07-partition-map.md`](docs/07-partition-map.md) 第 5 节。

## 前置条件（精要）

- **硬件**：小米 Note LTE（virgo）一台、电量充足、USB 数据线、可接入的 2.4GHz WiFi（弱信号会导致周期性断连）。
  - **Bootloader 必须已解锁**（MIUI 绑定小米账号走官方 Mi Unlock，通常需等待数天）。
- **主机**：Linux x86_64（Ubuntu 22.04/24.04，推荐 VMware 虚拟机），手机 USB 直通给虚拟机；`adb`/`fastboot`；root/sudo。
- **关键工具**（均注明版本/来源，见 [`docs/02-tools.md`](docs/02-tools.md)）：fastboot、`dtc`、clang/LLVM 18、
  `arm-linux-gnueabihf`（armhf/armv7 **32 位**，不是 aarch64）、Alpine armhf rootfs 构建环境。
- **必读**：动手前先看 [`docs/01-prerequisites.md`](docs/01-prerequisites.md) 和 [`docs/06-lessons.md`](docs/06-lessons.md) 的铁律。

## 仓库结构

```
.
├── docs/                 说明文档（前置条件 / 工具 / 两条路线 / 验证 / 踩坑总结 / 分区表 / 生产 rootfs）
├── config/
│   ├── kernel/           已验证的内核 config 与 virgo DTS
│   └── device/           设备端最终脚本（boot / wlan / charge / pulseaudio / bl 等，冻结版）
├── scripts/
│   ├── build/            编译链：boot 镜像打包、DTB 自足化、QCDT 补丁、蓝牙 ko 补丁
│   ├── flash/            刷机：双系统 p19/p20 写入、回退
│   └── verify/           开机验收（SSH 通、功能 active 判据）
├── releases/             【最终产物目录】放从 Releases 下载的镜像 + CHECKSUMS.md（镜像本体不入库）
│   └── CHECKSUMS.md      产物校验和与来源说明，刷机前必核
├── build-inputs/         【编译原料目录】放从 Releases 下载的 lk2nd / 主线 boot / DTB / 原版 ko
│   └── README.md         各原料用途与重新拼 p19 的命令
└── legacy/               【废弃区】中间版本的说明（镜像本体不入库，仅留 README 溯源）
    └── README.md         每个中间版本的状态、md5、为何废弃
```

> 三层隔离：`releases/`（最终使用）→ `build-inputs/`（构建原料）→ `legacy/`（废弃）。
> 编译新模块时只会读 `releases/` 与 `config/device/`，不会误拿 legacy 里的中间产物。

## 重要约定（铁律摘要）

1. **判据**：只看"能进系统 + SSH 通 + 服务 active + 容器能跑/蓝牙能连"，不看 `Sending OKAY`、不看返回码 0、不看枚举到 USB。
2. **双系统默认回主线 Linux**：真重启（`echo b > /proc/sysrq-trigger`）默认进主线；进 MIUI 必须物理「音量上+电源」。
3. **`fastboot flash` 与 `fastboot boot` 绝不在同一 USB 会话连续执行**；刷写只在原厂 fastboot 环境做。
4. **`virgo-boot.sh` 是冻结区**（md5 `d35381dd`）：加新服务用独立脚本 + `ml-wlan.sh` 一行调用，脚本内禁止无条件等待循环。
5. **远程写文件一律 SFTP `open(path,'wb')` 直写 → 立刻读回校验字节数/md5 → `sync`**；禁用 `base64 -d > 目标` + `mv -f`。
6. **编译器版本必须匹配内核年代**：主线 6.16 用 clang/LLVM；3.4 用 gcc 6.4。工具链错配会导致"启动即死、零输出"。

## 许可

- 本仓库原创脚本、配置、文档采用 MIT 许可（见 [LICENSE](LICENSE)）。
- 第三方组件（Linux 内核、lk2nd、busybox、Alpine、BlueZ、PulseAudio、原厂 boot/recovery）各自遵循其原始许可；
  本仓库只引用下载链接与用法，不重新分发其源码（具体来源见 [`releases/CHECKSUMS.md`](releases/CHECKSUMS.md)）。

## 致谢与参考

- 主线内核 fork：[msm8974-mainline/linux](https://github.com/msm8974-mainline/linux)（`qcom-msm8974-6.16.y`）。
- 二次引导：[msm8916-mainline/lk2nd](https://github.com/msm8916-mainline/lk2nd)（23.1 已内置 virgo 设备树）。
- 移植方法参考 [postmarketOS](https://wiki.postmarketos.org/wiki/Qualcomm_MSM8974PRO-AC_Snapdragon_801)
  与同 SoC 的 Fairphone 2 / Nexus 5 (hammerhead) / klte 设备树。
- 详细来源链接与工具版本见 [`docs/02-tools.md`](docs/02-tools.md)。
