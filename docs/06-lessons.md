# 经验教训与踩坑总结

> 只列**最终结论与操作规则**，不复述调试经过。每条都是在本机真实踩过、造成过重复劳动或变砖风险的坑。

## 一、刷机与引导铁律（最高优先级）

1. **判据只看终态**：`uname -r`、SSH 通、服务 active、蓝牙有声。进度条、`Sending OKAY`、返回码 0、`Booting OKAY`、枚举到 USB 全是过程信号，不算成功。
2. **`fastboot flash` 与 `fastboot boot` 绝不在同一 USB 会话连续执行**。
3. **lk2nd 会重映射 boot 前 512KiB**：lk2nd 环境下 `fastboot flash boot` 写到物理 +512KiB，覆盖不到 lk2nd 本体。刷 p19 必须在**原厂 fastboot** 做；回退需拆成两段分别刷 `lk2nd` 与 `boot` 虚拟分区。
4. **lk2nd 引导不了原厂 QCDT patched kernel**："lk2nd 默认引导 MIUI"是死路；正确双系统是 p19=lk2nd+主线、p20=原厂 MIUI boot，进 MIUI 走原厂 aboot 的 recovery 分支。
5. **主线 boot 镜像必须带 QCDT blob（dt_size>0）**：`dt_size=0` 会让 LK 停在 fastboot 页。`boot-virgo-mainline-qcdt.img` 已把 QCDT 表项打补丁，供 lk2nd 过 device-tree 匹配门。
6. **默认启动 = 主线 Linux**：真重启（`echo b > /proc/sysrq-trigger`）回主线，不会掉回 MIUI；进 MIUI 必须物理「音量上+电源」。`busybox reboot` 是 NO-OP。

## 二、工具链与编译

- **编译器版本必须匹配内核年代**：主线 6.16 用 clang/LLVM 18（`LLVM=1`）；gcc 10.5 编 3.4 会"启动即死、零输出"；3.4 只能用 gcc 6.4。
- **修改".config"用 `scripts/config` 一次一个符号**：`--enable A B C` 只有 A 生效，其余静默丢弃。
- 6.16 里压缩开关是 `PSTORE_COMPRESS`（不是 PSTORE_DEFLATE_COMPRESS）；USB gadget 符号无 `F_` 前缀。
- `CONFIG_BLK_DEV_RAM` 关闭 + initramfs 内嵌进 zImage：否则解包失败被静默重定向，VFS panic。
- **确认改的是实际生效的素材**：曾误用源码树裁剪版 DTS（112 节点）导致启动挂，真正在用的是 465 节点的完整反编译版；改前用 md5/大小/字段对照。
- 追加 DTB 必须自带真实内存段、bootargs、initrd 位置（ramdisk_addr 挪到 `0x4000000`，避开解压后内核末尾）。

## 三、启动脚本与系统改造（7×24 高危区）

- **`virgo-boot.sh` 是冻结区**：曾在其中加等待循环导致开机卡死、网络全断、需物理救援。新服务一律独立脚本 + `ml-wlan.sh` 加一行后台调用，绝不塞进这个脚本。
- **开机触发行禁用 `setsid` / 依赖 PATH**：initramfs 的 PATH 只有 `/bin:/sbin`，`setsid` 在 `/usr/bin` 会被静默吞掉。用 `/bin/sh 绝对路径`。脚本内部自含完整 PATH。
- **远程写文件铁律**：SFTP `open(path,'wb')` 直写目标 → 立刻读回校验字节数/md5 → `sync`。
  🔴 禁用 `base64 -d/printf > 目标` + `mv -f` 原子替换：`sh -n` 对空文件也返回 0，曾把好脚本写成 0 字节导致 SSH 断、物理救援。
- 改启动脚本前先备份 + 读回 md5；一次失败立即回退，禁止当天连续 v1→v2→v3 迭代。

## 四、密码 / SSH / 网络

