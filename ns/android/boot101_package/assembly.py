"""Internal unsigned-assembly unit for a future isolated Boot101 launcher."""

import ast
from dataclasses import dataclass
import hashlib
import io
import re
import struct
import zlib

from apk import LIBRARY, MANIFEST, central_bounds, central_entries, digest_stream, local_range
from candidate_manifest import ANDROID, parse_xmltree
from profile import require


PROFILE_DIGESTS = {
    "game.tsv": "7e3d24f76b7aee2dda34d0c094cb1cf956d8b3e29871b712d0bd6c58778bff73",
    "android.tsv": "1ec3f4e4dc6771a1f10434bfebfc2f98839337e172176beabfd386d091aa32a6",
}
SOURCE_DIGESTS = {
    "mkapk.py": "f297b4809129243f1f6ef54ab18d81659869c0b86c294dc00c279aa90e4f0a7c",
    "apksign.py": "9623e827c35cd1a6e2da3ffbc3f8018fd4f187df2aed716933d9b505d837584d",
}
SOURCE_FUNCTIONS = {"mkapk.py": {"axml", "walk_attrs"}, "apksign.py": {"build_zip"}}
MAIN_ID = "ecdeeba2661303b11b0d3e246c86c994"
ALIGNMENTS = {MANIFEST: 4, LIBRARY: 16384}
CONFIG_CHANGES = 0x50007FFF
DISPLAY_MARKER = b"Boot101: could not configure fixed settings and private save/temp"
LIBRARY_LIMIT = 8 * 1024**2


@dataclass(frozen=True)
class Profile:
    package: str
    label: str
    version: str
    code: int


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def profile_from_tables(tables):
    require(tables.keys() == PROFILE_DIGESTS.keys(), "profile_files", "R1", "expected the two frozen TSVs")
    rows = {}
    for name, expected in PROFILE_DIGESTS.items():
        payload = tables[name]
        require(digest(payload) == expected, "profile_digest", name, "frozen table differs")
        rows[name] = {fields[0]: fields[1:] for line in payload.decode().splitlines()
                      if line and not line.startswith("#") and (fields := line.split("\t"))}
    game, android = rows["game.tsv"], rows["android.tsv"]
    package, = android["package"]
    label, = game["name"]
    revision, version, *builds = game["build"]
    require(revision == "v65536" and version == "1.0.1" and builds[0] == "main=" + MAIN_ID
            and game["title_id"] == game["program_id"] and
            game["modules"] == ["main subsdk0 subsdk1 sdk"], "profile_identity", "game.tsv", "unexpected R1 identity")
    require(android["orientation"] == ["landscape"] and android["status"] == ["experimental"]
            and re.fullmatch(r"org\.nx2a\.t[0-9a-f]{16}", package),
            "profile_android", "android.tsv", "unexpected R1 package or orientation")
    return Profile(package, label, version, int(revision[1:]) + 1)


def android_attrs(**attributes):
    return [(True, name, value) for name, value in attributes.items()]


def manifest_tree(profile):
    return ("manifest", [(False, "package", profile.package)] + android_attrs(
        versionCode=profile.code, versionName=profile.version), [
        ("uses-sdk", android_attrs(minSdkVersion=31, targetSdkVersion=36), []),
        ("application", android_attrs(
            label=profile.label, hasCode=False, debuggable=False, allowBackup=False,
            extractNativeLibs=True, usesCleartextTraffic=False, isGame=True,
            appCategory=0, enableOnBackInvokedCallback=False), [
            ("activity", android_attrs(name="android.app.NativeActivity", exported=True,
                                       screenOrientation=6, configChanges=("hex", CONFIG_CHANGES)), [
                ("meta-data", android_attrs(name="android.app.lib_name", value="dmhost"), []),
                ("intent-filter", [], [
                    ("action", android_attrs(name="android.intent.action.MAIN"), []),
                    ("category", android_attrs(name="android.intent.category.LAUNCHER"), []),
                ]),
            ]),
        ]),
    ])


def check_decoded(data, profile):
    def compare(observed, expected):
        tag, attributes, children = expected
        values = {(ANDROID if android else "") + name: value[1] if isinstance(value, tuple) else value
                  for android, name, value in attributes}
        require(observed.tag == tag and observed.attrs.keys() == values.keys() and
                len(observed.children) == len(children), "manifest_shape", observed.location,
                f"expected exactly the Boot101 {tag} fields and children")
        for name, value in values.items():
            actual = observed.attrs[name]
            require(type(actual) is type(value) and actual == value,
                    "manifest_value", observed.location, f"unexpected {name}")
        for actual, child in zip(observed.children, children, strict=True):
            compare(actual, child)

    compare(parse_xmltree(data), manifest_tree(profile))


