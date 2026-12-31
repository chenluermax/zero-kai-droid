# Trails from Zero: Kai · AYN Thor

[简体中文](README.md) · [Lower-screen reader guide](https://github.com/chenluermax/zero-kai-droid/blob/feature/thor-guide/ns/android/guide/README.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

This project provides **native Android compatibility patches** for the Asian Chinese edition of *Trails from Zero: Kai* (1.0.1) on AYN Thor, plus an optional **offline guide reader**. Control the game on the upper screen with the gamepad and browse chapters or zoom in on maps by touch on the lower screen. Reading position is independent of game saves.

This is an unofficial source project. You can check the patches, reproduce the modified host sources or compile the reader on a computer. **No game or installable APK is included.**

## Choose a branch

| Branch | Features | Offline check requirements |
| --- | --- | --- |
| [`main`](https://github.com/chenluermax/zero-kai-droid/tree/main) | Vulkan rendering and textures, handheld and docked display modes, app-local driver selection, AAudio, video playback, controller mapping and the host menu | Python 3.12 |
| [`feature/thor-guide`](https://github.com/chenluermax/zero-kai-droid/tree/feature/thor-guide) | The same host patches plus a reader with chapter, day, section and illustration indexes, 16–30 sp text, image zoom and reading-position restore | Python 3.12, Pillow and JDK 17 |

## Quick start

Run the following from the root of your chosen branch. The basic checks need no upstream checkout, game files, network or Android device.

```sh
python3 -IB tools/check.py
```

On `feature/thor-guide` the same command also runs the reader tests. With Android SDK Platform 34 installed, you can compile the Android reader sources as part of the check:

```sh
python3 -IB tools/check.py --android-jar /path/to/sdk/platforms/android-34/android.jar
```

## Reproduce the host patches

Supply an authorized, unmodified checkout of [the pinned nx2android revision](https://github.com/shirai91/nx2android/tree/edb8b502185bb4a67af652296adb93d1d669654f). Keep LF line endings and point `UPSTREAM` to the directory containing `nxnative/`.

```sh
UPSTREAM=/path/to/nx2android
python3 -IB tools/replay_host.py "$UPSTREAM"
python3 -IB tools/replay_host.py "$UPSTREAM" --output ../thor-host-overlay
```

The first invocation verifies the [input and output SHA-256 hashes](host-lock.json) in memory. The optional second invocation exports only the 20 changed files, preserving relative paths. Choose a new directory outside both source trees. Neither command modifies the upstream checkout or builds an APK.

For the full host patch regression suite on Linux, install Clang 18, GCC/G++, Vulkan development headers and the ASan/UBSan runtimes. Use trusted sources: the tests compile and run synthetic fixtures.

```sh
python3 -IB tools/test_host.py "$UPSTREAM"
```

## Limitations and contributions

- AYN Thor is the target. Support for other Android devices or drivers is not established. Save thumbnails may be missing on the title screen’s LOAD page, and long opening videos may still drop frames.
- The reader does not track game progress. Simultaneous touch and controller input, suspend/resume and dual-screen frame times need more hardware testing.
- When reporting a problem, include the branch, OS version, steps to reproduce, expected behavior and actual result. Omit game files, saves, device identifiers and unredacted logs.

Use only source code and data you have the right to use. This repository excludes game data, firmware, keys, driver binaries, fonts, game icons, walkthrough text and illustrations. It provides no instructions for decryption or key extraction. See the [third-party notices](THIRD_PARTY_NOTICES.md) for component and content terms.
