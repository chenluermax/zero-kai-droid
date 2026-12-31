"""Derive the two Thumb host sources for demand-driven AVC movie conversion."""

from hashlib import sha256


PREIMAGES = {
    "hle_movie.c": "d0a9b5b5e13737ff983e22bb0219dc64da693d026dfba2f2137db1e3755fc0d1",
    "movie_avc.c": "1b9201aecc0cd31d7b181ac449fd8d04780e0eb10dc5c855685167baed054fb7",
}
POSTIMAGES = {
    "hle_movie.c": "fd30e475fb058dce884df62e89453b4ca43790b6cd240a7ebb57c1be96cffa05",
    "movie_avc.c": "25f6da2ced7977e7bd308dd7610a02498f93af42ef5054bd4a49dcc868b6dc94",
}

EDITS = {
    "hle_movie.c": (
        ('''typedef struct {
    pthread_mutex_t mu;''',
         '''typedef struct {
    _Atomic unsigned refs;
    uint8_t *pixels;
    int nv12;
} md_owned_picture;

typedef struct {
    pthread_mutex_t mu;'''),
        ('''uint8_t *frm; size_t cap, bytes; } out[MD_NOUT];''',
         '''uint8_t *frm; size_t cap, bytes; md_owned_picture *owned; int acquired; } out[MD_NOUT];'''),
        ('''    unsigned long ncall[24];
} mdec_t;''',
         '''    unsigned long ncall[24];
    int demand;
    unsigned demand_calls;
    pthread_mutex_t demand_mu;
    md_owned_picture *job_picture;
    _Atomic(uint8_t *) rgba_spare;
    _Atomic uint64_t deferred, converted, unread, convert_ns;
    _Atomic uint64_t wrote, write_ns, releases, release_ns, pumps, pump_ns;
} mdec_t;'''),
        ('''static mdec_t *md_of(void **self) { return self ? (mdec_t *)self[1] : NULL; }
''',
         '''static mdec_t *md_of(void **self) { return self ? (mdec_t *)self[1] : NULL; }

static pthread_mutex_t md_entry_mu = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t md_entry_cv = PTHREAD_COND_INITIALIZER;

static mdec_t *md_enter(void **self, int *pinned) {
    pthread_mutex_lock(&md_entry_mu);
    mdec_t *d = md_of(self);
    *pinned = d && d->demand;
    if (*pinned) d->demand_calls++;
    pthread_mutex_unlock(&md_entry_mu);
    return d;
}

static void md_leave(mdec_t *d) {
    pthread_mutex_lock(&md_entry_mu);
    if (!--d->demand_calls) pthread_cond_broadcast(&md_entry_cv);
    pthread_mutex_unlock(&md_entry_mu);
}

static void md_picture_unref(mdec_t *d, md_owned_picture *pic) {
    if (!pic || atomic_fetch_sub_explicit(&pic->refs, 1, memory_order_acq_rel) != 1) return;
    if (pic->nv12) {
        atomic_fetch_add_explicit(&d->unread, 1, memory_order_relaxed);
        free(pic->pixels);
    } else {
        uint8_t *empty = NULL;
        if (!atomic_compare_exchange_strong_explicit(&d->rgba_spare, &empty, pic->pixels,
                                                     memory_order_release, memory_order_relaxed))
            free(pic->pixels);
    }
    free(pic);
}

static void md_picture_detach(mdec_t *d, int slot) {
    md_owned_picture *old = d->out[slot].owned;
    d->out[slot].owned = NULL;
    md_picture_unref(d, old);
}

static void md_picture_publish(mdec_t *d, int slot) {
    if (!d->demand) return;
    md_picture_detach(d, slot);
    d->out[slot].owned = d->job_picture;
    d->job_picture = NULL;
}
'''),
        ('''static int md_avc(mdec_t *d, const uint8_t *p, int n, int slot, int take_only) {''',
         '''#if defined(__ANDROID__) && defined(__aarch64__)
int mavc_take_rgba_owned(mavc *, int, int64_t *, uint8_t **, int *);
void mavc_convert_1080p(const uint8_t *, uint8_t *);
#endif

static int md_avc(mdec_t *d, const uint8_t *p, int n, int slot, int take_only) {'''),
        ('''    if (d->w <= 0 || d->h <= 0) return 0;
    size_t need = (size_t)d->w * d->h * (d->fmt''',
         '''    if (d->w <= 0 || d->h <= 0) return 0;
#if defined(__ANDROID__) && defined(__aarch64__)
    if (d->demand && d->w == 1920 && d->h == 1080) {
        uint8_t *pixels = NULL;
        int nv12 = 0;
        if (!mavc_take_rgba_owned(d->avc, d->jflush, &d->jpts_out, &pixels, &nv12)) return 0;
        if (d->job_picture) die("movie: AVC output already pending");
        md_owned_picture *pic = malloc(sizeof *pic);
        if (!pic) die("movie: AVC picture allocation failed");
        atomic_init(&pic->refs, 1);
        pic->pixels = pixels;
        pic->nv12 = nv12;
        if (nv12) atomic_fetch_add_explicit(&d->deferred, 1, memory_order_relaxed);
        d->job_picture = pic;
        return 1;
    }
#endif
    size_t need = (size_t)d->w * d->h * (d->fmt'''),
        ('''            if (d->avc_drain == 2) { d->out[s].pic = 0;''',
         '''            if (d->avc_drain == 2) { md_picture_publish(d, s); d->out[s].pic = 0;'''),
        ('''            int sep = !left && got && md_eos_empty();
            d->out[s].pic''',
         '''            int sep = !left && got && md_eos_empty();
            md_picture_publish(d, s);
            d->out[s].pic'''),
        ('''        if (ready) { d->out[slot].pic''',
         '''        if (ready) { md_picture_publish(d, slot); d->out[slot].pic'''),
        ('''    pthread_attr_destroy(&a);
    self[1] = d;''',
         '''    pthread_attr_destroy(&a);
#if defined(__ANDROID__) && defined(__aarch64__)
    d->demand = type == MD_TYPE_AVC && fmt == MD_FMT_ABGR && mode == MD_MODE_TEX &&
                getenv("DM_MOVIE_FAST") == NULL;
    if (d->demand && pthread_mutex_init(&d->demand_mu, NULL)) die("movie: AVC get lock initialization failed");
#endif
    atomic_init(&d->rgba_spare, NULL);
    pthread_mutex_lock(&md_entry_mu);
    self[1] = d;
    pthread_mutex_unlock(&md_entry_mu);'''),
        ('''    md_defer_drop(d);
    self[1] = NULL;''',
         '''    md_defer_drop(d);
    pthread_mutex_lock(&md_entry_mu);
    self[1] = NULL;
    while (d->demand_calls) pthread_cond_wait(&md_entry_cv, &md_entry_mu);
    pthread_mutex_unlock(&md_entry_mu);'''),
        ('''    for (int k = 0; k < MD_NOUT; k++) free(d->out[k].frm);''',
         '''    for (int k = 0; k < MD_NOUT; k++) {
        md_picture_detach(d, k);
        free(d->out[k].frm);
    }
    free(atomic_exchange_explicit(&d->rgba_spare, NULL, memory_order_acquire));
    uint64_t deferred = atomic_load(&d->deferred);
    if (deferred) {
        LOG("boot101 movie-demand decoder %p deferred %llu converted %llu unread %llu convert_ms %.3f writes %llu write_ms %.3f releases %llu release_ms %.3f pumps %llu pump_ms %.3f",
            (void *)self, (unsigned long long)deferred,
            (unsigned long long)atomic_load(&d->converted), (unsigned long long)atomic_load(&d->unread),
            atomic_load(&d->convert_ns) / 1e6, (unsigned long long)atomic_load(&d->wrote),
            atomic_load(&d->write_ns) / 1e6, (unsigned long long)atomic_load(&d->releases),
            atomic_load(&d->release_ns) / 1e6, (unsigned long long)atomic_load(&d->pumps),
            atomic_load(&d->pump_ns) / 1e6);
    }
    if (d->demand) pthread_mutex_destroy(&d->demand_mu);'''),
        ('''    for (int i = 0; i < MD_NOUT; i++) { d->out[i].used = 0; if (close) d->out[i].pic = 0; }''',
         '''    for (int i = 0; i < MD_NOUT; i++) {
        d->out[i].used = 0;
        d->out[i].acquired = 0;
        if (close) {
            d->out[i].pic = 0;
            md_picture_detach(d, i);
        }
    }'''),
        ('''    if (got) { d->out[s].pic = 1; d->out[s].pts''',
         '''    if (got) { md_picture_publish(d, s); d->out[s].pic = 1; d->out[s].pts'''),
        ('''        *idx = s; *pts = d->out[s].pts;''',
         '''        if (d->demand) d->out[s].acquired = 1;
        *idx = s; *pts = d->out[s].pts;'''),
        ('''static int md_out_tex(mdec_t *d, int i, void *buf) {''',
         '''static int md_write_owned(mdec_t *d, int slot, void *tex, int tw, int th) {
    pthread_mutex_lock(&d->mu);
    int in_scope = d->w == 1920 && d->h == 1080;
    md_owned_picture *pic = d->out[slot].owned;
    if (pic) atomic_fetch_add_explicit(&pic->refs, 1, memory_order_relaxed);
    pthread_mutex_unlock(&d->mu);

    if (!pic) return in_scope ? 0 : -1;
#if defined(__ANDROID__) && defined(__aarch64__)
    if (pic->nv12) {
        uint8_t *rgba = atomic_exchange_explicit(&d->rgba_spare, NULL, memory_order_acquire);
        if (!rgba) rgba = malloc(1920u * 1080u * 4u);
        if (!rgba) die("movie: AVC RGBA allocation failed");
        uint64_t start = now_ns();
        mavc_convert_1080p(pic->pixels, rgba);
        atomic_fetch_add_explicit(&d->convert_ns, now_ns() - start, memory_order_relaxed);
        atomic_fetch_add_explicit(&d->converted, 1, memory_order_relaxed);
        free(pic->pixels);
        pic->pixels = rgba;
        pic->nv12 = 0;
    }
#endif
    uint64_t start = now_ns();
    nvn_host_write_texture(tex, pic->pixels, tw < 1920 ? tw : 1920, th < 1080 ? th : 1080,
                           1920u * 4u, NULL, NULL);
    atomic_fetch_add_explicit(&d->write_ns, now_ns() - start, memory_order_relaxed);
    atomic_fetch_add_explicit(&d->wrote, 1, memory_order_relaxed);
    md_picture_unref(d, pic);
    return 1;
}

static int md_out_tex(mdec_t *d, int i, void *buf) {'''),
        ('''    int w = d->w < tw ? d->w : tw, h = d->h < th ? d->h : th;
    // No picture (an end-of-stream output): nothing is drawn and the texture keeps the last frame, as the SDK's consumer has no frame to draw. A black frame here flashed at the
    // end of every loop of Big Brain Academy: Brain vs. Brain's activity previews, which read the end-of-stream output's buffer
    if (d->out[i].pic && d->out[i].frm) nvn_host_write_texture(tex, d->out[i].frm, w, h, (size_t)d->w * 4, NULL, NULL);''',
         '''    int pic = d->demand ? md_write_owned(d, i, tex, tw, th) : -1;
    if (pic < 0) {
        int w = d->w < tw ? d->w : tw, h = d->h < th ? d->h : th;
        pic = d->out[i].pic;
        if (pic && d->out[i].frm) nvn_host_write_texture(tex, d->out[i].frm, w, h, (size_t)d->w * 4, NULL, NULL);
    }'''),
        ('''i, tex, tw, th, f, d->out[i].pic ?''',
         '''i, tex, tw, th, f, pic ?'''),
        ('''HLE_FORCE("_ZN5movie7Decoder15GetOutputBufferEiPNS_6BufferE", "movie decoder: get a frame", int, h_movie_GetOut, void **self, int i, void *buf) {
    mdec_t *d = md_of(self); if (!d) return 0x1000;''',
         '''static int md_get_out(mdec_t *d, int i, void *buf) {'''),
        ('''HLE_FORCE("_ZN5movie7Decoder15GetOutputBufferEiPNS_6BufferEPNS_9MediaDataE", "movie decoder: get a frame with its format", int, h_movie_GetOutFmt, void **self, int i, void *buf, void *md) {
    mdec_t *d = md_of(self); if (!d) return 0x1000;
    if (md) md_format(d, md);
    return h_movie_GetOut(self, i, buf);
}''',
         '''static int md_get(void **self, int i, void *buf, void *md) {
    int pinned;
    mdec_t *d = md_enter(self, &pinned);
    if (!d) return 0x1000;
    if (pinned) pthread_mutex_lock(&d->demand_mu);
    if (md) md_format(d, md);
    int ret = md_get_out(d, i, buf);
    if (pinned) {
        pthread_mutex_unlock(&d->demand_mu);
        md_leave(d);
    }
    return ret;
}

HLE_FORCE("_ZN5movie7Decoder15GetOutputBufferEiPNS_6BufferE", "movie decoder: get a frame", int, h_movie_GetOut, void **self, int i, void *buf) {
    return md_get(self, i, buf, NULL);
}
HLE_FORCE("_ZN5movie7Decoder15GetOutputBufferEiPNS_6BufferEPNS_9MediaDataE", "movie decoder: get a frame with its format", int, h_movie_GetOutFmt, void **self, int i, void *buf, void *md) {
    return md_get(self, i, buf, md);
}'''),
        ('''    mdec_t *d = md_of(self); if (!d) return 0x1000;
    if (i < 0 || i >= d->nout) return 0x100b;
    pthread_mutex_lock(&d->mu);
    d->out[i].used = 0; d->out[i].pic = 0;''',
         '''    int pinned;
    mdec_t *d = md_enter(self, &pinned); if (!d) return 0x1000;
    if (i < 0 || i >= d->nout) {
        if (pinned) md_leave(d);
        return 0x100b;
    }
    uint64_t start = pinned ? now_ns() : 0;
    pthread_mutex_lock(&d->mu);
    if (pinned && d->out[i].used && !d->out[i].acquired) {
        pthread_mutex_unlock(&d->mu);
        md_leave(d);
        return 0x100b;
    }
    d->out[i].used = 0; d->out[i].pic = 0;
    d->out[i].acquired = 0;
    md_picture_detach(d, i);'''),
        ('''    if (queued || drain) md_pump(d);
    return 0;
}''',
         '''    if (queued || drain) {
        uint64_t pump_start = pinned ? now_ns() : 0;
        md_pump(d);
        if (pinned) {
            atomic_fetch_add_explicit(&d->pump_ns, now_ns() - pump_start, memory_order_relaxed);
            atomic_fetch_add_explicit(&d->pumps, 1, memory_order_relaxed);
        }
    }
    if (pinned) {
        atomic_fetch_add_explicit(&d->release_ns, now_ns() - start, memory_order_relaxed);
        atomic_fetch_add_explicit(&d->releases, 1, memory_order_relaxed);
        md_leave(d);
    }
    return 0;
}'''),
    ),
    "movie_avc.c": (
        ('''int mavc_take(mavc *a, int flush, uint8_t *dst, int w, int h, int64_t *pts_us) {''',
         '''static int take_picture(mavc *a, int flush, uint8_t *dst, int w, int h, int64_t *pts_us,
                        uint8_t **owned, int *nv12) {'''),
        ('''    const uint8_t *uv = pic + (size_t)pw * ph;
    if (a->rgba) nv12_rgba''',
         '''    if (owned) {
        if (pw == w && ph == h && standard == 1 && !full) {
            *owned = pic;
            *nv12 = 1;
            return 1;
        }
        dst = malloc((size_t)w * h * 4);
        if (!dst) die("movie: AVC RGBA allocation failed");
        *owned = dst;
        *nv12 = 0;
    }
    const uint8_t *uv = pic + (size_t)pw * ph;
    if (a->rgba) nv12_rgba'''),
        ('''    free(pic);
    return 1;
}
''',
         '''    free(pic);
    return 1;
}

int mavc_take(mavc *a, int flush, uint8_t *dst, int w, int h, int64_t *pts_us) {
    return take_picture(a, flush, dst, w, h, pts_us, NULL, NULL);
}

int mavc_take_rgba_owned(mavc *a, int flush, int64_t *pts_us, uint8_t **owned, int *nv12) {
    return take_picture(a, flush, NULL, 1920, 1080, pts_us, owned, nv12);
}

void mavc_convert_1080p(const uint8_t *nv12, uint8_t *rgba) {
    nv12_rgba(nv12, nv12 + 1920 * 1080, 1920, 1080, rgba, 1920, 1080, 1, 0);
}
'''),
        ('''    static int fast_mode = FAST_UNCHECKED;
    if (fast_mode == FAST_UNCHECKED) {
        const char *e = getenv("DM_MOVIE_FAST");
        fast_mode = !e ? FAST_AUTO : !strcmp(e, "1") ? FAST_ON : FAST_OFF;
    }
    const int fast = fast_mode == FAST_ON ||
        (fast_mode == FAST_AUTO''',
         '''    static _Atomic int cached_mode = FAST_UNCHECKED;
    int fast_mode = atomic_load_explicit(&cached_mode, memory_order_relaxed);
    if (fast_mode == FAST_UNCHECKED) {
        const char *e = getenv("DM_MOVIE_FAST");
        int mode = !e ? FAST_AUTO : !strcmp(e, "1") ? FAST_ON : FAST_OFF;
        if (atomic_compare_exchange_strong_explicit(&cached_mode, &fast_mode, mode,
                                                    memory_order_relaxed, memory_order_relaxed))
            fast_mode = mode;
    }
    const int fast = fast_mode == FAST_ON ||
        (fast_mode == FAST_AUTO'''),
    ),
}


def apply(tree: dict[str, bytes]) -> dict[str, bytes]:
    if type(tree) is not dict:
        raise ValueError("run-thumb01 movie preimage tree must be a dict")
    for name, expected in PREIMAGES.items():
        source = tree.get(name)
        if type(source) is not bytes or sha256(source).hexdigest() != expected:
            raise ValueError(f"run-thumb01 {name} preimage mismatch")

    revised = {}
    for name, changes in EDITS.items():
        source = tree[name]
        for original, replacement in changes:
            anchor = original.encode()
            if source.count(anchor) != 1:
                raise ValueError(f"{name} movie-demand anchor must be unique")
            source = source.replace(anchor, replacement.encode(), 1)
        if sha256(source).hexdigest() != POSTIMAGES[name]:
            raise ValueError(f"{name} movie-demand postimage mismatch")
        revised[name] = source
    return revised
