# 零之轨迹：改 · AYN Thor

[English](README.en.md) · [下屏攻略分支](https://github.com/chenluermax/zero-kai-thor/tree/feature/thor-guide/ns/android/guide) · [来源与范围](THIRD_PARTY_NOTICES.md)

**私人源码审阅版**。针对亚洲中文版 1.0.1 的 Android 宿主补丁和 AYN Thor 双屏阅读器。
Android host patches and an optional offline second-screen guide reader for *Trails from Zero: Kai* on AYN Thor.

仓库不提供游戏本体、APK、密钥、固件、驱动库、商业字体、游戏图标或攻略图文。它能独立验证补丁、复现修改后的宿主源码，**不是下载即玩的移植包**。

## 两个分支

| 分支 | 内容 |
| --- | --- |
| [`main`](https://github.com/chenluermax/zero-kai-thor/tree/main) | 冻结的 Movie 主屏版本：Vulkan 绘制和纹理修订、掌机与底座显示、应用内驱动选择、AAudio、影片取帧、手柄与宿主菜单。 |
| [`feature/thor-guide`](https://github.com/chenluermax/zero-kai-thor/tree/feature/thor-guide) | 在相同宿主上加入 run-03 下屏攻略。按章、天、小节和配图跳转，16–30 sp 字号，缩放、平移、续读。原机用户已确认下屏能点开；不读取游戏进度。 |

## 快速核对

在仓库根目录用 Python 3.12 运行，不需要手机、游戏或网络：

```sh
python3 -IB tools/check.py
```

检查 36 个冻结宿主模块的 SHA-256、Python 语法，以及 6 项合成归档测试。归档测试只使用内存夹具，不代表签名通过。

要查看下屏版本：

```sh
git switch feature/thor-guide
python3 -IB tools/check.py
```

该分支另需 Pillow 和 JDK 17。详见[阅读器说明](https://github.com/chenluermax/zero-kai-thor/blob/feature/thor-guide/ns/android/guide/README.md)。

## 复现宿主源码

以自行准备的 [nx2android 固定版本](https://github.com/shirai91/nx2android/tree/edb8b502185bb4a67af652296adb93d1d669654f) 为源。指向包含 `nxnative/` 的根目录，保留原始 LF 换行。只需要源代码，不运行上游安装程序。

```sh
UPSTREAM=/path/to/nx2android
python3 -IB tools/replay_host.py "$UPSTREAM"
python3 -IB tools/replay_host.py "$UPSTREAM" --output ../thor-host-overlay
```

第一条命令在内存中核对 [20 个文件的前后摘要](host-lock.json)。第二条只将这 20 个改过的文件写入两棵源码树之外的**新目录**，保留路径，不覆盖原件。它不编译或签装 APK。真实应用组装仍依赖未入库的个人输入与授权材料。

需要更深入的回归时，在 Linux 上准备 Clang 18、GCC/G++、Vulkan 开发头及 ASan/UBSan 运行库：

```sh
python3 -IB tools/test_host.py "$UPSTREAM"
```

按补丁顺序重建临时源码，运行 34 套测试。部分测试编译并执行本仓库的合成 C/C++ 夹具，请仅使用可信的源树。原机日志断言及依赖私有生成头的整库验证不在此套件中。

## 目录与已知限制

- [宿主补丁](ns/android/boot101)：逐层检查输入，覆盖显示、菜单、输入、音频与影片。不要直接对整个目录运行测试发现；各测试有不同的前置源码阶段。
- [组装策略](ns/android/boot101_package)和[结构检查](ns/qa)：保留归档格式、资源和清单约束，不携带私有证书指纹或现场签装工具。
- 实机基线为原 Thor，不代表全骁龙或全部 Android 设备。标题 LOAD 缩略图仍可能缺失，长 OP 帧时未完全解决；下屏完整生命周期和性能尚未逐项验收。
- 游戏、攻略与第三方库权利各自独立。仅使用有权使用的材料。未包含解密、下载游戏或提取密钥的操作流程。
