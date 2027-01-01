# Marble 6.6 Porting

Redmi Note 12 Turbo / POCO F5（`marble`，SM7475）的 Linux **6.6.167 Rootless** 内核适配仓库。

[Rootless 构建](https://github.com/AetherPX/Marble-6.6-Porting/actions/workflows/build-marble-66.yml) · [构建与产物核对](docs/BUILD.zh.md) · [修复记录](docs/FIX-HISTORY.zh.md) · [许可与鸣谢](NOTICE.md)

[上游 62596ba](https://github.com/AMD178B/Marble-6.6-Porting/commit/62596ba605bd1820c5e182434e4790836978fdbb) 实测版本为 `6.6.167-android15-8-gb553174e14ae-4k`。版本号中的 `b553174e14ae` 取自[构建时生成的内核源码快照](ci/rootless_release.py) `b553174e14ae3f79ee3098bbad0e564736f18cb1`。

`main` 仅构建 Rootless，保留 IPv6 NAT（`CONFIG_IP6_NF_NAT=y`）。USB 短时重枚举和长时间混合负载下的内存变化仍在观察，MiWiLL 双 Wi-Fi 冗余待实测。

## 构建版本

| 版本 | 用途 | 构建产物名前缀 |
| --- | --- | --- |
| Rootless | 不集成 KernelSU，供 ROM 集成 | `marble66-167-` |

构建使用同一套设备补丁和本次运行生成的模块签名密钥。**请从同一次运行的同一个产物中取出 `Image`、`dtbo.img`、`vendor_dlkm` 和 `vendor_boot`。** 版本号相同不保证兼容。另提供[跨构建 KMI 静态检查](docs/KMI.zh.md)，按符号和接口判定，不绑定固定签名。Actions 提供 ROM 集成所需的文件，下载的产物不能直接卡刷。

产物按分区归类：`vendor_dlkm/lib/modules` 包含全部 441 个模块，`vendor_boot/lib/modules` 包含其中 86 个早期模块的同内容副本，不生成空 `vendor` 目录。

## 当前适配

- **显示与触控**　30 Hz 常显调光、自动亮度、双击唤醒、WB2 与 vblank 修正。配套 DTBO 保留 `36_02_0a` 面板尺寸修正和 9100 mV 马达配置。
- **调度与内存**　Clang ThinLTO、WALT core_ctl、基于每核快照的 MI_DCVS_ARBI、MGLRU 和以 LZ4 为主算法的 ZRAM。小米带宽仲裁接口缺失时，MEMLAT 沿用高通原生调频路径。回写与二次重压缩由 ROM 初始化。
- **充电与指纹**　关闭本机不支持的无线充电路径，恢复 `xiaomi-fingerprint` 的 `fingerdown` 事件接口。
- **冻结与网络**　Millet 使用 Netlink 31，保留 30 给 CESIUM。内建 Minet 和 MiWiLL，提供原版 `minetd` 需要的两组 Generic Netlink 接口。ROM 端配对要求和验证范围见[集成说明](docs/BUILD.zh.md#rom-配套)。

## 从哪里开始

- **生成内核**　进入 Actions，选择 **Marble 6.6 167 TEST ThinLTO**，在 `main` 上手动运行。
- **查看源码**　[源码锁定](config/upstream-lock.json)记录上游版本。[源码准备脚本](ci/marble-sources.sh)按顺序应用 [补丁](patches/)，并放入 [驱动](drivers/)、[公共头文件](include/)和[网络实现](net/)。
- **集成 ROM**　先看[模块布局](config/module-layout-reference.json)、[用户态兼容层](docs/USERSPACE-COMPAT.zh.md)和[需自行提供的厂商文件](docs/VENDOR-INPUTS.zh.md)。Recovery 与 ROM 由各自项目维护。

## 历史资料

复查 r31 Group E 请从 [6.6.144 快照](https://github.com/AMD178B/Marble-6.6-Porting/tree/a2ba55566123c334ef423b2eafcc8ab38b9bbe7c) 开始，配合[离线复现记录](docs/REPRODUCE.zh.md)和[实机对照](verification/)阅读。[早期试验补丁](history/patches/)仅供追溯。
