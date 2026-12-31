# 来源与范围 · Third-party notices

本仓库仅供私下审阅，不为整个项目新设开源许可，不对第三方作品授予额外权利。
This is a private source review. No new project-wide license is granted. Existing third-party terms continue to apply.

## 宿主 · Host

- Upstream: [shirai91/nx2android](https://github.com/shirai91/nx2android/tree/edb8b502185bb4a67af652296adb93d1d669654f), revision `edb8b502185bb4a67af652296adb93d1d669654f`.
- The upstream README identifies the project's own code as MIT. The [original MIT notice](licenses/nxnative-MIT.txt) is retained for nxnative (Copyright © 2026 seedds) and the corresponding source excerpts used by the transforms and tests. No complete upstream checkout is bundled.
- 本项目在上游基础上修改 Android 窗口、渲染、音频、影片和输入行为。上游源文件与第三方组件仍按各自许可处理，修改清单见 [host-lock.json](host-lock.json)。
- The modifications cover Android presentation, rendering, audio, video and input. See [host-lock.json](host-lock.json) for the touched files. Upstream dependencies and their individual notices are not relicensed by these changes.

## 外部材料 · External materials

- The Android SDK/NDK, JDK, Pillow, compilers, Vulkan headers, Mesa Turnip, libadrenotools, codecs, fonts and shader tooling are **not redistributed** here. Asset names and integrity checks do not convey the underlying files or rights to them. Review the actual inputs and their notices separately before distributing any binary.
- 下屏分支引用[轨迹系列-Cafe 的剧情攻略](https://trails-game.com/walkthrough/zero-kai-walkthrough/)，保留来源与署名逻辑。原页的许可说明不当然涵盖第三方截图及游戏素材。本仓库不附原页、正文、配图、游戏程序或数据。
- The reader credits the [walkthrough source](https://trails-game.com/walkthrough/zero-kai-walkthrough/). The page's terms do not establish rights to every third-party screenshot or game asset. Neither the article nor its illustrations are included.
- 游戏名称和设备名称仅用于说明兼容对象；本项目非官方，未获授权代表相关权利人。Names identify compatibility targets only. This project is not affiliated with or endorsed by their owners.
