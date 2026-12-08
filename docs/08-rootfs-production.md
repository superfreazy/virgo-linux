# 在设备上把 Alpine 种子增量长成生产态 rootfs

> 适用场景：`docs/04` 第 7 步在 VM 侧把 Alpine minirootfs 种子加工成 `alpine-new.tar.gz`、传到设备解出最小系统后，
> 用本文把它增量长成生产态（或你只想在一台已跑主线的 virgo 上补齐用户态）。
> 种子（`alpine-minirootfs-3.19.5-armhf.tar.gz`，约 3 MB）只装 4 个基础包；本文装到 39 个 world 包。
> 本项目**不提供** rootfs 二进制成品：生产 rootfs 是在设备的 loop 镜像上在线增量装出来的，
> 内含每台机器的 SSH host key、密码、WiFi 凭据与容器数据，不适合作为公开镜像分发。按本文步骤即可得到等价系统。

## 0. 前提与路径约定

| 项 | 值 |
|---|---|
| 基线系统 | Alpine **3.19.5** armhf（`alpine-minirootfs-3.19.5-armhf.tar.gz`） |
| rootfs 落点 | p25 分区上的 10GiB loop 镜像 `/mnt/p25/virgo-root.img`，挂载于 `/mnt/rootfs` |
| 启动链 | `/init` → `/cache/ml-stage2.sh` → 挂 loop → `chroot /mnt/rootfs` 起用户态 |
| 内核模块 | `/lib/modules/6.16.12/kernel/`（路线 B 第 5 步 `make modules` 产物），`depmod -a 6.16.12` |
| 已装包数 | `/etc/apk/world` 39 项，`/lib/apk/db/installed` 146 条（含依赖） |

以下命令均在 **chroot 进 rootfs 后**执行（或 `apk --root /mnt/rootfs ...`）。

## 0.1 rootfs 到底在哪、为什么看不到它

初次接触本项目的人常问：仓库里没有 rootfs 文件，设备上 `ls /mnt/p25/virgo-root.img`
也报 `No such file or directory`，那 rootfs 在哪里？

- **它不是独立分区，也不是本仓库的二进制**，而是 p25（MIUI 的 /data）分区上的**一个文件**：
  `/mnt/p25/virgo-root.img`（ext4 稀疏文件，标称 10GiB，实占约 3.4G）。启动后 `losetup -a`
  可见 `/dev/loop0: 0 /mnt/p25/virgo-root.img`。
- **启动链不靠内核 `root=` 参数**：cmdline 是 `rdinit=/init`，内核先进 initramfs，
  `/init` 再调 p24 上的 `/cache/ml-stage2.sh`，由它把上述文件挂成 `/dev/loop0` 并 chroot 进去，
  用户态（sshd / WiFi / Docker / 蓝牙）才启动。
- **为什么那个路径"消失"**：`/mnt/p25` 是 initramfs 阶段的挂载点；chroot 进 rootfs 后，
  当前根里已经没有这个目录，文件本体仍在 p25 上、且被 loop0 独占（此时再挂 p25 会失败）。
- **怎么确认 rootfs 在线**：`mount | grep loop0`（应见 `/dev/loop0 on /`）、`losetup -a`、
  `df -h /`（9.8G 总量 / 约 3.4G 已用）。要取文件本体，需在 MIUI 下或 initramfs 应急 shell
  里挂载 p25 后复制。此路径属于构建期视角，运行期不适用。
- **本仓库为何不放二进制**：生产 rootfs 是在设备上逐包 `apk add`、逐次写脚本增量长出来的活系统，
  每台机器的 SSH host key、密码、WiFi 与容器数据都不同，不适合作为公开镜像分发；用本文步骤
  即可得到等价系统。

## 1. 装用户态包

一次性装齐（Nginx 等可选服务按需再加）：

```bash
apk update
apk add \
  alpine-baselayout alpine-keys apk-tools busybox ca-certificates tzdata libc-utils e2fsprogs \
  openssh openssh-server \
  wpa_supplicant iw dhcpcd \
  dbus bluez bluez-deprecated bluez-btmgmt bluez-btmon bluez-alsa \
  alsa-utils alsa-plugins-pulse \
  pulseaudio pulseaudio-alsa pulseaudio-bluez pulseaudio-utils mpg123 \
  docker docker-cli docker-cli-buildx docker-cli-compose docker-engine containerd runc tini-static \
  iptables libmnl libnftnl libxtables libseccomp
```

> 说明：`/etc/apk/world` 里带 `>Q…=` 后缀的行是 apk 的版本锁，正常 `apk add` 会自动生成，无需手写。
> Docker 用 Alpine 3.19 仓库的 armhf 包；bridge/NAT 依赖的内核模块见第 4 步，缺模块时容器能起但无网络。

