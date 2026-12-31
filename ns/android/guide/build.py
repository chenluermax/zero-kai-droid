"""Build an offline, unsigned guide variant from the fixed Movie image."""

import argparse
import ast
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile
import zlib


HERE = Path(__file__).resolve().parent
ANDROID = HERE.parent
QA = ANDROID.parent / "qa"
sys.path[:0] = [str(HERE), str(ANDROID / "boot101_package"), str(QA), str(QA / "n2")]
import assembly
from candidate_manifest import AAPT2_SHA256, parse_xmltree
from pictures import SOURCE, caption, read_assets


KINDS = ("chapter", "section", "heading", "body", "note", "table", "image")
FACTORY = "org.nx2a.guide.GuideFactory"
ASSET = "assets/guide/zero.bin"
CLASSES = ("GuideActivity", "GuideRoute", "GuideSession", "GuideReader", "GuideNavigation", "GuideBook",
           "GuideFactory", "GuidePictures", "GuideZoom")
MOVIE = "d0bb047bc02fbb92a8d6a824bb18d53e876252a0f7a2f5a9ec84ae02329db020"
MAX_BOOK = 4 << 20
CREDITS = [
    ["chapter", "来源与许可"],
    ["body", "《零之轨迹：改 – 剧情攻略》 · 轨迹系列 – Cafe\n编辑：1xdi。协助整理：nnnn123456789、Rieveldt624。"],
    ["body", SOURCE],
    ["body", "轨迹系列-Cafe 原创内容按原页标注采用 CC BY-NC 4.0。游戏截图与其他第三方素材的权利归原权利人。"],
    ["body", "https://creativecommons.org/licenses/by-nc/4.0/"],
    ["body", "非官方非商业阅读版。重排章节与表格，展开折叠内容；正文配图取自原页，图号和简短图注由阅读器补充。未收录音视频和站点交互。"],
]


def check(valid, reason):
    if not valid:
        raise ValueError(reason)


def checked(path, expected):
    check(path.is_file() and not path.is_symlink(), "missing file: " + path.name)
    check(sha256(path.read_bytes()).hexdigest() == expected, "digest mismatch: " + path.name)
    return path


def pack_book(document, pictures=None):
    check(isinstance(document, dict) and set(document) == {"schema", "source", "rows"}
          and type(document["schema"]) is int and document["schema"] == 1
          and document["source"] == SOURCE, "unknown guide")
    rows = document["rows"]
    check(isinstance(rows, list) and 2 <= len(rows) <= 12000 - len(CREDITS), "guide length")
    check(isinstance(rows[0], list) and rows[0] and rows[0][0] == "chapter", "missing first chapter")
    records, assets = read_assets(document, pictures)
    body = bytearray(struct.pack(">4sI", b"ZG02", len(rows) + len(CREDITS)))
    heading = ""
    number = 0
    for row in rows + CREDITS:
        if isinstance(row, dict):
            number += 1
            record = records[row["url"]]
            check(isinstance(row["text"], str), "invalid image description")
            label = caption(row, number, heading)
            if record is None:
                kind, text = "note", label + "（配图暂缺，请参见原文）"
            else:
                kind, text = "image", record["sha256"] + "\t" + label
        else:
            check(isinstance(row, list) and len(row) == 2 and row[0] in KINDS[:-1], "invalid row")
            kind, text = row
        check(isinstance(text, str) and text.strip() and "\0" not in text
              and len(text.encode("utf-16-le")) <= 8192, "invalid text")
        if kind in ("chapter", "section", "heading"):
            heading = " ".join(text.split())
        raw = text.encode()
        body.extend(struct.pack(">BH", KINDS.index(kind), len(raw)))
        body.extend(raw)
        check(len(body) <= MAX_BOOK, "guide too large")
    return bytes(body), assets


def manifest(profile, guide):
    tree = assembly.manifest_tree(profile)
    application = tree[2][1]
    activity = application[2][0]
    icon = ("ref", 0x7f010000)
    application[1].extend(assembly.android_attrs(icon=icon, roundIcon=icon))
    activity[1].extend(assembly.android_attrs(icon=icon))
    if guide:
        application[1][application[1].index((True, "hasCode", False))] = (True, "hasCode", True)
        application[1].extend(assembly.android_attrs(appComponentFactory=FACTORY))
    return tree


def payloads(boot):
    base = boot / "boot101-unsigned.apk"
    checked(base, MOVIE)
    profile = assembly.profile_from_tables({name: (boot / "profile" / name).read_bytes()
                                           for name in assembly.PROFILE_DIGESTS})
    encoder = boot / "source/nxnative/dm/android/apk"
    functions, ids = assembly.reviewed_nodes({name: (encoder / name).read_bytes()
                                             for name in assembly.SOURCE_DIGESTS})
    scope = dict(struct=struct, zlib=zlib, ATTR_IDS=ids | {"roundIcon": 0x0101052C, "appComponentFactory": 0x0101057A},
                 ANDROID_NS=assembly.ANDROID[:-1], T_REF=1, T_STRING=3, T_INT_DEC=16, T_INT_HEX=17, T_BOOL=18)
    exec(compile(ast.Module(body=functions, type_ignores=[]), "<reviewed encoders>", "exec"), scope)
    with ZipFile(base) as archive:
        items = {name: archive.read(name) for name in archive.namelist()}
    check(len(items) == 15 and items[assembly.MANIFEST] == scope["axml"](manifest(profile, False)),
          "Movie manifest or layout mismatch")
    items[assembly.MANIFEST] = scope["axml"](manifest(profile, True))
    return items, scope["build_zip"], profile


