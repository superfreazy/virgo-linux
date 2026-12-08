# 工具清单（版本 / 来源）

> 所有第三方工具只列版本与下载地址，源码/二进制不随本仓库分发。

## 1. 刷机与主机工具

| 工具 | 版本 | 来源 / 安装 |
|---|---|---|
| Android Platform Tools (adb / fastboot) | 任意近期版本（验证用 34.x） | <https://developer.android.com/tools/releases/platform-tools> |
| `dtc` (device tree compiler) | 1.6.x 及以上 | `apt install device-tree-compiler`；源码 <https://git.kernel.org/pub/scm/utils/dtc/dtc.git> |
| Python 3 | 3.10+ | <https://www.python.org/downloads/>；本仓库 `scripts/` 下的打包/补丁脚本用 |
| `curl` / `wget` | 系统自带 | 下载 Release 资产用 |
| `md5sum` / `sha256sum` | coreutils | 校验产物，**刷机前必用** |

> Windows 主机可用 Git Bash 运行上述命令行工具；USB 直通给 Linux 虚拟机时，adb/fastboot 在**虚拟机里**跑。

## 2. 交叉编译工具链

| 用途 | 工具链 | 来源 |
|---|---|---|
| 主线 6.16.12 内核 | **clang / LLVM 18**（`LLVM=1`，配 `arm-linux-gnueabihf-` 的系统头/链接器或 lld） | `apt install clang-18 lld-18 llvm-18`；预编译版 <https://apt.llvm.org/> |
| 主线 6.16.12 内核（备用） | GNU `arm-linux-gnueabihf-` gcc 12+ | `apt install gcc-arm-linux-gnueabihf` |
| 用户态 armhf 程序 | musl 交叉工具链（静态二进制，避免 glibc 在老内核上的兼容问题） | <https://musl.cc/arm-linux-musleabihf-cross.tgz> |
| 3.4 下游内核（仅当回溯旧版本时） | **Bootlin gcc 6.4.0**（`armv7-eabihf--glibc--stable-2018.02-2`） | <https://toolchains.bootlin.com/downloads/releases/toolchains/armv7-eabihf/tarballs/armv7-eabihf--glibc--stable-2018.02-2.tar.bz2> |

> 🔴 工具链铁律：**编译器版本必须匹配内核年代**。主线 6.16 用 clang/LLVM；gcc 10.5 编 3.4 会"启动即死、零输出"。
> 本仓库主线产物一律用 clang/LLVM 18 构建。

## 3. 内核与引导源码

| 组件 | 版本 / 分支 | 来源 |
|---|---|---|
| 主线内核 | 6.16.12，分支 `qcom-msm8974-6.16.y` | <https://github.com/msm8974-mainline/linux> |
| lk2nd | 23.1（msm8974，已内置 virgo 设备树） | <https://github.com/msm8916-mainline/lk2nd> |
| 原厂下游内核（DTS 参考） | lineage-18.1 分支 | <https://github.com/Mi3-4-Dev/android_kernel_xiaomi_virgo> |
| 小米官方设备树参考 | — | <https://github.com/MiCode/kernel_devicetree> |

## 4. 用户态与固件

| 组件 | 版本 | 来源 / 安装 |
|---|---|---|
| Alpine Linux rootfs 种子 | 3.19.5 armhf（minirootfs，约 3 MB） | <https://dl-cdn.alpinelinux.org/alpine/v3.19/releases/armhf/alpine-minirootfs-3.19.5-armhf.tar.gz>（VM 侧制作种子用，见 `docs/04` 第 7 步） |
| qemu-user-static | 系统包（x86_64 主机上模拟 armhf chroot） | `apt install qemu-user-static`；VM 侧 `chroot` 装基础包用 |
| busybox | 1.36.1（静态，内嵌 initramfs） | <https://busybox.net/downloads/> |
| BlueZ | 5.70-r0 | Alpine `apk add bluez bluez-deprecated` |
| PulseAudio + bluez 模块 | Alpine 3.19 版本 | `apk add pulseaudio pulseaudio-bluez pulseaudio-alsa pulseaudio-utils` |
| alsa-plugins-pulse（MP3→PA） | 1.2.7.1-r2 | Alpine `apk add alsa-plugins-pulse` |
| mpg123（MP3 解码） | 1.32.8 | Alpine `apk add mpg123` |
| Docker | 25.0.5 | Alpine `apk add docker`（armhf） |
| Portainer CE | 2.45.3 (lts) | `docker pull portainer/portainer-ce:lts` |
| mtd / 固件 | WCNSS `wcnss.mdt` + `b00..b09`、`wlan/prima/*` | 从 MIUI `/system/etc/firmware/` 提取，按设备实际情况准备 |

## 5. 板上配置来源说明（避免重复造轮子）

本项目只维护 virgo 特有的部分，通用组件直接引用上游：

- 内核 defconfig 基线：主线 `config-postmarketos-qcom-msm8974.armv7`（来自 pmaports <https://gitlab.postmarketos.org/postmarketOS/pmaports>），
  virgo 差异部分见 `config/kernel/`。
- virgo DTS：以同 SoC 的 `qcom-msm8974pro-fairphone-fp2.dts` / `qcom-msm8974-lge-nexus5-hammerhead.dts` 为模板，
  按 virgo 的 PMIC（PMA8084@0/1 + PM8941@2/3）、JDI 面板、WCNSS 改写；本仓库提供最终 DTS，不重复上游 dtsi。
- lk2nd 设备树已含 virgo，无需自行添加。
