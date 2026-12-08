# 路线 B：下载源码自己编译

> 目标：从主线内核源码出发，产出与 `releases/` 等价的 boot 镜像与 DTB，再按路线 A 刷机。
> 前置：`docs/01-prerequisites.md`、`docs/02-tools.md`；约 20–30GB 磁盘、clang/LLVM 18、`dtc`、Python 3。

## 总览

编译链分 5 步：

```
源码(6.16.12) ──①──> 内核.config ──②──> zImage + appended DTB ──③──> 内核模块(.ko)
                                              │
                        ④ initramfs(cpio.gz) ─┤
                                              ▼
                            ⑤ 打包 boot.img（原厂 QCDT blob + 内核 + QCDT 表补丁）
```

## 1. 拉源码与工具链

```bash
mkdir -p ~/mainline-virgo && cd ~/mainline-virgo
git clone --depth 1 -b qcom-msm8974-6.16.y \
  https://github.com/msm8974-mainline/linux.git linux-6.16.12-msm8974
cd linux-6.16.12-msm8974
```

确认版本：`head Makefile` 应为 `VERSION = 6 / PATCHLEVEL = 16 / SUBLEVEL = 12`。

## 2. 配置内核

```bash
# 用主线 msm8974 基线配置（来自 pmaports），叠加 virgo 差异
cp ../config/kernel/config-msm8974.armv7 arch/arm/configs/postmarketos-qcom-msm8974_defconfig
make ARCH=arm LLVM=1 postmarketos-qcom-msm8974_defconfig

# 🔴 scripts/config 一次只处理一个符号，逐条执行，再 olddefconfig
scripts/config --file .config --enable PSTORE
scripts/config --file .config --disable PSTORE_COMPRESS     # 压缩会让 ram_console 乱码
scripts/config --file .config --enable ARM_APPENDED_DTB
# ... 其余 virgo 所需开关见 config/kernel/ 说明
make ARCH=arm LLVM=1 olddefconfig
```

> 关键点：
> - `CONFIG_BLK_DEV_RAM` 必须**关闭**，否则 initramfs 解包失败会被静默重定向到 ramdisk 导致 VFS panic。
> - `CONFIG_INITRAMFS_SOURCE` 指向本仓库生成的 cpio（见第 4 步），`/init` 编进 zImage，**没有独立 ramdisk 段**
>   （boot header 的 `ramdisk_size` 字段沿用原厂值 32768，但镜像里 QCDT blob 紧跟 kernel，并无 32KiB ramdisk 数据）。
> - USB gadget 函数符号在 6.16 无 `F_` 前缀；ramoops 压缩开关叫 `PSTORE_COMPRESS`。

## 3. 设备树（DTS → DTB）

virgo 的 DTS 在本仓库 `config/kernel/`：

```bash
# 以最终版为基础（就是把 appended DTB 反编译出来、含内存段/bootargs 的自足版本）
cp ../config/kernel/qcom-msm8974pro-xiaomi-virgo.dts /tmp/virgo_build.dts
dtc -I dts -O dtb -p 0x10000 -o /tmp/virgo_build.dtb /tmp/virgo_build.dts
```

> 若从零写 DTS：以 `qcom-msm8974pro-fairphone-fp2.dts` / `hammerhead.dts` 为模板。
> virgo 的 PMIC 是 **PMA8084(@0/@1) + PM8941(@2/@3)**（与 hammerhead 的 PM8841+PM8941 不同），
> WLED/LPG 要挂在 `&pma8084_1`，蓝牙 SMD 节点 `qcom,wcnss-bt`。本仓库的 DTS 已含这些修正。

## 4. 构建 initramfs

`build-inputs/boot-virgo-mainline.img` 用的是**内嵌 initramfs**：busybox + `/init` + 设备节点打成 cpio.gz，
由 `CONFIG_INITRAMFS_SOURCE` 链进 zImage。本仓库的 `scripts/build/build_all.py` 顶部注释记录了完整布局理由。
参考其 `initramfs_stage` 构造方式（busybox 1.36.1 静态 + 所需 applet 符号链接 + mknod console/null/zero/tty）。

## 5. 编译内核与模块

```bash
make ARCH=arm LLVM=1 -j$(nproc) zImage
make ARCH=arm LLVM=1 -j$(nproc) modules
# 模块安装到目标 rootfs 的 /lib/modules/6.16.12/kernel/，并 depmod -a 6.16.12
```

> 6.16 主线模块与运行内核 vermagic 必须逐字一致（本地编译的产物即一致）。
> Docker 的 NAT 依赖一批 netfilter 模块（nf_tables / nf_nat / iptable_nat / xt_MASQUERADE 等），
> 完整列表见 `config/device/virgo-boot.sh` 的 modprobe 段。

## 6. 打包 boot 镜像

```bash
# build_all.py 里路径指向 VM 家目录，按实际路径调整 HOME/K 常量
python3 scripts/build/build_all.py
# 产出 boot-virgo-mainline.img（原厂 QCDT blob 原样，dt_size=2512896）
```

