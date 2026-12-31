"""Check a locked aapt2 xmltree dump of the N2 single-NativeActivity manifest."""

from dataclasses import dataclass, field
import hashlib
import json
import re

from profile import SHA256, require

ANDROID_URI = "http://schemas.android.com/apk/res/android"
ANDROID = ANDROID_URI + ":"
AAPT2_SHA256 = "760aa057e89e3940c3e944e6bec61eda864ade42fd9c0a3113735e329657705f"
NATIVE = "native"
STORAGE_BRIDGE = "storage-bridge-v1"
DELIVERY_MODES = (NATIVE, STORAGE_BRIDGE)
FORBIDDEN = {
    "INTERNET", "ACCESS_NETWORK_STATE", "ACCESS_WIFI_STATE", "CHANGE_WIFI_MULTICAST_STATE",
    "MANAGE_EXTERNAL_STORAGE", "READ_EXTERNAL_STORAGE",
}
PERMISSIONS = {"uses-permission", "uses-permission-sdk-23", "uses-permission-sdk-m"}
ELEMENT = re.compile(r"( +)E: ([A-Za-z][A-Za-z0-9_-]*) \(line=(\d+)\)")
ATTRIBUTE = re.compile(r"( +)A: ([^=( ]+)(?:\((0x[0-9a-f]+)\))?=(.+)")
NAMESPACE = re.compile(r"N: android=" + re.escape(ANDROID_URI) + r" \(line=\d+\)")
CHILDREN = {
    "manifest": {"uses-sdk", "application", *PERMISSIONS},
    "application": {"activity"},
    "activity": {"meta-data", "intent-filter"},
    "intent-filter": {"action", "category"},
}
ATTRIBUTES = {
    "manifest": {"package", "versionCode", "versionName"},
    "uses-sdk": {"minSdkVersion", "targetSdkVersion"},
    "application": {"label", "hasCode", "debuggable", "isGame", "extractNativeLibs", "appCategory",
                    "enableOnBackInvokedCallback", "usesCleartextTraffic", "allowBackup",
                    "requestLegacyExternalStorage"},
    "activity": {"name", "exported", "screenOrientation", "configChanges"},
    "meta-data": {"name", "value"},
    "intent-filter": set(),
    "action": {"name"},
    "category": {"name"},
    **{name: {"name", "maxSdkVersion"} for name in PERMISSIONS},
}
RESOURCE_IDS = {
    "name": 0x01010003, "value": 0x01010024, "hasCode": 0x0101000C,
    "debuggable": 0x0101000F, "exported": 0x01010010, "screenOrientation": 0x0101001E,
    "minSdkVersion": 0x0101020C, "targetSdkVersion": 0x01010270, "maxSdkVersion": 0x01010271,
    "extractNativeLibs": 0x010104EA, "requestLegacyExternalStorage": 0x01010603,
    "allowBackup": 0x01010280, "usesCleartextTraffic": 0x010104EC,
}

@dataclass
class Node:
    tag: str
    line: int
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    @property
    def location(self):
        return f"{self.tag}:line {self.line}"

    def attr(self, name, *, android=True):
        return self.attrs.get((ANDROID if android else "") + name)

def scalar(text, location):
    if text in {"true", "false"}:
        return text == "true"
    if re.fullmatch(r"-?(?:0|[1-9][0-9]{0,19})|0x[0-9a-f]{1,16}", text):
        return int(text, 16 if text.startswith("0x") else 10)
    if text.startswith('"'):
        try:
            value, end = json.JSONDecoder().raw_decode(text)
            rest = text[end:]
            if not rest:
                return value
            if rest.startswith(" (Raw: ") and rest.endswith(")"):
                raw_value = json.loads(rest[7:-1])
                if type(raw_value) is str and raw_value == value:
                    return value
        except ValueError:
            pass
    require(False, "xmltree_value", location, "expected an unambiguous string, integer or boolean")

def parse_xmltree(data):
    nodes = []
    stack = []
    namespace = False
    for number, line in enumerate(data.decode("utf-8").splitlines(), 1):
        location = f"xmltree:{number}"
        if not line.strip():
            continue
        if NAMESPACE.fullmatch(line):
            require(not namespace and not nodes, "xmltree_namespace", location, "unexpected namespace placement")
            namespace = True
        elif element := ELEMENT.fullmatch(line):
            indent, tag = len(element[1]), element[2]
            while stack and stack[-1][0] >= indent:
                stack.pop()
            want_indent = stack[-1][0] + 4 if stack else 2
            require(indent == want_indent, "xmltree_nesting", location, "unexpected element indentation")
            node = Node(tag, int(element[3]))
            (stack[-1][1].children if stack else nodes).append(node)
            stack.append((indent, node))
        elif attribute := ATTRIBUTE.fullmatch(line):
            indent, name, rid, value = attribute.groups()
            indent = len(indent)
            require(stack and stack[-1][0] + 2 == indent, "xmltree_nesting", location, "attribute outside its element")
            node = stack[-1][1]
            require(not node.children, "xmltree_attribute", location, "attribute appears after children")
            if name.startswith("android:"):
                name = ANDROID + name[8:]
            local = name.removeprefix(ANDROID)
            if local in RESOURCE_IDS and name.startswith(ANDROID):
                require(rid is not None and int(rid, 16) == RESOURCE_IDS[local], "xmltree_resource_id", location,
                        f"unexpected Android resource id for {local}")
            require(name not in node.attrs, "xmltree_duplicate_attribute", location, name)
            node.attrs[name] = scalar(value, location)
        else:
            require(False, "xmltree_syntax", location, "unrecognized aapt2 xmltree record")
    require(namespace and len(nodes) == 1 and nodes[0].tag == "manifest", "xmltree_root", "manifest",
            "expected one manifest with the Android namespace")
    return nodes[0]

