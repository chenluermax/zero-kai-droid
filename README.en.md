# Trails from Zero: Kai · AYN Thor

[简体中文](README.md) · [Guide branch](https://github.com/chenluermax/zero-kai-thor/tree/feature/thor-guide/ns/android/guide) · [Notices](THIRD_PARTY_NOTICES.md)

**Guide branch · run-03 · private source review.** Android host patches for the Asian Chinese 1.0.1 build and an offline reader on the lower screen of the AYN Thor. This is an unofficial engineering project, **not a playable download**.

No game content, APK, keys, firmware, driver binaries, fonts, cover art, walkthrough text or illustrations are included.

## Branches

- [`main`](https://github.com/chenluermax/zero-kai-thor/tree/main) is the frozen Movie baseline. It covers Vulkan draws and textures, handheld and docked displays, app-local driver selection, AAudio, movie output, controller mappings and the host menu.
- [`feature/thor-guide`](https://github.com/chenluermax/zero-kai-thor/tree/feature/thor-guide) adds the run-03 lower-screen reader to that same baseline. Navigate by chapter, day, heading or illustration, resize text from 16 to 30 sp, pan and zoom, and resume reading. The device owner confirmed that tapping to open works. The reader does not infer game progress.

## Quick check

Run from the repository root with Python 3.12, Pillow and JDK 17. No game, network or Android device is needed.

```sh
python3 -IB tools/check.py
```

This checks the 36 frozen host modules, six synthetic archive tests, 17 Python guide tests and Java tests for book parsing, routing, navigation and zoom. Add `--android-jar /path/to/sdk/platforms/android-34/android.jar` to compile the nine Android sources. No signing or installation takes place.

Tap the lower screen to start. Use the contents picker, change the font size or open a picture and pinch to zoom. Reading progress is independent of game saves. Focus loss or a display change closes the reader; a stable route brings the button back, never the article. See the [reader notes and verification limits](ns/android/guide/README.md).

## Reproduce the host changes

Supply a pristine checkout of [nx2android at the pinned commit](https://github.com/shirai91/nx2android/tree/edb8b502185bb4a67af652296adb93d1d669654f) with original LF line endings. Point to the directory containing `nxnative/`. Only source files are needed.

```sh
UPSTREAM=/path/to/nx2android
python3 -IB tools/replay_host.py "$UPSTREAM"
python3 -IB tools/replay_host.py "$UPSTREAM" --output ../thor-host-overlay
```

The first command verifies the [input and output digests](host-lock.json) in memory. The second writes only the 20 modified files, preserving their relative paths, to a **new directory outside both source trees**. It does not change the input, build an APK or install anything. App assembly still requires separately authorized local inputs that are not in this repository.

For the extended tests on Linux, install Clang 18, GCC/G++, Vulkan development headers and the ASan/UBSan runtimes:

```sh
python3 -IB tools/test_host.py "$UPSTREAM"
```

The runner rebuilds the intermediate source views in temporary storage and runs 34 suites. Some tests compile and execute synthetic C/C++ fixtures; use trusted sources. Private log assertions and full native builds depending on private generated headers are excluded.

## Scope and limitations

- [Host overlays](ns/android/boot101) are ordered transforms. Use the runner instead of discovering all tests at once: each test needs a particular source stage.
- [Packaging policies](ns/android/boot101_package) and [archive checks](ns/qa) preserve layout and manifest checks, not personal certificate pins or live signing and installation tools.
- The device baseline is one Thor. This is not a general Android or Snapdragon compatibility claim. Title-screen LOAD thumbnails may be absent, long opening movies can still stutter, and the full dual-screen lifecycle and performance have not been qualified.
- Use only materials you have the right to use. There are no instructions for obtaining game files, decrypting them or extracting keys.
