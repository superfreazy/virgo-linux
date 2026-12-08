# 产物校验和与来源说明

> 刷机前必须先校验。`md5sum <file>` / `sha256sum <file>`，与本表逐字比对，不一致不要刷机。
> 镜像不进 Git 仓库，作为 GitHub Releases 资产分发：
> <https://github.com/superfreazy/virgo-linux/releases/tag/v1.0.0>；下载到对应目录后再校验。
> 目录约定：**`releases/` = 最终可直接刷写/部署的产物；`build-inputs/` = 自行编译/拼接时才用的原料（见其 README）。**

## 0. 下载 Release 资产

```bash
BASE=https://github.com/superfreazy/virgo-linux/releases/download/v1.0.0
cd "$REPO"
curl -fL -o releases/p19-dual.img              $BASE/p19-dual.img
curl -fL -o releases/virgo_boot.img            $BASE/virgo_boot.img
curl -fL -o releases/stock-recovery-virgo.img  $BASE/stock-recovery-virgo.img
curl -fL -o releases/btqcomsmd-nop.ko          $BASE/btqcomsmd-nop.ko
# 自行编译/重新拼 p19 时才需要 build-inputs/ 的原料：
curl -fL -o build-inputs/lk2nd-msm8974.img          $BASE/lk2nd-msm8974.img
curl -fL -o build-inputs/boot-virgo-mainline-qcdt.img $BASE/boot-virgo-mainline-qcdt.img
curl -fL -o build-inputs/boot-virgo-mainline.img    $BASE/boot-virgo-mainline.img
curl -fL -o build-inputs/virgo-appended.dtb         $BASE/virgo-appended.dtb
curl -fL -o build-inputs/btqcomsmd-orig.ko          $BASE/btqcomsmd-orig.ko
```

## 1. 最终刷机镜像（`releases/` 顶层）

| 文件 | 大小 (B) | MD5 | 用途 |
|---|---|---|---|
| `p19-dual.img` | 10770432 | `5bc847346c8f0f7363caab560ad14908` | **刷 p19 用成品**：lk2nd(前512KiB) + 主线qcdt 已拼好，原厂 fastboot 下 `fastboot flash boot` 一步到位 |
| `virgo_boot.img` | 14739456 | `890f3785ca45d8116792bcf94e8a5640` | 原厂 MIUI boot 备份。双系统时放 p20，或用于回退 |
| `stock-recovery-virgo.img` | 16777216 | `c1e5cef9a70f52fc15e722f9612b2b73` | 原厂 recovery 备份，回退用 |
| `btqcomsmd-nop.ko` | 341108 | `fc24489d6437e78abf11f0c3b995ea0a` | 蓝牙最终模块（原版仅 5 字节 NOP 补丁），hci0 可 `up` |

SHA256：

```
e94b2e49c41477a08e20cdbce3e137eee30c6ca5f1fb3ed9244e0546b1ba536b  p19-dual.img
0e852458d22c0fb400cf92055768dbeacf12e4f39a56752c2e81061a4ff0b65c  virgo_boot.img
1855fab73bf75f761d170f061c3e4cd9d91469be33cb2fafc7141483f289fc3b  stock-recovery-virgo.img
dc2e9b04bf058a7f79bc840f870e3b24ec7a4c917c50a8d42a377e9687e79660  btqcomsmd-nop.ko
```

## 2. 构建原料（`build-inputs/`，非刷机镜像）

| 文件 | 大小 (B) | MD5 | 用途 |
|---|---|---|---|
| `lk2nd-msm8974.img` | 329744 | `a5e5bf462785a0a8dc769555e75a7984` | lk2nd 23.1 secondary bootloader，拼 p19 的前 512KiB 段 |
| `boot-virgo-mainline-qcdt.img` | 10246144 | `5e456811be7a5bad708a1cfac6e2636f` | 主线 6.16.12 boot，QCDT 已补丁，p19 主线段 |
| `boot-virgo-mainline.img` | 10246144 | `b2783fa689cc09cc2ea549ac404c039f` | 原版主线 boot，原厂 LK 下 `fastboot boot` 临时验证用 |
| `virgo-appended.dtb` | 111301 | `d2bea01b964214fc97da7ae74695e2c1` | 主用镜像提取的 appended DTB，二次开发对照 |
| `btqcomsmd-orig.ko` | 341108 | `317a9031278d04c970a47eb702db7c25` | 蓝牙模块原版，供重做 5 字节 NOP 补丁 |