def reviewed_nodes(sources):
    require(sources.keys() == SOURCE_DIGESTS.keys(), "source_files", "assembler", "unexpected encoder sources")
    functions = []
    for filename, expected in SOURCE_DIGESTS.items():
        raw = sources[filename]
        require(digest(raw) == expected, "source_digest", filename, "fixed encoder source drift")
        tree = ast.parse(raw, filename=filename)
        selected = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                    and node.name in SOURCE_FUNCTIONS[filename]]
        require({node.name for node in selected} == SOURCE_FUNCTIONS[filename]
                and len(selected) == len(SOURCE_FUNCTIONS[filename])
                and all(not node.decorator_list for node in selected),
                "source_functions", filename, "unexpected encoder function closure")
        functions.extend(selected)
        if filename == "mkapk.py":
            source_attrs, = [node.value for node in tree.body if isinstance(node, ast.Assign)
                             and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                             and node.targets[0].id == "ATTR_IDS"]
            attr_ids = ast.literal_eval(source_attrs) | {"allowBackup": 0x01010280, "usesCleartextTraffic": 0x010104EC}
    return functions, attr_ids


def check_display(payload, expected):
    require(isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected)
            and 64 <= len(payload) <= LIBRARY_LIMIT and digest(payload) == expected,
            "display_digest", LIBRARY, "expected independently accepted Display bytes")
    require(payload.startswith(b"\x7fELF\x02\x01\x01") and struct.unpack_from("<HH", payload, 16) == (3, 183)
            and b"ANativeActivity_onCreate\0" in payload and DISPLAY_MARKER in payload
            and MAIN_ID.encode() + b"\0" in payload and b"org.zero.nsprobe" not in payload,
            "display_identity", LIBRARY, "expected the R1 Boot101 NativeActivity library")


def check_unsigned(handle, expected_display_digest):
    directory_at, directory_size = central_bounds(handle)
    entries = central_entries(handle, directory_at, directory_size)
    require(tuple(entry.name for entry in entries) == tuple(ALIGNMENTS),
            "unsigned_entries", "ZIP", "expected only manifest then ARM64 library")
    payload_end = 0
    evidence = {}
    for entry in entries:
        require(entry.offset == payload_end, "unsigned_gap", entry.name, "unexpected gap before local entry")
        start, payload_end, expected_crc = local_range(handle, entry, directory_at)
        require(start % ALIGNMENTS[entry.name] == 0, "unsigned_alignment", entry.name, "entry is not aligned")
        handle.seek(start)
        sha256, crc = digest_stream(handle, payload_end - start)
        require(crc == expected_crc, "unsigned_crc", entry.name, "payload CRC differs")
        evidence[entry.name] = {"method": "STORE", "data_offset": start, "bytes": payload_end - start,
                                "sha256": sha256}
    require(payload_end == directory_at, "unsigned_gap", "ZIP", "unexpected bytes before central directory")
    require(evidence[LIBRARY]["sha256"] == expected_display_digest,
            "unsigned_library_digest", LIBRARY, "payload differs from the independently accepted Display")
    return evidence


def encode(profile, payload, axml, build_zip):
    xml = axml(manifest_tree(profile))
    return b"".join(build_zip([(MANIFEST, xml, ALIGNMENTS[MANIFEST]),
                               (LIBRARY, payload, ALIGNMENTS[LIBRARY])]))


def assemble(tables, sources, payload, expected_display_digest):
    """Return unsigned bytes in a future isolated launch using verified inputs."""
    profile = profile_from_tables(tables)
    check_display(payload, expected_display_digest)
    functions, attr_ids = reviewed_nodes(sources)
    scope = {"struct": struct, "zlib": zlib, "ATTR_IDS": attr_ids, "ANDROID_NS": ANDROID[:-1],
             "T_REF": 1, "T_STRING": 3, "T_INT_DEC": 16, "T_INT_HEX": 17, "T_BOOL": 18}
    exec(compile(ast.Module(body=functions, type_ignores=[]), "<fixed Boot101 encoders>", "exec"), scope)
    result = encode(profile, payload, scope["axml"], scope["build_zip"])
    check_unsigned(io.BytesIO(result), expected_display_digest)
    return result
