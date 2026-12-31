# 零之轨迹：改 · AYN Thor

[English](README.en.md) · [下屏阅读器使用说明](https://github.com/chenluermax/zero-kai-droid/blob/feature/thor-guide/ns/android/guide/README.md) · [第三方声明](THIRD_PARTY_NOTICES.md)

本项目为 AYN Thor 提供《零之轨迹：改》亚洲中文版 1.0.1 的 **Android 原生兼容层补丁**，以及可选的 **下屏离线攻略阅读器**。游戏在上屏运行，手柄控制游戏；下屏用手指查攻略、看地图，阅读位置与游戏存档相互独立。

这是非官方源码项目。你可以在电脑上验证补丁、生成修改后的宿主源文件或编译阅读器。**仓库不提供游戏或可安装的 APK。**

## 选择分支

| 分支 | 功能 | 离线检查环境 |
| --- | --- | --- |
| [`main`](https://github.com/chenluermax/zero-kai-droid/tree/main) | Vulkan 绘制与纹理、掌机和底座显示、应用内驱动选择、AAudio 音频、影片播放、手柄映射与宿主菜单 | Python 3.12 |
| [`feature/thor-guide`](https://github.com/chenluermax/zero-kai-droid/tree/feature/thor-guide) | 包含 `main` 的宿主补丁，另加按章节、天数、小节和配图跳转的阅读器，支持 16–30 sp 字号、图片缩放和续读 | Python 3.12、Pillow、JDK 17 |

## 快速开始

在所选分支的仓库根目录运行。基础检查无需上游源码、游戏数据、网络或设备。

```sh
python3 -IB tools/check.py
```

在 `feature/thor-guide` 上，基础检查还会运行阅读器测试。如已安装 Android SDK Platform 34，可同时编译 Android 阅读器源码：

```sh
python3 -IB tools/check.py --android-jar /path/to/sdk/platforms/android-34/android.jar
```

## 复现宿主补丁

自行准备有权使用的 [nx2android 指定版本](https://github.com/shirai91/nx2android/tree/edb8b502185bb4a67af652296adb93d1d669654f)，保持源码和 LF 换行不变。将 `UPSTREAM` 指向包含 `nxnative/` 的目录。

```sh
UPSTREAM=/path/to/nx2android
python3 -IB tools/replay_host.py "$UPSTREAM"
python3 -IB tools/replay_host.py "$UPSTREAM" --output ../thor-host-overlay
```

第一条脚本命令在内存中核对[补丁前后的 SHA-256](host-lock.json)。第二条可选，只导出 20 个改动文件并保留相对路径。输出目录必须尚不存在，且位于两棵源码树之外。两条命令都不会改写上游或生成 APK。

在 Linux 上做完整的宿主补丁回归，还需 Clang 18、GCC/G++、Vulkan 开发头文件和 ASan/UBSan 运行库。以下命令会编译并运行合成测试用例，请使用可信源码：

```sh
python3 -IB tools/test_host.py "$UPSTREAM"
```

## 已知限制与贡献

- 目标设备是 AYN Thor，不保证其他 Android 设备或驱动兼容。标题菜单的 LOAD 页可能缺少存档缩略图，长片头动画仍可能掉帧。
- 下屏阅读器不跟踪游戏进度。手柄与触摸并用、休眠恢复和双屏帧时仍需更多实机验证。
- 报告问题时请注明分支、系统版本、复现步骤、预期与实际结果。请勿附带游戏文件、存档、设备标识或未脱敏日志。

请仅使用有权使用的源码和数据。仓库不含游戏数据、固件、密钥、驱动二进制文件、字体、游戏图标或攻略原文与配图，也不提供解密或提取密钥的指引。各组件和内容的许可范围见[第三方声明](THIRD_PARTY_NOTICES.md)。
