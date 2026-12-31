# Thor 下屏 · 零之轨迹：改

手动离线阅读分支，不是联网浏览器、游戏进度识别或公开发行版。run-03 实机用户确认可点按打开。宿主库、原有资源、数据目录、声音和按键映射沿用原版。此处只有代码和合成测试，不包含文章或配图。

**Source only.** Run `python3 -IB tools/check.py` from the repository root with Python 3.12, Pillow and JDK 17. The device-specific unsigned assembly path requires separately authorized local inputs; it cannot build a game from a clean checkout. The reader has no network permission and does not load the website in a WebView.

## 使用

1. 在原 Thor 的上屏游戏有焦点时，用手指点下屏的 **点按打开攻略**。手柄留给上屏游戏，不用切换焦点。首次载入显示前言，之后按本地阅读进度继续，与游戏存档无关。run-03 放行了被系统标为外接的机身下屏触控器；并未开放任意外接输入。
2. 滑动正文，或点上下页翻动约 85% 屏高。正文默认 20sp，可在 16–30sp 间调八档。宽表左右滑。
3. 点标题或 **目录**，选章/天、小节或 **配图**。图目录按章排列，点图注跳到原文附近，再点缩略图查看大图。
4. 查看大图时双指缩放、单指拖动，双击放大或复位。也可点 **− / 全图 / ＋**。点 **返回** 关闭大图，不重建正文。**关闭** 只关攻略。
5. 失焦、切后台、锁屏或显示路由变化时关闭攻略。上屏恢复前台或下屏在同一前台内重新就绪后，稳定 250 毫秒再显示待机按钮；再次点按才打开。没有可确认的下屏时，不改在主屏或其他屏幕打开。

## 来源与范围

资料源：[轨迹系列-Cafe《零之轨迹：改 – 剧情攻略》](https://trails-game.com/walkthrough/zero-kai-walkthrough/)，最后编辑 1xdi，协助整理 nnnn123456789、Rieveldt624。原页标注 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)。下述范围仅说明既有测试，仓库没有转载攻略内容。整理方式为提取正文、展开折叠项、重排表格、补图号和图注；第三方素材与游戏截图的权利仍归相应权利人。限个人非商业测试，未作发布授权判断。HTML、转换结果、配图、私有游戏输入和 APK 均不进仓库。

原机测试的私有内容包括前言、七个剧情篇章、17 个天数段、14 张表和 56 处插图；另在文末添加来源与许可。攻略和配图只关联文章中的位置，不自动跟随游戏场景。配图不是本仓库的分发内容。

## 结构

- `GuideFactory` 对原 `android.app.NativeActivity` 启动请求只在指定机型实例化其子类 `GuideActivity`。其余请求走系统默认工厂。清单不更名、不加第二个启动器或权限；原生库名仍是 `dmhost`。
- `GuideRoute` 核机型、主窗、双屏集合和本地视频路由；`GuideActivity` 管理安全、非焦点、全屏的 Presentation，实际触摸确认前不载入正文。前台或路由失效即撤销。没有手柄拦截、转发或游戏读写命令。
- `GuideSession` 在后台解析文档并建立导航索引，释放后不再向页面发布结果。`GuideReader` 使用可回收的 ListView，字号、版本、行位置和章天锚点单独保存在私有偏好中。版本不符先按章天重定位。
- `prepare.py` 只读取本地 HTML，输出带来源的 JSON。正文行是 `[kind,text]`，图片行是 `{kind:"image",url,text}`。`pictures.py` 只在 PC 显式执行 `--fetch` 时联网，拒绝跳转和站外链接，保留响应原字节。最多 96 张、每张 4 MiB、总量 48 MiB，限静态 JPEG、PNG 和 WebP，边长 32–8192、至多 16 Mi 像素。未取到的图以说明代替，已有图片若被改动则停止组包。
- `build.py` 按摘要核原包、R1 表和既有编码函数。攻略文件 `assets/guide/zero.bin` 为 `ZG02`、大端四字节行数以及各行的一字节类型、大端两字节 UTF-8 长度、正文。限 4 MiB、12,000 行、每行 4,096 个 UTF-16 单元。图行只存内容摘要、制表符和图注，图片存为 `assets/guide/pictures/<sha256>`。不执行网页脚本。
- `GuidePictures` 按需后台验摘要、读尺寸并采样解码；预览缓存最多 6 MiB，单张原图展示最多 4 Mi 像素。只有一条解码工作线程。换图、回收行、关闭或失焦后不应用过期结果。图片查看器复用下屏窗口，缩放在适配全图与 8 倍之间。

## 离线检查 · Offline checks

从仓库根目录运行，需要 Python 3.12、Pillow 和 JDK 17。第一条只运行源码和合成测试。第二条还会使用本地 SDK 34 的 Android 头联编阅读器。不联网、不访问游戏或设备。
Run from the repository root. Both commands run offline; the second also compiles against the Android SDK.

```sh
python3 -IB tools/check.py
python3 -IB tools/check.py --android-jar /path/to/sdk/platforms/android-34/android.jar
```

`prepare.py` 解析本地保存的网页。`pictures.py` 只有显式指定 `--fetch` 才会联网；它和应用内的离线图片查看器不是同一功能。维护者须自行核对文章及每张插图的权利。`build.py` 的未签组装路径还依赖匹配的个人输入和固定工具，不属于默认检查。仓库未提供这些私有输入。

The parser reads local HTML. The optional PC image utility accesses the network only with an explicit `--fetch`; the Android reader stays offline. Obtaining permission for any content is separate from testing the code. The unsigned assembler expects private inputs and pinned tools, none of which are included.

## 验证边界 · Verification limits

run-03 修复了下屏点按无响应：系统把机身下屏触控器标为外接，原判据误拒了它。当前只在已确认的下屏窗口接受匹配的非虚拟实体触屏，仍检查事件来源、手指、遮挡及按下与抬起是否匹配，不抢占上屏焦点。

The owner confirmed that tap-to-open works on the original Thor after the lower touch panel was correctly identified. This is not a full certification of controller concurrency, lifecycle recovery or frame times. 手柄并行、完整生命周期和帧时未逐项验收。
