# build-inputs —— 构建/拼接原料（非最终刷机镜像）

本目录存放**自行编译或重新拼接 boot 时才需要**的中间产物。`releases/` 顶层只放最终可直接刷写/部署的产物；本目录里的文件**不要直接 `fastboot flash` 到 p19**，它们只是原料或对照物。

| 文件 | 大小 | md5 | 用途 |
|---|---|---|---|
| `lk2nd-msm8974.img` | 329744 B | `a5e5bf462785a0a8dc769555e75a7984` | lk2nd 第一阶段引导，拼 p19 组合镜像的前 512KiB 段 |
| `boot-virgo-mainline-qcdt.img` | 10246144 B | `5e456811be7a5bad708a1cfac6e2636f` | 主线 6.16.12 内核 + 原厂 QCDT blob，p19 组合镜像的主线段 |
| `boot-virgo-mainline.img` | — | `b2783fa689cc09cc2ea549ac404c039f` | 无 QCDT 补丁版，仅用于 `fastboot boot` 临时验证内核 |
| `virgo-appended.dtb` | 111301 B | `d2bea01b964214fc97da7ae74695e2c1` | 从主线镜像提取的 appended DTB（在 zImage 内相对偏移 7619072 / 文件偏移 7621120），供重新打包内核对照 |
| `btqcomsmd-orig.ko` | 334 KiB | `317a9031278d04c970a47eb702db7c25` | 蓝牙模块原版，用于重做 5 字节 NOP 补丁的对照 |

## 重新拼 p19 双系统镜像

```bash
python3 scripts/flash/make_p19_dual.py \
  --lk2nd build-inputs/lk2nd-msm8974.img \
  --boot  build-inputs/boot-virgo-mainline-qcdt.img \
  --out   p19-dual.img
# 输出 md5 必须 = 5bc847346c8f0f7363caab560ad14908
```

正常刷机**无需**这一步——`releases/p19-dual.img` 已拼好成品。只有当你按路线 B 自行编译出新的 boot 时，才需要本目录的原料重新拼接。
