# 【废弃区】中间版本与踩坑产物

> 🔴 **本目录里的任何文件都禁止用于新刷机或新编译。** 只作溯源与复盘。
> 最终产物在 `releases/`，最终脚本在 `config/device/`，最终构建脚本在 `scripts/build/`。

这个目录把整个移植/刷机过程中产生过的**中间版本、失败版本、被取代的方案**统一隔离出来，
目的只有一个：避免后续编译时拿错素材（历史上多次因误用中间产物导致启动挂、卡死、重复劳动）。

## 1. 中间镜像 `images/`

| 文件 | 状态 | 说明 |
|---|---|---|
| `boot-virgo-mainline-nodt.img` | ❌ 废弃 | `dt_size=0` 版本。LK 拒绝启动，停在 fastboot 页。主线 boot 必须带 QCDT blob |
| `boot-virgo-mainline-nodt-log.img` | ❌ 废弃 | 同上，加内核日志通道的变体，同样起不来 |
| `virgo-lk2nd-combined.img` | ❌ 中间产物 | 11-14 生成的组合镜像，**主线段用的是原版镜像（b2783fa6）而非 QCDT 补丁版（5e456811）**。真正的 p19 组合请用 `scripts/flash/make_p19_dual.py` 重新构造 |
| `virgo-lk2nd-combined-log.img` | ❌ 中间产物 | 同上 + 日志变体，且文件被截断（8257536B），不可用 |
| `virgo_boot_head512.img` / `virgo_boot_tail.img` | ⚙️ 过程件 | 原厂 boot 拆出的前 512KiB 与其余部分，回退脚本的中间产物，非独立可刷镜像 |
| `stock-boot-virgo.img` | ♻️ 重复副本 | 与 `releases/virgo_boot.img` 字节相同（md5 `890f3785…`），此处为历史副本 |

## 2. 废弃内核模块 `modules/`

| 文件 | 状态 | 说明 |
|---|---|---|
| `btqcomsmd-crcfix.ko` | ❌ 危险 | 全量重编后 objcopy 替换 17 个符号 CRC 的版本。加载触发内核 Oops 且 `rmmod -f` 卸不掉，留半死模块 |
| `btqcomsmd-fixed.ko` / `btqcomsmd-final.ko` | ❌ 废弃 | 同一CRC补丁路线的中间 attempt，均非最终方案 |
| ✅ 最终方案 | | `releases/btqcomsmd-nop.ko`（md5 `fc24489d…`）：原版仅 NOP 一条 set_bit + 对应重定位，5 字节改动，零 Oops |

> 教训：不要在 7×24 系统上加载手动 CRC patch 的 ko。最终方案证明"最小字节改动"远比"全量重编 + CRC 修补"稳。

## 3. 废弃启动脚本 `scripts/`

| 文件 | 状态 | 说明 |
|---|---|---|
| `virgo-boot.sh.orig.deprecated` | ❌ 旧版 | md5 `4e684b94…`，蓝牙持久化之前的基线 |
| `virgo-boot.sh.autostart-v1.deprecated` | ❌ 失败 | md5 `6ab288c5…`，把 bluealsa 自启塞进 virgo-boot.sh 的第一版，bluealsa 没起来 |
| `virgo-boot.sh.autostart-v2.deprecated` | ❌ 危险 | md5 `1463d908…`，加了等待循环，**导致界面卡死/网络全断、需物理救援** |
| `virgo-boot.syslogd.bad` | ❌ 坏版 | md5 `6866505d…`，加 syslogd 块的版本（曾被 SFTP 中断写成 0 字节） |
| `ml-wlan.sh.bluealsa.deprecated` | ❌ 废弃方案 | md5 `5d775c80…`，bluealsa 自动启动版。bluealsa 有 AVRCP 绝对音量无声问题，已被 PulseAudio 取代 |
| `ml-wlan.sh.baseline.deprecated` / `ml-wlan.sh.old.deprecated` | ❌ 旧版 | 两份字节完全相同（md5 `f072c3df…`，即"删 bluealsa 行"目标版），实为同一文件的重复归档，非两个不同阶段 |
| `virgo-bl.sh.old-3223a767.deprecated` | ❌ 旧版 | md5 `3223a767…`，背光脚本旧版。设备上实际运行的是 `7436ab33…`（见 `config/device/`） |
| `virgo-powermgr.sh.superseded-by-charge.deprecated` | ❌ 被取代 | md5 `a31efd02…`，旧充电方案（VADC 电压估电量 + Full 信号停充）。设备上已不存在，现行方案是 `virgo-charge.sh`（读 BMS `smbb-bif/capacity`，≤85 充 / ≥95 停） |
| ✅ 最终版 | | `config/device/virgo-boot.sh`（`d35381dd…`）+ `config/device/ml-wlan.sh`（`baba0a5c…`）+ 同目录其余 6 个脚本，md5 均已与真机核对 |

## 4. 废弃音频方案说明

A2DP 曾尝试两条用户态路径：

- **bluealsa 4.1.1**（`-p a2dp-source`）：能出声一次，但反复出现对端协议栈卡死与无声。根因是 AVRCP 绝对音量同步。已废弃。
- **PulseAudio**（`--system` + `avrcp_absolute_volume=false`）：最终方案，稳定可控复现。配置见 `config/device/`，脚本由 `ml-wlan.sh` 第 17 行拉起。

`config/device/virgo-bluealsa.sh.deprecated` 即 bluealsa 时代的自启脚本，保留作溯源，勿启用。

## 5. 为什么这样隔离

历史上多次"编译新模块时误判"都源于：目录里同时躺着好几个名字相近的 `*.img` / `*.ko` / `virgo-boot.sh*`，
拿错一个就是启动挂或卡死。本项目的约定是：

- **只有 `releases/`（最终产物）/ `build-inputs/`（编译原料）/ `config/device/` / `scripts/build/` 是"活"的**；
- 所有 `legacy/` 文件统一带 `.deprecated` / `.bad` 后缀或放在本目录内，且从不出现在刷机脚本的默认路径里。