- WiFi 静态 IP 必须在 `wpa_state=COMPLETED` **之前**设置：关联可能长时间 SCANNING，IP 依赖关联会导致 SSH 掉线。
- `wcn36xx` BMPS 省电 bug → 周期性关联超时；`iw dev wlan0 set power_save off`（路径 `/usr/sbin/iw`，写错路径会被 `2>/dev/null` 静默吞掉）。
- `/etc/network/if-up.d/` 钩子不触发：`ml-wlan.sh` 用 `ifconfig` 不是 `ifup`。
- 本机 IP 可能不在 `192.168.31.x` 段，ping 不通不能当 WiFi 断的证据；要在设备侧看 `wpa_cli status`。
- "设备失联" ≠ "设备死机"：优先物理重启（默认回主线、无风险）；**USB 只充电、无 ECM 数据通道**，别指望 `usb0` 兜底（生产系统里 state DOWN）。
- sshd 授权公钥读 `/etc/ssh/wb_keys`，不是 `/root/.ssh/authorized_keys`。
- `pkill -f '关键字'` 写在 SSH 命令行会匹配自己的 shell 自杀 → 用 `[k]eyword` 技巧或独立脚本文件。

## 五、蓝牙 / 音频

- **蓝牙栈**：原版 `btqcomsmd.ko` 设了 `HCI_QUIRK_USE_BDADDR_PROPERTY` 但 DTB 无 `local-bd-address`，hci0 无法 `up`。最稳解法是**原版 ko 上 NOP 掉那一条 set_bit + 对应重定位**（`btqcomsmd-nop.ko`，仅 5 字节）；加载顺序 `modprobe btqca` → insmod nop ko → `hciconfig hci0 up`。
- **A2DP 无声的真正根因 = AVRCP 绝对音量同步**：PulseAudio 的 `module-bluetooth-discover` / `bluez5-discover` 必须加 `avrcp_absolute_volume=false`，否则数据在空中传输、对端 ACK、但输出被压到无效电平。bluealsa 也有同样的 AVRCP 同步问题，**已废弃**。
- PA 必须用 `--system` 且 **root 直接启动**（`su` 启动会被拒）；重启 PA 后必须 `disconnect`→`connect` 重连才能重建 transport。
- **有声的唯一判据**：D-Bus `Connected/ServicesResolved=true` + 用户听到声音；`aplay/paplay RC=0` 只证明数据进了本地缓冲。
- 7×24 设备上 `btmon` 持续抓包 / `scan on` 持续扫描会挤占与 WiFi 共用的 WCN3680 2.4GHz 射频，放大 WiFi 断连；有界使用，用完即 kill。

## 六、电量 / 充电

- **不要写 `battery/capacity`**：任何写入都会把 `fake_battery_soc` 锁成假值直到重启。主线里容量应以只读库仑计为准。
- 电压不要参与灯色/停充决策：老电池内阻大，端电压在充电瞬间被抬到 4.4V 造成"假满电"，OCV 曲线在这块电池上偏差可达 15 个百分点。
- 主线 6.16 用 `smbb-bif/capacity` + `charge_behaviour`（`inhibit-charge` 停充）+ `charge_control_end_threshold=95`；软件心跳容易 miss EoC，硬件 CV 限压是最后的兜底。

## 七、判断纪律（贯穿所有操作）

- **先拿日志再改东西**；一次只改日志指出的那一个点，禁止无日志试错。
- **动手前先定终态验收标准 + 止损条件**，一次验证失败即停并报告；技术可行 ≠ 值得现在做。
- 在 7×24 系统上做内核级改动，先告知风险与回退路径并取得同意，禁止留半死状态。
- 玄学状态（WiFi 失联 / SSH 断 / 状态机卡死）优先物理重启验证（默认回主线、无风险），别在异常里连续试错。
- 抓包、扫描等"观测"是有代价的，先想清楚会不会干扰被测系统的其它链路。
