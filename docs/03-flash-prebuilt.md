# 路线 A：用预编译产物快速刷机

> 目标：用 GitHub Releases 提供的已验证产物，把 virgo 刷成"默认进主线 Linux、音量上+电源进 MIUI"的双系统。
> **刷机动作本身只写 p19 / p20 两个 16MiB 分区**，不动 system/userdata，照片与应用数据保留；
> rootfs 是在 p25 上另加一个 loop 文件（不清除 MIUI 数据），且须在刷 boot **之前**准备好（见下方前提）。
> 前提：Bootloader 已解锁；已读完 `docs/01-prerequisites.md` 与 `docs/06-lessons.md`。
>
> 🔴 **动手前第一件事**：从**你自己手机的 MIUI 状态**下 dump 一份 p19/p20 原厂镜像备份（命令见
> [`docs/07-partition-map.md`](07-partition-map.md) 第 5 节）。原厂 boot/recovery 是设备相关的，
> 本仓库的备份只对应项目那台机器——**别拿别人的后悔药救自己的机器**。
>
> 🔴 **本路线的前提：目标机 p25 上必须已有一份可用的 Alpine rootfs**
> （`/mnt/p25/virgo-root.img` loop）。boot 镜像**不含** rootfs，它只负责起内核 + initramfs，
> 真正的用户态由 `/cache/ml-stage2.sh` 从 p25 loop 挂载。
> - 若你的机器**之前已部署过主线**（p25 已有该 loop 文件）：本路线可直接用，刷完 boot 即进系统。
> - 若是**全新 MIUI 机器**（p25 只有 MIUI 数据）：刷完 p19 只会落到 initramfs 应急 shell
>   （ACM + telnet），**没有 SSH、没有 Alpine 用户态**，第 4 步验证必然失败。
>   这种情形须先按 [`docs/04`](04-build-from-source.md) 第 7 步 + [`docs/08`](08-rootfs-production.md)
>   在设备上建好 rootfs，再走本路线。rootfs 不在 `releases/`，见 [`docs/08`](08-rootfs-production.md) 第 0.1 节。

## 0. 下载与校验（不能跳）

镜像不进 Git 仓库，作为 GitHub Releases 资产分发。先下载到对应目录：

```bash
REPO=/path/to/virgo-linux
cd "$REPO"
BASE=https://github.com/superfreazy/virgo-linux/releases/download/v1.0.0
curl -fL -o releases/p19-dual.img     $BASE/p19-dual.img
curl -fL -o releases/virgo_boot.img   $BASE/virgo_boot.img
curl -fL -o releases/btqcomsmd-nop.ko $BASE/btqcomsmd-nop.ko
```

校验（不通过不要刷，完整清单见 `releases/CHECKSUMS.md`）：

```bash
md5sum -c <<'EOF'
5bc847346c8f0f7363caab560ad14908  releases/p19-dual.img
890f3785ca45d8116792bcf94e8a5640  releases/virgo_boot.img
fc24489d6437e78abf11f0c3b995ea0a  releases/btqcomsmd-nop.ko
EOF
```

## 1. 双系统镜像 p19（已拼好成品）

p19 = **lk2nd（前 512KiB，补足）** + **主线 qcdt boot 镜像**。Release 提供拼好的成品
`releases/p19-dual.img`（md5 `5bc84734…`，第 0 步已下载），**直接用即可，无需自己生成**。

若你按路线 B 自行编译出了新的 boot、需要重新拼，可用仓库脚本：

```bash
python3 scripts/flash/make_p19_dual.py \
  --lk2nd build-inputs/lk2nd-msm8974.img \
  --boot  build-inputs/boot-virgo-mainline-qcdt.img \
  --out   /tmp/p19-dual.img
```

脚本会把 lk2nd 补齐到 512KiB（329744 → 524288 字节，零填充），再拼上主线镜像，
并校验两个 512 字节边界都是 `ANDROID!` magic。原料在 `build-inputs/`，见其 README。

