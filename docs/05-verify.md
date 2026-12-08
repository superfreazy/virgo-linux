# 验证与验收

> 判据原则：**只看设备侧终态证据**。编译过、`Sending OKAY`、返回码 0、枚举到 USB、回读 MATCH 都只是过程信号，不算成功。

## 1. 开机验收（唯一判据组合）

```bash
ssh root@192.168.31.128 '
  uname -r                       # 6.16.12
  uptime                         # 秒级递增，说明真起来了
  ip route | grep default        # default via 192.168.31.1 dev wlan0
  ps | grep -E "[d]ockerd|[b]luetoothd|[w]pa_supplicant" | wc -l
'
```

成功判据 = 四项同时满足：`6.16.12` + uptime 正常 + WiFi 默认路由在 + 关键守护进程在跑。

## 2. 双系统两路都验

```bash
# 路径 A：真重启默认进主线（真重启 = echo b > /proc/sysrq-trigger，busybox reboot 是 NO-OP）
ssh root@192.168.31.128 'sync; echo b > /proc/sysrq-trigger'
# 等待约 60s 后重新 SSH，uname 仍为 6.16.12

# 路径 B：物理断电 → 音量上+电源 → 进 MIUI
# 宿主/VM 上：adb devices = d4a3338；getprop sys.boot_completed=1
```

## 3. 功能逐项验收

| 功能 | 命令 / 判据 |
|---|---|
| 息屏 | `cat /sys/class/backlight/backlight/brightness` = 0，`bl_power` = 4；肉眼确认屏幕黑 |
| 呼吸灯 | `cat /sys/class/leds/rgb:status/multi_intensity` 按电量变色（红低/黄中/绿高） |
| 充电保护 | `smbb-bif` 读容量（**不要写 `battery/capacity`**，会锁 fake_soc）；≥95% `charge_behaviour=inhibit-charge` |
| Docker | `docker ps` 容器 Up；`docker run --rm busybox ping -c1 223.5.5.5` 0% loss（bridge+NAT） |
| Portainer | 浏览器 `http://192.168.31.128:9000` 返回 200 |
| 蓝牙栈 | `hciconfig hci0` = `UP RUNNING`；`bluetoothctl show` Powered yes |
| A2DP 播放 | `bluetoothctl connect <音箱MAC>` → D-Bus `Connected/ServicesResolved=true` → `paplay -s unix:/run/pulse/native <wav>` → **用户听到声音**（唯一判据） |
| WiFi 自愈 | 断网后 `virgo-wifi-keeper.sh` 在约 70 秒内 `wpa_cli reconnect` 恢复 |

## 4. SSH 凭据

- 用户 `root`，密码 `virgo2026`。首次登录后**立即修改**。
- 设备脚本 `ml-wlan.sh` 里含示例 WiFi 的 SSID/PSK（CMCC_A329），部署到你自己的网络时**必须替换**：
  用 `wpa_passphrase '<你的SSID>' '<你的密码>'` 生成 PSK，替换脚本里的 `ssid=` 与 `psk=` 行。
- 主线 sshd 授权公钥读 `/etc/ssh/wb_keys`（**不是** `/root/.ssh/authorized_keys`）；改后者无效。

## 5. 常见"假成功"陷阱

- `aplay`/`paplay` 返回 0 ≠ 有声：数据可能只进了本地缓冲，必须对端真的出声。
- `fastboot boot ... OKAY` ≠ 进了系统：可能启动失败后看门狗回退，必须 `uname -r` 确认。
- `ping` 通 ≠ WiFi 稳定：wcn36xx 有周期性断连，要看 dmesg 关联历史 + 长 ping。
- 枚举到 USB gadget ≠ 内核跑起来：可能只是 bootloader 残帧，必须 SSH + `uname -r`。
