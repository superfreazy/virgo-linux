# 前置条件

## 1. 设备与目标状态

| 项 | 要求 |
|---|---|
| 机型 | 小米 Note LTE，代号 **virgo**（MSM8974Pro / 骁龙 801 / armv7）。其它机型不适用 |
| Bootloader | **必须已解锁**。未解锁：MIUI 设置里绑定小米账号 → 开发者选项开 OEM 解锁 → 用官方 Mi Unlock 解锁（新账号通常需等约 7 天）。解锁会清空数据，提前备份 |
| 电量 | ≥ 50%，或全程插墙充。本项目有充电保护脚本，但引导阶段无 |
| WiFi | 2.4GHz AP，静态 IP 段 `192.168.31.0/24`，网关 `192.168.31.1`（脚本默认 SSID/PSK 见 `ml-wlan.sh`，需按自己网络修改后再部署） |
| 数据备份 | 刷机只动 boot 分区，不动 system/userdata，照片与应用数据保留；但**进 MIUI 或 recovery 时不要清缓存/恢复出厂**，否则 p24 上的 Linux 组件会被抹掉 |

## 2. 分区布局（关键，先理解再动手）

virgo eMMC 约 14.7GiB，本项目涉及：

- `p19` boot (16MiB) → 双系统：**前 512KiB = lk2nd，其后 = 主线 boot 镜像**
- `p20` recovery (16MiB) → **原厂 MIUI boot.img**（音量上+电源引导进 MIUI）
- `p24` cache (384MiB) → `/cache/ml-stage2.sh` 启动链中转（MIUI 清缓存会删，别清）
- `p25` userdata (≈13GiB) → `virgo-root.img` loop 镜像（10GiB），Alpine rootfs 与 Docker 数据都在此

> p1–p18 / p21–p23 是高通固件、modem、校准与 system 分区，**一律不动**。

## 3. 主机环境

- Linux x86_64（Ubuntu 22.04/24.04），USB 线直连手机并**直通给Linux VM**。
- 判断手机在宿主还是虚拟机：用 `lsusb` / `fastboot devices`，不要假设。VMware 抢占 USB 时宿主和 VM 会两头都看不到。
- 需要 root/sudo（fastboot、`mknod` 建 initramfs 设备节点）。
- 磁盘：路线 A 只需放 ≈50MB 镜像；路线 B 完整内核源码 + 构建树约需 20–30GB 可用空间。

## 4. SSH 凭据与管理通道

- 主线起来后 SSH：`root` / 密码 `virgo2026`（首次登录后立即改密）。
- 主通道：WiFi `192.168.31.128`（管理/下载/外网全走它）。
- ⚠️ USB **只充电、无 ECM 数据通道**：initramfs 阶段曾配 `usb0 192.168.127.2`，但进生产 rootfs 后
  gadget 未绑定、`usb0` 为 `NO-CARRIER/DOWN`，**不能当 WiFi 掉线时的兜底**。
- 兜底：WiFi 掉线优先物理重启（默认回主线、无风险）；物理串口 `/dev/ttyACM0` 通常静默（console 未绑），仅作最后手段。

## 5. 人工介入节点（提前知道什么时候要你动手）

刷机流程里有几处**必须真人操作**，脚本无法代劳：

1. **进 fastboot**：关机后「音量下 + 电源」，或 MIUI 下 `adb reboot bootloader`。
2. **进 MIUI 验证**：物理断电后「音量上 + 电源」（主线里没有 adbd/fastboot 协议，无法软重启进 bootloader）。
3. **WF 弱信号/玄学断连**：优先物理重启（默认回主线，无风险），不要在异常状态里连续试错。
4. **解锁 Bootloader**：需小米账号与手机屏幕确认，无法脚本化。

## 6. 动手前自检清单

- [ ] Bootloader 已解锁，`fastboot devices` 能看到 `d4a3338 fastboot`
- [ ] **已 dump 自己手机的**原厂 boot / recovery（本仓库的备份只对应项目那台机器，别直接用；方法见 `docs/07` 第 5 节）
- [ ] 已按 `releases/CHECKSUMS.md` 校验所用镜像
- [ ] 已读完 `docs/06-lessons.md` 的铁律
- [ ] 明确本次是真刷写还是 `fastboot boot` 临时启动（后者不改分区、最安全）
