# AYN Thor 下屏攻略阅读器 · Lower-screen guide reader

[项目首页](../../../README.md) · [English overview](../../../README.en.md) · [来源与许可 / Notices](../../../THIRD_PARTY_NOTICES.md)

`feature/thor-guide` 在 AYN Thor 下屏提供离线图文阅读。用手指查阅攻略，手柄继续控制上屏游戏。阅读器保存字号与阅读位置，不读取游戏进度或存档。**此目录只提供源码与合成测试，不含攻略正文、插图或安装包。**

The `feature/thor-guide` branch adds an offline touch reader on the lower screen. The gamepad stays with the game above. Text size and reading position are saved independently of game saves. **Only source and synthetic tests are included**, not an article, illustrations or an installer.

## 操作 · Controls

以下操作适用于已集成获授权内容的构建。The controls below apply to builds with authorized content.

| 操作 | 简体中文 | English |
| --- | --- | --- |
| 打开 / Open | 上屏游戏在前台时，点下屏的 **点按打开攻略**。 | With the game in focus, tap **点按打开攻略** on the lower screen. |
| 跳转 / Navigate | 点标题或 **目录**，按章、天、小节或配图跳转。点图注可回到配图所在段落。 | Tap the title or **目录** to browse chapters, days, sections or illustrations. Select a caption to jump to its passage. |
| 阅读 / Read | 滑动或逐页翻阅，宽表可横向滑动。默认 20 sp，支持 16–30 sp 八档字号。 | Scroll or page through the text. Swipe wide tables sideways. Choose from eight text sizes, 16–30 sp (default 20 sp). |
| 看图 / Images | 点缩略图，双指缩放、单指拖动。点 **全图** 复位，点 **返回** 继续阅读。 | Tap a thumbnail, pinch to zoom and drag to pan. **全图** fits the picture; **返回** returns to the same passage. |
| 关闭 / Close | 点 **关闭** 只关闭阅读器。再次打开时继续阅读。 | **关闭** closes only the reader. Reopen it to resume reading. |

## 下屏入口与恢复 · Display behavior

上屏失焦、锁屏、切至后台或显示路由变化时，阅读器关闭。上屏恢复前台且下屏就绪后，路由稳定 250 毫秒才重新显示入口，正文不会自动打开。若没有入口，请确认上屏游戏有焦点、机身下屏已亮且未切换到外接显示。无法识别下屏时，阅读器不会改在上屏或其他显示器上打开。

Losing focus, locking the device, backgrounding the app or changing the display route closes the reader. Once the game is in focus and the lower screen is available, the button returns after 250 ms of stable routing. Tap again to reopen. If the button is missing, check that both screens are awake and the local display route is active. The reader never falls back to the upper screen or an external display.

## 开发与验证 · Development and checks

在仓库根目录运行。需要 Python 3.12、Pillow 和 JDK 17。第一条运行离线检查，第二条还使用本地 Android SDK Platform 34 编译阅读器。两者都无需游戏、攻略内容或设备。

Run from the repository root with Python 3.12, Pillow and JDK 17. The second command includes the first set of tests and compiles the reader against Android SDK Platform 34. Neither needs game files, guide content or hardware.

```sh
python3 -IB tools/check.py
python3 -IB tools/check.py --android-jar /path/to/sdk/platforms/android-34/android.jar
```

离线检查不生成可安装的应用。手柄与触摸并用、反复休眠和恢复、双屏帧时仍需在硬件上验证。

Offline checks do not produce an installable app. Concurrent gamepad and touch input, repeated suspend/resume and dual-screen frame times still require hardware testing.

## 内容与署名 · Content and attribution

阅读器面向[轨迹系列 – Cafe《零之轨迹：改 – 剧情攻略》](https://trails-game.com/walkthrough/zero-kai-walkthrough/)的页面结构。`prepare.py` 解析本地 HTML；只有显式使用 `pictures.py --fetch` 时，电脑端工具才会联网。应用内阅读器不联网。`build.py` 还需要匹配的宿主包、配置表、编码工具和 Android SDK，不能仅凭本仓库生成应用。

The reader targets the structure of the [Trails Café walkthrough](https://trails-game.com/walkthrough/zero-kai-walkthrough/). `prepare.py` parses local HTML. Only the desktop image utility with an explicit `--fetch` uses the network. The Android reader stays offline. `build.py` additionally requires a matching host package, profile tables, encoders and Android SDK, which are not supplied here.

工具保留来源、署名和改编说明。使用前请分别核对文章和每张图片的授权，详见[第三方声明](../../../THIRD_PARTY_NOTICES.md)。

The tools preserve attribution and describe layout changes. Check permissions separately for the article and each image; see the [third-party notices](../../../THIRD_PARTY_NOTICES.md).
