# 第三方声明 · Third-party notices

本项目与游戏、设备及下列项目的权利人没有隶属或背书关系。名称仅用于标明兼容对象和来源。以下声明按组件列出，不为整个仓库授予统一许可。

This project is unofficial. Names identify compatibility targets and sources, not affiliation or endorsement. These notices apply to the components identified below; they do not grant a repository-wide license.

## 原生宿主 · Native host

[shirai91/nx2android](https://github.com/shirai91/nx2android/tree/edb8b502185bb4a67af652296adb93d1d669654f) · `edb8b502185bb4a67af652296adb93d1d669654f`

补丁和测试引用了上游 `nxnative` 的部分源码，保留其 [MIT 许可与版权声明](licenses/nxnative-MIT.txt)（Copyright © 2026 seedds）。本仓库不附完整上游源码。[变更清单](host-lock.json)列出涉及 Android 显示、渲染、输入、音频和影片播放的文件。

The patches and tests contain excerpts of upstream `nxnative` code. The [MIT notice](licenses/nxnative-MIT.txt) for that code is retained (Copyright © 2026 seedds). A complete upstream checkout is not bundled. The [host manifest](host-lock.json) identifies changes to Android display, rendering, input, audio and video playback.

## 攻略来源 · Walkthrough attribution

[《零之轨迹：改 – 剧情攻略》](https://trails-game.com/walkthrough/zero-kai-walkthrough/) · 轨迹系列 – Cafe · 编辑 / Editor: 1xdi · 完整署名见原页 / See the source page for full credits.

原页标注 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)。阅读器工具保留署名、来源和许可链接，说明章节与表格重排、折叠内容展开、图号和图注等改动。仓库不附文章或配图。游戏截图和其他第三方素材须单独核对权利。

The source page identifies [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). The reader tools retain credits, source and license links and describe changes to layout, expandable sections, tables, figure numbers and captions. Neither the article nor its images are included. Check rights to screenshots and other third-party assets separately.

## 外部依赖与素材 · External dependencies and assets

Android SDK/NDK、JDK、Pillow、编译器、Vulkan 头文件、Mesa Turnip、libadrenotools、编解码器、字体和着色器工具均不随本仓库分发。游戏程序、数据、图标和其他美术素材也不包含在内。使用或分发含外部组件的构建产物前，请逐项核对其许可和声明。

The Android SDK/NDK, JDK, Pillow, compilers, Vulkan headers, Mesa Turnip, libadrenotools, codecs, fonts and shader tools are not distributed here. Game binaries, data, icons and other artwork are also excluded. Check each dependency’s terms and notices before using or redistributing a build that includes it.
