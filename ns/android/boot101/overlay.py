"""Derive the first-screen window host from exactly the audited edb8b502 files."""

import hashlib
from pathlib import Path


PREFIX = Path("nxnative/dm")
PREIMAGES = {
    "android/front_android.c": "484b6813a80117366d4e3b0024933b4998a1f0be566a20acbeebe69d05cf7d0e",
    "android/overlay_layout.h": "10e29280e2a27418a8308b01595472dd4377676a86c80e4a9f673235ca273a19",
    "android/gfx_vk_exec_render_cond.inc": "53c0dd1361fdfe26c77af5743c2500b10a212dc223c4e99d8e0d1fb30ba0ebe4",
    "android/gfx_vk_pipeline_cache.inc": "f1d4d0fea97372bffd521f720b2f1e4ec47acc4e1613ca3976c3d54471dacd71",
    "android/gfx_vk_shader.c": "44218042b3d23067029b6d67c9701cdda4800cdb38bd204227d932c803ba8a9c",
    "host/hle_glslc.c": "184593626be1b6238784fdd35746548d330aeb5c7655c9b100a2976bae3480c8",
    "host/hle_hid.c": "f43b7bc1847bef6748e88cee135da47a6521181bda470670cdd9c3534c355a6c",
    "host/hle_ldn.c": "4806e10c52c7f96ab00098bfca1c0c77c1bc2d60c38b91804066b028ffdeb423",
}


def replace(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"expected one edit anchor: {before[:100]!r}")
    return text.replace(before, after, 1)


def between(text, start, end, after=""):
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError(f"expected unique range: {start!r} to {end!r}")
    lo = text.index(start)
    hi = text.index(end, lo + len(start))
    return text[:lo] + after + text[hi:]


def front(text):
    text = replace(text,
                   "RomFS/ (or env.txt's DM_ROMFS: romfs_readable), shaders.dmsv; env.txt = KEY=VALUE switches;",
                   "RomFS/, shaders.dmsv;")
    text = replace(text, '#include "locale_android.h"\n', "")
    text = replace(text, "g_set_overlay = 1, g_set_rumble = 1, g_set_fps",
                   "g_set_overlay = 1, g_set_rumble, g_set_fps")
    text = replace(text, ' else if (sscanf(line, "rumble=%d", &v) == 1) atomic_store(&g_set_rumble, v != 0);', "")
    text = between(text, "    else if (item == OVM_RUMBLE)", "    else if (item == OVM_FPS)")
    text = replace(text, "void dm_haptics_android_start(ANativeActivity *act, int on); ", "")
    text = between(text, "    else if (item == OVM_EXPORT)", "    else if (item == OVM_AUDIO)")
    text = between(text, "static void env_file(", "static const char *prop(")
    text = between(text, "static void select_game_language(",
                   '__attribute__((visibility("default"))) void ANativeActivity_onCreate', r"""static int boot101_emulated_files(ANativeActivity *act) {
    JNIEnv *env = act->env;
    if (!act->externalDataPath || !*act->externalDataPath) return 0;
    if ((*env)->PushLocalFrame(env, 6) != JNI_OK) { jx(env); return 0; }
    int ok = 0;
    do {
        jclass file = (*env)->FindClass(env, "java/io/File");
        if (jx(env) || !file) break;
        jmethodID ctor = (*env)->GetMethodID(env, file, "<init>", "(Ljava/lang/String;)V");
        if (jx(env) || !ctor) break;
        jstring path = (*env)->NewStringUTF(env, act->externalDataPath);
        if (jx(env) || !path) break;
        jobject dir = (*env)->NewObject(env, file, ctor, path);
        if (jx(env) || !dir) break;
        jclass storage = (*env)->FindClass(env, "android/os/Environment");
        if (jx(env) || !storage) break;
        jmethodID query = (*env)->GetStaticMethodID(env, storage, "isExternalStorageEmulated", "(Ljava/io/File;)Z");
        if (jx(env) || !query) break;
        ok = (*env)->CallStaticBooleanMethod(env, storage, query, dir);
        if (jx(env)) ok = 0;
        jmethodID removable = (*env)->GetStaticMethodID(env, storage, "isExternalStorageRemovable", "(Ljava/io/File;)Z");
        if (jx(env) || !removable) { ok = 0; break; }
        jboolean is_removable = (*env)->CallStaticBooleanMethod(env, storage, removable, dir);
        if (jx(env) || is_removable) ok = 0;
    } while (0);
    (*env)->PopLocalFrame(env, NULL);
    return ok;
}

static int boot101_reset_settings(void) {
    extern char **environ;
    for (char **entry = environ; entry && *entry; ) {
        if (strncmp(*entry, "DM_", 3)) { ++entry; continue; }
        const char *end = strchr(*entry, '=');
        if (!end) return -1;
        char *name = strndup(*entry, (size_t)(end - *entry));
        if (!name) return -1;
        int rc = unsetenv(name);
        free(name);
        if (rc) return -1;
        entry = environ;
    }
    return 0;
}

static int boot101_directory(const char *path) {
    struct stat st;
    return !lstat(path, &st) && S_ISDIR(st.st_mode) && !access(path, R_OK | X_OK);
}

static int boot101_private_dir(const char *root, const char *name, const char *setting) {
    char path[700];
    int path_length = snprintf(path, sizeof path, "%s/%s", root, name);
    if (path_length < 0 || (size_t)path_length >= sizeof path) return -1;
    if (mkdir(path, 0700) && errno != EEXIST) return -1;
    if (!boot101_directory(path) || access(path, W_OK)) return -1;
    return setenv(setting, path, 1);
}

""")
    text = replace(text, "{ (void)a; g_queue = q; while (!g_ilooper)",
                   "{ (void)a; if (g_quit) return; g_queue = q; while (!g_ilooper)")
    text = replace(text, "{ (void)a; AInputQueue_detachLooper(q); g_queue = NULL; }",
                   "{ (void)a; if (g_queue != q) return; AInputQueue_detachLooper(q); g_queue = NULL; }")
    text = replace(text,
                   "    snprintf(g_root, sizeof g_root, \"%s\", act->externalDataPath ? act->externalDataPath : act->internalDataPath);",
                   """    if (!boot101_emulated_files(act) || strlen(act->externalDataPath) >= sizeof g_root ||
        !boot101_directory(act->externalDataPath) || !act->internalDataPath ||
        !boot101_directory(act->internalDataPath)) {
        __android_log_print(ANDROID_LOG_ERROR, "dmhost", "Boot101 requires the package's default emulated files directory and private data directory");
        g_quit = 1;
        return;
    }
    snprintf(g_root, sizeof g_root, "%s", act->externalDataPath);""")
    text = between(text, '    setenv("DM_ROOT", g_root, 1);', "    g_vm = act->vm;", """    if (boot101_reset_settings() ||
        setenv("DM_ROOT", g_root, 1) || setenv("DM_LANG", "zh-Hant", 1) || setenv("DM_AUDIO", "0", 1) ||
        boot101_private_dir(act->internalDataPath, "save", "DM_SAVE") ||
        boot101_private_dir(act->internalDataPath, "temp", "DM_TEMP")) {
        LOG("[RED] Boot101: could not configure fixed settings and private save/temp");
        g_quit = 1;
        return;
    }
    snprintf(p, sizeof p, "%s/RomFS", g_root);
    if (!boot101_directory(p) || setenv("DM_ROMFS", p, 1)) {
        LOG("[RED] Boot101: the package RomFS directory is unavailable: %s", p);
        g_quit = 1;
        return;
    }
    snprintf(p, sizeof p, "%s/shaders.dmsv", g_root);
    if (setenv("DM_VK_SHADERS", p, 1)) { LOG("[RED] Boot101: could not set the shader bundle path"); g_quit = 1; return; }
    settings_load();
""")
    return replace(text, "    pthread_t t; pthread_create(&t, NULL, input_thread, NULL); pthread_detach(t);",
                   """    pthread_t t;
    if (pthread_create(&t, NULL, input_thread, NULL)) { LOG("[RED] Boot101: cannot start the input thread"); g_quit = 1; return; }
    pthread_detach(t);""")