## 2. 放入 virgo 脚本

把 `config/device/` 下的最终脚本原样放到 `/usr/local/sbin/`，**保持可执行位**：

```bash
install -m 755 config/device/virgo-boot.sh       /mnt/rootfs/usr/local/sbin/
install -m 755 config/device/ml-wlan.sh          /mnt/rootfs/usr/local/sbin/
install -m 755 config/device/virgo-bl.sh         /mnt/rootfs/usr/local/sbin/
install -m 755 config/device/virgo-charge.sh     /mnt/rootfs/usr/local/sbin/
install -m 755 config/device/virgo-pulseaudio.sh /mnt/rootfs/usr/local/sbin/
install -m 755 config/device/virgo-wifi-keeper.sh /mnt/rootfs/usr/local/sbin/
```

安装后核对 md5（务必与 `releases/CHECKSUMS.md` 一致，避免放到 legacy 里的废弃版）：

```
baba0a5c4063b7e271877e4a0ed94f39  ml-wlan.sh
d35381dd34bb8ea84573ce803899c098  virgo-boot.sh
0e092e7a122cdeca1cf14021a79f8294  virgo-charge.sh
f1acd93971e0329f800de10a0ced5966  virgo-pulseaudio.sh
7436ab334dfa791c0d9479e3d52e78fc  virgo-bl.sh
f45e3f7b0ca5c03c731a2e92613d7a81  virgo-wifi-keeper.sh
```

**启动顺序**（不要改调用关系）：

```
initramfs /init
  └─ /cache/ml-stage2.sh ── 挂 loop /mnt/rootfs ── chroot
       └─ ml-wlan.sh (配 WiFi + 默认路由)
            ├─(后台) virgo-boot.sh     → modprobe → virgo-bl.sh → virgo-charge.sh → dockerd → 蓝牙栈
            └─(后台) virgo-pulseaudio.sh → 有界等 dbus/bluetoothd → 起 PulseAudio(system)
```

> 🔴 关键：`ml-wlan.sh` 第 16/17 行是唯一自启入口；蓝牙模块补丁 `btqcomsmd-nop.ko` 必须替换
> `/lib/modules/6.16.12/kernel/` 里的原版并 `depmod -a`，否则 hci0 起不来（详见 `docs/06-lessons.md`）。
> 不要在 `virgo-boot.sh` 里加阻塞等待循环——历史上加在其中的进程多次导致开机卡死。

## 3. 配置 A2DP 音频（PulseAudio 方案）

蓝牙音箱输出走 PulseAudio system 模式，**关键是把 AVRCP 绝对音量关掉**——否则音箱端音量同步会把输出拉到静音。

```bash
install -m 644 config/device/pa-bt.pa    /mnt/rootfs/etc/pa-bt.pa
install -m 644 config/device/asound.conf /mnt/rootfs/etc/asound.conf
```

`pa-bt.pa` 核心两行：

```
load-module module-bluetooth-discover avrcp_absolute_volume=false
load-module module-bluez5-discover avrcp_absolute_volume=false
```

播放：

```bash
bluetoothctl connect <音箱MAC>            # 先 trust + pair
paplay -d bluez_sink.<MAC>.a2dp_sink test.wav
```

> `asound.conf` 仍保留 bluealsa 段供 `aplay -D bluealsa` 直连备用，但**自启与默认输出是 PulseAudio**。
> bluealsa 自启脚本已废弃（见 `legacy/`），不要再启用。

## 4. 充电与电量策略

`virgo-charge.sh` 是充电闸门和状态灯的**唯一 owner**，`virgo-boot.sh` 每机只拉起一次。策略：

- 电量 ≤ 85%：必须充电（不看温度）
- 电量 ≥ 95%：停充（通过 `smbb-bif/charge_behaviour=inhibit-charge`）
- 85–95%：保持原状态（滞回）
- LED：<20% 红 / 20–80% 黄 / >80% 绿，常亮呼吸

> 🔴 电量只信只读 BMS `smbb-bif/capacity`；`battery/capacity` 是可写的 fake 值，不能作为判据。
> 停充真伪用 `/proc/interrupts` 的 `chg-*` 计数 + `voltage_now==voltage_ocv` 验证。详见 `docs/06-lessons.md`。

## 5. 部署后验收

```bash
apk info | wc -l                       # ≈146（含依赖）
ls /lib/modules/6.16.12/kernel | wc -l # 模块目录齐全
docker info --format '{{.ServerVersion}}'   # 25.0.5
hciconfig hci0                         # UP RUNNING
pidof pulseaudio bluetoothd dbus-daemon # 三个都在
ping -c3 223.5.5.5                     # 容器与宿主均通
```

任一项不符，对照 `docs/05-verify.md` 逐项排查。