def inspect_manifest(dump, profile):
    check(dump.count(b"=@0x7f010000") == 3 and dump.count(b"appComponentFactory(0x0101057a)") == 1,
          "icon or factory resource id")
    decoded = parse_xmltree(dump.replace(b"=@0x7f010000", b"=0x7f010000"))

    def compare(node, expected):
        tag, attrs, children = expected
        values = {(assembly.ANDROID if android else "") + name: value[1] if isinstance(value, tuple) else value
                  for android, name, value in attrs}
        check(node.tag == tag and node.attrs == values and len(node.children) == len(children)
              and all(type(node.attrs[name]) is type(value) for name, value in values.items()),
              "unexpected manifest element: " + tag)
        for child, child_spec in zip(node.children, children, strict=True):
            compare(child, child_spec)

    compare(decoded, manifest(profile, True))


def run(command, directory):
    env = {"LANG": "C.UTF-8", "PATH": "/usr/bin:/bin", "HOME": str(directory), "TMPDIR": str(directory)}
    return subprocess.run(command, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, timeout=90, check=True).stdout


def compile_dex(sdk, work):
    tools = sdk / "build-tools/34.0.0"
    platform = checked(sdk / "platforms/android-34/android.jar",
                       "6cea1df3efb77103ac3e2beb9bf4718964b0e0869ab16d39d29d5cbae1c147ad")
    compiler = checked(tools / "lib/d8.jar", "d43c8a94c9b1f1da1a7cc49c32b81e8cee1708b37ee8b530a81a0688222b42c0")
    dump = checked(tools / "dexdump", "4115253cd1433c1836ae8a80b96e045e3b9ce9964166a4fc007b48258eb7333a")
    javac = checked(Path("/usr/bin/javac").resolve(), "f2e122ed86c4de8eb368d054de2a15fccf9bba52297cbd5cf7ae6d70eb45e2f3")
    java = checked(Path("/usr/bin/java").resolve(), "e363cce82477c5f19cab72d432defe96fa1c69503353c3e5e9660243e2030883")
    sources = [HERE / (name + ".java") for name in CLASSES]
    check(all(path.is_file() and not path.is_symlink() for path in sources), "missing source")
    classes = work / "classes"
    classes.mkdir()
    run([javac, "-J-Xmx256m", "-J-XX:ActiveProcessorCount=2", "-encoding", "UTF-8", "-proc:none",
         "-g:none", "--release", "8", "-classpath", platform, "-Xlint:all", "-Werror",
         "-sourcepath", classes, "-d", classes, *sources], work)
    files = sorted(classes.rglob("*.class"))
    check(files and all(path.parent == classes / "org/nx2a/guide"
                        and path.stem.split("$")[0] in CLASSES for path in files), "unexpected classes")
    run([java, "-Xmx384m", "-XX:ActiveProcessorCount=2", "-cp", compiler, "com.android.tools.r8.D8",
         "--min-api", "31", "--release", "--lib", platform, "--output", work, *files], work)
    dex, = work.glob("*.dex")
    descriptors = re.findall(rb"Class descriptor\s*:\s*'L([^;]+);'", run([dump, dex], work))
    allowed = {("org/nx2a/guide/" + name).encode() for name in CLASSES}
    check({name.split(b"$")[0] for name in descriptors} == allowed, "unexpected DEX classes")
    return dex.read_bytes()


def build(args):
    check(args.book.stat().st_size <= MAX_BOOK, "oversize input")
    book, illustrations = pack_book(json.loads(args.book.read_text(encoding="utf-8")), args.pictures)
    items, encode, profile = payloads(args.boot)
    sdk = args.sdk.resolve(strict=True)
    with TemporaryDirectory(prefix="guide-") as temporary:
        work = Path(temporary).resolve()
        items["classes.dex"] = compile_dex(sdk, work)
        items[ASSET] = book
        items.update(illustrations)
        output = b"".join(encode([(name, data, 16384 if name.endswith(".so") else 4)
                                  for name, data in items.items()]))
        with ZipFile(io.BytesIO(output)) as archive:
            check(list(items) == archive.namelist(), "archive order")
            for entry in archive.infolist():
                offset = entry.header_offset
                names, extra = struct.unpack_from("<HH", output, offset + 26)
                align = 16384 if entry.filename.endswith(".so") else 4
                check(entry.compress_type == ZIP_STORED and (offset + 30 + names + extra) % align == 0
                      and archive.read(entry) == items[entry.filename], "payload mismatch")
        apk = work / "guide.apk"
        apk.write_bytes(output)
        aapt = checked(sdk / "build-tools/34.0.0/aapt2", AAPT2_SHA256)
        dump = run([aapt, "dump", "xmltree", apk, "--file", assembly.MANIFEST], work)
        inspect_manifest(dump, profile)
        launchers = [line for line in run([aapt, "dump", "badging", apk], work).splitlines()
                     if line.startswith(b"launchable-activity:")]
        check(len(launchers) == 1 and b"name='android.app.NativeActivity'" in launchers[0]
              and b"icon='res/mipmap/icon.png'" in launchers[0], "launcher or icon mismatch")
    with args.output.open("xb") as stream:
        stream.write(output)
    print(json.dumps({"sha256": sha256(output).hexdigest(), "bytes": len(output), "pictures": len(illustrations),
                      "entries": {name: sha256(data).hexdigest() for name, data in items.items()},
                      "signed": False, "device": False}, indent=2))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("boot", "book", "sdk", "output"):
        parser.add_argument("--" + option, type=Path, required=True)
    parser.add_argument("--pictures", type=Path)
    build(parser.parse_args())