## 3. 最终设备端脚本（`config/device/`，随 rootfs 部署）

| 文件 | 大小 (B) | MD5 | 用途 |
|---|---|---|---|
| `virgo-boot.sh` | 5326 | `d35381dd34bb8ea84573ce803899c098` | 开机 bring-up：modprobe / 背光 / 充电 / dockerd / 蓝牙栈 |
| `ml-wlan.sh` | 4685 | `baba0a5c4063b7e271877e4a0ed94f39` | WiFi + 默认路由，后台拉起 boot 与 PA 脚本（唯一自启入口） |
| `virgo-charge.sh` | 3906 | `0e092e7a122cdeca1cf14021a79f8294` | 充电闸门 + 状态灯唯一 owner（≤85 充 / ≥95 停） |
| `virgo-pulseaudio.sh` | 1099 | `f1acd93971e0329f800de10a0ced5966` | PulseAudio system 模式自启，禁 AVRCP 绝对音量 |
| `virgo-bl.sh` | 1261 | `7436ab334dfa791c0d9479e3d52e78fc` | 背光控制 |
| `virgo-wifi-keeper.sh` | 1333 | `f45e3f7b0ca5c03c731a2e92613d7a81` | WiFi 保活 |
| `pa-bt.pa` | 222 | `3ac4cf298b71a9d622e4b85d4149364a` | PA 蓝牙配置（`/etc/pa-bt.pa`） |
| `asound.conf` | 149 | `9250005523c96a6a248568c5d4632bbb` | ALSA bluealsa 直连备用配置（`/etc/asound.conf`） |

> 全部脚本 md5 均于 2026-12-08 从真机只读拉取逐字核对，与运行中的生产系统一致。
> `virgo-boot.sh` 是"冻结版"——蓝牙段曾因加等待循环导致开机卡死，现行版已定稿；
> 新服务一律做成独立脚本 + `ml-wlan.sh` 加一行后台调用，不要直接改 `virgo-boot.sh`。

## 4. 来源 / 版权

- **本项目原创（MIT）**：`scripts/`、`config/device/`、`config/kernel/` 下的 virgo 设备树与配置片段、全部文档。
- **主线 Linux 6.16.12**：<https://github.com/msm8974-mainline/linux> 分支 `qcom-msm8974-6.16.y`（GPL-2.0）。不重新分发源码，只给设备树与配置。
- **lk2nd 23.1**：<https://github.com/msm8916-mainline/lk2nd>（MIT）。
- **Alpine Linux 3.19.x armhf**：<https://alpinelinux.org/downloads/>。rootfs 在设备上在线构建，见 `docs/08-rootfs-production.md`，本项目不含二进制。
- **busybox 1.36.1**：<https://busybox.net/>（GPL-2.0），静态内嵌于 initramfs。
- **BlueZ / PulseAudio / bluez-alsa / Docker**：由 Alpine `apk add` 安装，本项目只给配置与清单。
- **原厂 boot / recovery**：`virgo_boot.img`、`stock-recovery-virgo.img` 是从本项目那台 virgo 的 p19/p20 分区
  `dd` 读出的原厂副本（非网络下载/线刷包提取），版权归小米/高通，仅作溯源与个人备份参考。
  🔴 **原厂镜像是设备相关的，强烈建议你自己从自己的手机 dump 一份 p19/p20 备份再用，不要用本仓库的备份刷你的机器**——
  获取命令、校验方法与 `saved.file` 陷阱见 [`../docs/07-partition-map.md`](../docs/07-partition-map.md) 第 5 节。

## 5. 废弃/中间产物

见 [`../legacy/README.md`](../legacy/README.md) 与 [`../build-inputs/README.md`](../build-inputs/README.md)。
**`legacy/` 里的一切禁止用于新刷机**，只作溯源。