def check_binding(receipt, dump, expected_apk):
    fields = {"schema_version", "apk_sha256", "dump_sha256", "decoder_sha256", "decoder_exit_code"}
    require(type(receipt) is dict and receipt.keys() == fields and type(receipt["schema_version"]) is int
            and receipt["schema_version"] == 1, "manifest_receipt", "receipt", "unexpected manifest receipt schema")
    require(SHA256.fullmatch(expected_apk) is not None and receipt["apk_sha256"] == expected_apk,
            "manifest_apk_digest", "receipt.apk_sha256", "does not match the independently supplied APK digest")
    require(receipt["dump_sha256"] == hashlib.sha256(dump).hexdigest(),
            "manifest_dump_digest", "receipt.dump_sha256", "decoded text digest differs")
    require(receipt["decoder_sha256"] == AAPT2_SHA256 and type(receipt["decoder_exit_code"]) is int
            and receipt["decoder_exit_code"] == 0, "manifest_decoder", "receipt", "expected successful locked aapt2")

def check_manifest(data, package, *, mode=NATIVE):
    require(mode in DELIVERY_MODES, "manifest_mode", "mode", "expected an explicit supported delivery policy")
    root = parse_xmltree(data)
    issues = []
    permissions = []
    requested = set()

    def issue(code, location, detail):
        issues.append({"code": code, "location": location, "detail": detail})

    def visit(node):
        for key, value in node.attrs.items():
            if key == ANDROID + "requestLegacyExternalStorage":
                issue("legacy_storage_attribute", node.location + ":android:requestLegacyExternalStorage",
                      "remove the attribute entirely")
            elif key in {ANDROID + "usesCleartextTraffic", ANDROID + "allowBackup"} and value is not False:
                issue("unsafe_application_attribute", node.location + ":" + key.removeprefix(ANDROID), "expected false")
            local = key.removeprefix(ANDROID)
            expected_name = "package" if local == "package" else ANDROID + local
            if local not in ATTRIBUTES.get(node.tag, set()) or key != expected_name:
                issue("unreviewed_attribute", node.location, key)
        if node.tag.startswith("uses-permission"):
            name = node.attr("name")
            maximum = node.attr("maxSdkVersion")
            if type(name) is not str:
                issue("permission_name", node.location, "expected literal android:name")
            else:
                permissions.append({"element": node.tag, "name": name, "max_sdk": maximum})
                if name.removeprefix("android.permission.") in FORBIDDEN:
                    issue("forbidden_permission", node.location + ":android:name", name)
                elif name != "android.permission.VIBRATE":
                    issue("unreviewed_permission", node.location + ":android:name", name)
                if name in requested:
                    issue("duplicate_permission", node.location + ":android:name", name)
                requested.add(name)
        for child in node.children:
            if child.tag not in CHILDREN.get(node.tag, set()):
                issue("unreviewed_element", child.location, f"unexpected child of {node.tag}")
            visit(child)

    def only(node, tag):
        children = [child for child in node.children if child.tag == tag]
        if len(children) != 1:
            issue("manifest_cardinality", node.location, f"expected exactly one {tag}")
            return Node(tag, node.line)
        return children[0]

    def expected(node, name, want, *, android=True):
        actual = node.attr(name, android=android)
        if type(actual) is not type(want) or actual != want:
            field_name = ("android:" if android else "") + name
            issue("unexpected_manifest_value", node.location + ":" + field_name, f"expected {want!r}")

    visit(root)
    expected(root, "package", package, android=False)
    sdk = only(root, "uses-sdk")
    bridge = mode == STORAGE_BRIDGE
    expected(sdk, "minSdkVersion", 31 if bridge else 29)
    expected(sdk, "targetSdkVersion", 36)
    app = only(root, "application")
    expected(app, "hasCode", bridge)
    expected(app, "debuggable", False)
    if bridge and app.attr("allowBackup") is None:
        issue("backup_not_disabled", app.location + ":android:allowBackup", "expected explicit false")
    extracted = app.attr("extractNativeLibs")
    if type(extracted) is not bool:
        issue("native_library_extraction", app.location + ":android:extractNativeLibs", "expected an explicit boolean")
    launcher = only(app, "activity")
    expected(launcher, "name", "android.app.NativeActivity")
    expected(launcher, "exported", True)
    expected(launcher, "screenOrientation", 6)
    lib = only(launcher, "meta-data")
    expected(lib, "name", "android.app.lib_name")
    expected(lib, "value", "dmhost")
    intent = only(launcher, "intent-filter")
    expected(only(intent, "action"), "name", "android.intent.action.MAIN")
    expected(only(intent, "category"), "name", "android.intent.category.LAUNCHER")
    return {"mode": mode, "package": root.attr("package", android=False), "permissions": permissions,
            "min_sdk": sdk.attr("minSdkVersion"), "has_code": app.attr("hasCode"),
            "allow_backup": app.attr("allowBackup"),
            "request_legacy_storage_present": ANDROID + "requestLegacyExternalStorage" in app.attrs,
            "extract_native_libs": extracted, "budget_full_extracted_library_copy": True,
            "policy_issues": issues}