def revised_sources(source):
    edits = {}
    for name, digest in PREIMAGES.items():
        relative = PREFIX / name
        path = source / relative
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError(f"invalid preimage path: {relative}")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"preimage drift: {relative}")
        text = raw.decode("utf-8")
        if name == "android/front_android.c":
            updated = front(text)
        elif name == "android/overlay_layout.h":
            updated = replace(text, "OVM_MODE, OVM_EXPORT, OVM_IMPORT, OVM_EXTERNAL_SIZE",
                              "OVM_MODE, OVM_EXTERNAL_SIZE, -1, -1")
            updated = replace(updated, "OVM_ZONE, OVM_RUMBLE, OVM_PAD, OVM_AUDIO, -1",
                              "OVM_ZONE, OVM_PAD, OVM_AUDIO, -1, -1")
        # The cache, shader, GLSLC and LAN changes use the same gates as n2/n2h.patch.
        elif name == "android/gfx_vk_pipeline_cache.inc":
            updated = between(text, "static void pcache_path(void) {", "static size_t pcache_load(void)",
                              "static void pcache_path(void) {\n    g_pcache_path[0] = 0;\n}\n")
        elif name == "android/gfx_vk_shader.c":
            updated = between(text, "// Run-time capture:", "static VkShaderStageFlags stage_flag(",
                              'void vk_shader_missing(uint64_t key) {\n'
                              '    VKLOG("[RED] shader %016llx is not in the bundle; Android capture is disabled",\n'
                              '          (unsigned long long)key);\n}\n')
        elif name == "android/gfx_vk_exec_render_cond.inc":
            updated = replace(text, "prewarm_start(); cskip_load(); compute_warm_start();",
                              "compute_warm_start();")
        elif name == "host/hle_glslc.c":
            updated = replace(text, "static void capture(", "#ifndef DM_ANDROID\nstatic void capture(")
            updated = replace(updated, "// The GPU code version", "#endif\n\n// The GPU code version")
            updated = replace(updated, "    if (ok) capture(obj);",
                              "#ifndef DM_ANDROID\n    if (ok) capture(obj);\n#endif")
        elif name == "host/hle_hid.c":
            updated = replace(text, "    ctl_start();\n",
                              "#ifndef DM_ANDROID\n    ctl_start();\n#endif\n")
        else:
            updated = between(text, "int dm_lan_on(void) {", "// The pause menu's Multiplayer tab holds",
                              """int dm_lan_on(void) {
#ifdef DM_ANDROID
    return 0;
#else
    static int on = -1;
    if (on < 0) {
        const char *e = getenv("DM_LAN");
        on = e && *e == '1';
        if (on) LOG("[lan] local play over the LAN is on (DM_LAN=1; Local Play in the pause menu)");
    }
    return on;
#endif
}
""")
        edits[relative] = (raw, updated.encode("utf-8"))
    return edits