## 2. 进入原厂 fastboot

📌 **人工节点 ①**：手机关机后按「音量下 + 电源」进入 fastboot；或在 MIUI 里 `adb reboot bootloader`。

```bash
fastboot devices                  # 应见 d4a3338 fastboot
fastboot getvar product           # 必须是 MSM8974（原厂 LK），不是 lk2nd
```

> 🔴 **关键**：必须在**原厂 fastboot** 环境刷 p19。lk2nd 环境会把 boot 分区前 512KiB 重映射，
> 在 lk2nd 里 `fastboot flash boot` 写到的是物理 +512KiB，覆盖不到 lk2nd 本体。

## 3. 刷写 p19 / p20

```bash
# p19 = lk2nd + 主线 Linux（成品，已拼好）
fastboot flash boot releases/p19-dual.img
# p20(recovery) = 原厂 MIUI boot.img（音量上+电源进 MIUI 用）
fastboot flash recovery releases/virgo_boot.img
fastboot reboot
```

> 🔴 `fastboot flash` 与 `fastboot boot` **绝不在同一 USB 会话连续执行**。

## 4. 验证默认进主线 Linux

📌 **人工节点 ②**：`fastboot reboot` 后不按键，正常开机。等待约 60–120 秒。

```bash
ping -c3 192.168.31.128
ssh root@192.168.31.128 'uname -r; uptime'    # 应见 6.16.12
```

**唯一成功判据** = `uname -r` 返回 `6.16.12` + SSH 通。USB 枚举、`Sending OKAY`、返回码 0 都不算。

## 5. 验证 MIUI 分支（双系统另一半）

📌 **人工节点 ③**：物理断电后按「音量上 + 电源」。

```bash
adb devices                       # d4a3338 device
adb shell getprop sys.boot_completed   # 1
adb shell getprop ro.build.version.release  # 6.0.1
adb shell uname -r                # 3.4.0-gf4b741d（原厂内核）
```

> 主线里没有 adbd / fastboot 协议，**无法从主线软重启进 bootloader**，必须物理按键。

## 6. 刷机后的一次性配置

1. **改 WiFi**：编辑 `config/device/ml-wlan.sh` 里的 SSID/PSK/IP，部署到设备 `/usr/local/sbin/`（见 `docs/05-verify.md`）。
2. **rootfs（若还没有）**：全新机器须先按 [`docs/04`](04-build-from-source.md) 第 7 步 + [`docs/08`](08-rootfs-production.md)
   在 p25 上建好 Alpine rootfs——这是刷本路线 boot 能进系统的前提，不是可选项。
   若已部署过主线则跳过；已有 rootfs 后，`apk add` 装 docker / bluez / pulseaudio 等见 `docs/02-tools.md` 与 `docs/08`。
3. **蓝牙模块**：把 `releases/btqcomsmd-nop.ko` 放到 `/lib/modules/6.16.12/kernel/drivers/bluetooth/`，
   并确认 `virgo-boot.sh` 中的加载段已生效。
4. **首次 SSH 登录后修改默认密码**。

## 7. 回退到纯原厂

在原厂 fastboot 下（若当前在 lk2nd 环境，见下方注意）：

```bash
fastboot flash boot releases/virgo_boot.img
fastboot flash recovery releases/stock-recovery-virgo.img
fastboot reboot
```

> ⚠️ 若已在 lk2nd 环境：lk2nd 把 boot 前 512KiB 拆成虚拟 `lk2nd` 分区，`fastboot flash boot`
> 写的是物理 +512KiB。彻底回退需两段刷：`scripts/flash/restore_stock.sh` 会处理
> （把原厂 boot 拆成前 512KiB + 其余，分别刷到 `lk2nd` 与 `boot` 虚拟分区），重组 md5 应为 `890f3785…`。