要在 **lk2nd 下引导**，还需给 QCDT 表打补丁（让 lk2nd 的 CAF aboot 通过 device-tree 匹配）：

```bash
python3 scripts/build/ml_qcdt_patch.py \
  --in boot-virgo-mainline.img --out boot-virgo-mainline-qcdt.img
# 仅 86 字节变化，全在 QCDT 表项区；kernel/DTB 数据不动
```

校验：主用镜像 md5 应可复现为 `5e456811be7a5bad708a1cfac6e2636f`（与 `releases/CHECKSUMS.md` 一致即证明编译链一致）。

## 7. 构建 Alpine rootfs：先做种子（VM 侧）

`alpine-minirootfs` 只是**种子**——一个约 3 MB 的 Alpine 3.19.5 armhf 最小文件系统。
它在 **x86_64 主机/VM 上**用 `qemu-user-static` chroot 装好基础包、打成 `alpine-new.tar.gz`（约 9.7 MB）
后才传到设备；**设备侧从不直接下载这个种子包**。这一步对应实际的 11-11/11-12 流程。

```bash
# 7.1 下载种子（精确版本 3.19.5，非通配 3.19.x）
SEED=~/rootfs/alpine-minirootfs-3.19.5-armhf.tar.gz
wget -O "$SEED" https://dl-cdn.alpinelinux.org/alpine/v3.19/releases/armhf/alpine-minirootfs-3.19.5-armhf.tar.gz
md5sum "$SEED"                          # 记录校验值备查

# 7.2 解包到工作树（解包后约 6.5 MB）
TREE=~/rootfs/alpine
sudo mkdir -p "$TREE"
sudo tar xzf "$SEED" -C "$TREE"

# 7.3 qemu 静态 chroot 装基础包（装完约 21 MB）
sudo cp /usr/bin/qemu-arm-static "$TREE/usr/bin/"
sudo mount -t proc proc "$TREE/proc"
sudo mount --bind /dev "$TREE/dev"
sudo chroot "$TREE" /usr/bin/qemu-arm-static /sbin/apk update
sudo chroot "$TREE" /usr/bin/qemu-arm-static /sbin/apk add \
  openssh openssh-server wpa_supplicant iw dhcpcd
sudo chroot "$TREE" /usr/bin/qemu-arm-static /usr/bin/ssh-keygen -A   # 生成 host key

# 7.4 配 sshd 免密 + wpa_supplicant 模板，然后清理并打包
sudo rm -f "$TREE/usr/bin/qemu-arm-static"
sudo umount "$TREE/dev" "$TREE/proc" 2>/dev/null
sudo tar czf alpine-new.tar.gz -C "$TREE" .    # 约 9.7 MB
md5sum alpine-new.tar.gz
```

> 🔴 `sshd_config` 用 `PermitRootLogin prohibit-password` + `PubkeyAuthentication yes` +
> `PasswordAuthentication no`；host key 必须在 chroot 内用 `ssh-keygen -A` 生成，不能复制 x86 主机的 key。
> 这是**种子阶段**的最小配置，最终生产态的凭据/音频/充电以
> [`docs/08-rootfs-production.md`](08-rootfs-production.md) 为准。

把种子传到设备（主机起临时 HTTP，或 scp）：

```bash
# 主机侧：python3 -m http.server 8000 --bind <主机IP>
# 设备侧（RNDIS 或 USB 网口可达时）：
wget -q -O /linux.new.tar.gz http://<主机IP>:8000/alpine-new.tar.gz
md5sum /linux.new.tar.gz                 # 与主机侧逐字一致再用
# 解到 p24 /linux，initramfs stage2 据此切根；随后搬到 p25 loop 并在设备上在线增量
```

> 🔴 种子只装 4 个基础包，离生产态很远。装到 39 个 world 包、放 virgo 脚本、
> 配蓝牙/PulseAudio/充电/Docker 的**完整增量步骤**见
> [`docs/08-rootfs-production.md`](08-rootfs-production.md)（含设备实测包清单、脚本 md5、启动链）。
> rootfs 没有可直接下载的二进制成品——它是在设备上在线长出来的，每台机器的凭据/容器数据不同。

## 8. 蓝牙模块补丁（可选）

```bash
python3 scripts/build/bt_nop_patch.py   # 从 btqcomsmd-orig.ko 生成 btqcomsmd-nop.ko
# 仅 2 处字节改动：bl _set_bit → NOP + 重定位 R_ARM_CALL → R_ARM_NONE
# 产出 md5 应为 fc24489d6437e78abf11f0c3b995ea0a
```

## 9. 汇合

产出 `boot-virgo-mainline-qcdt.img` 后，回到 [`docs/03-flash-prebuilt.md`](03-flash-prebuilt.md)
按路线 A 的第 1 步起继续（构造 p19 → 刷机 → 验收）。
