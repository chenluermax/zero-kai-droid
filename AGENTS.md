# Contributor instructions for coding agents

These instructions apply to this repository. Keep user-facing setup and limitations in [README.md](README.md) and [README.en.md](README.en.md). Keep the two languages consistent. Read [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before changing dependencies or attribution.

## Scope and layout

- Check `git status --short --branch` before editing. Do not overwrite unrelated changes. `main` contains the host patches; `feature/thor-guide` also contains the reader. Do not switch branches or add reader files to `main` as part of a routine fix.
- `ns/android/boot101/` contains Python source transformations and their `test_*.py` suites, not a complete native source tree. Change the transform, not an exported C file.
- `ns/android/boot101_package/` defines archive assembly and asset checks. `ns/qa/` contains package, manifest and profile validators. Synthetic archive tests are not APK signing or device tests.
- `tools/` contains the check, replay and regression entry points and their inventories. [host-lock.json](host-lock.json) pins upstream inputs and final outputs. `licenses/` contains third-party notices.
- On `feature/thor-guide` only, `ns/android/guide/` contains the Java reader, Python preparation and assembly tools, and tests. `GuideFactory`, `GuideActivity` and `GuideRoute` handle activity selection, display routing and touch. `GuideBook` and `GuideSession` load content; `GuideReader`, `GuideNavigation`, `GuidePictures` and `GuideZoom` implement the UI.

## Reproduce a host change

Use a trusted, unmodified `nx2android` checkout at the commit in `host-lock.json`. Point `UPSTREAM` at its root, not `nxnative/`. Keep LF line endings. The runner verifies file bytes, not a branch name. Never patch the checkout in place.

1. For each relative path in `files`, `source` is the SHA-256 of the original bytes and `patched` is the SHA-256 after **all** transforms. Keep paths under `nxnative/dm/` with unique basenames. Symlinks and unexpected files are not valid substitutes.
2. [tools/replay_host.py](tools/replay_host.py) is authoritative. `stages()` starts with `display` (`overlay`), then `trace` (`graphics_probe`), then the following `PHASES` keys in order. Apply modules within each tuple in the declared order, not alphabetically.

   ```text
   inputs → onepad → values → facing → turnip → voice → playcheck
   → displayfix → menu → map → wait → thumb → movie
   ```

3. Most transforms receive a copy of the current file map and return changed entries. `SINGLE` maps transforms that take one byte string instead. Check both the stage that consumes your change and the final output. The final digest check runs at the last stage; keep it there if extending the sequence.
4. `tools/host-modules.sha256` pins the full non-test Python module inventory in `boot101/`. `tools/test-inputs.sha256` pins additional upstream inputs used by the test runner, relative to `nxnative/dm/`. Review actual source diffs before changing any affected digests. Do not regenerate hashes just to silence failures. If a pin fails unexpectedly, check the upstream revision, line endings and stage order first.

## Checks

Run from the repository root with Python 3.12. On the reader branch, also install Pillow and JDK 17. The basic check validates the module inventory and Python syntax and runs synthetic archive tests. On the reader branch it also runs Python and JVM tests.

```sh
python3 -IB tools/check.py
```

For host changes, run both replay and the staged regression suite. On Linux the suites require Clang 18 (including `/usr/bin/clang` and `/usr/bin/clang-18`), GCC/G++, Vulkan headers and ASan/UBSan runtimes. Some suites compile and execute C/C++ fixtures.

```sh
UPSTREAM=/path/to/nx2android
python3 -IB tools/replay_host.py "$UPSTREAM"
python3 -IB tools/test_host.py "$UPSTREAM"
```

Replay is in memory. To inspect a diff, append `--output ../thor-host-overlay` to the replay command. Use an absent directory outside both trees with an existing parent. Only modified source paths are exported.

**Do not run blanket test discovery in `ns/android/boot101/`.** Suites consume different intermediate trees and command-line arguments. For example, `test_load_view.py` needs the output of `wait`, not the final tree. [tools/test_host.py](tools/test_host.py) reconstructs each stage in temporary storage, verifies support inputs and supplies the correct paths. Register new tests in `SUITES` at the stage they consume and update the argument map if needed. Skipped, empty or unregistered suites are failures.

On `feature/thor-guide` only, compile all reader sources against Android SDK Platform 34 as well. This command includes the basic checks; `main` does not accept `--android-jar`.

```sh
python3 -IB tools/check.py --android-jar /path/to/sdk/platforms/android-34/android.jar
```

## Change and distribution rules

- Add a focused regression for behavior changes, using synthetic data. Preserve rejection paths and fallback behavior. Run the relevant checks above and `git diff --check`. Report the commands, outcomes and anything not tested. A source check is not evidence of device performance.
- Keep the reader offline, explicitly opened by touch and independent of saves. Keep gamepad focus on the upper screen. If the lower display becomes unavailable, close the session; restore only the button after the route stabilizes. Cover stale callbacks, focus loss and route changes in routing tests.
- Keep third-party notices and attribution intact. Never commit game files, game-derived assets, firmware, keys, signing material, APKs, driver binaries, fonts, copyrighted icons, walkthrough text or images, generated content, saves, raw device logs or identifiers. Do not add instructions for obtaining game data, decryption or key extraction.
- Use only authorized inputs outside the repository. Normal checks require no device, signing key or network. Do not download content, sign, install, publish or change repository visibility as a side effect of testing.
