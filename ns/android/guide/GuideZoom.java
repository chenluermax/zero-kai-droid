package org.nx2a.guide;

final class GuideZoom {
    private int width;
    private int height;
    private float fitWidth;
    private float fitHeight;
    private float scale = 1;
    private float left;
    private float top;

    static int sampleSize(int width, int height, boolean full) {
        if (width < 32 || height < 32 || width > 8192 || height > 8192
                || (long) width * height > (16 << 20)) {
            return 0;
        }
        int limit = full ? 4096 : 800;
        int pixels = full ? 4 << 20 : 512 << 10;
        int sample = 1;
        while (width > limit || height > limit || width * height > pixels) {
            width = (width + 1) / 2;
            height = (height + 1) / 2;
            sample *= 2;
        }
        return sample;
    }

    void layout(int width, int height, int pictureWidth, int pictureHeight) {
        this.width = width;
        this.height = height;
        float ratio = Math.min((float) width / pictureWidth, (float) height / pictureHeight);
        fitWidth = ratio * pictureWidth;
        fitHeight = ratio * pictureHeight;
        reset();
    }

    void reset() {
        scale = 1;
        left = (width - fitWidth) / 2;
        top = (height - fitHeight) / 2;
    }

    void zoom(float factor, float focusX, float focusY) {
        if (!Float.isFinite(factor) || factor <= 0 || !Float.isFinite(focusX) || !Float.isFinite(focusY)) return;
        float next = Math.max(1, Math.min(scale * factor, 8));
        float change = next / scale;
        scale = next;
        left = clamp(focusX + (left - focusX) * change, width, fitWidth * scale);
        top = clamp(focusY + (top - focusY) * change, height, fitHeight * scale);
    }

    void pan(float deltaX, float deltaY) {
        if (!Float.isFinite(deltaX) || !Float.isFinite(deltaY)) return;
        left = clamp(left + deltaX, width, fitWidth * scale);
        top = clamp(top + deltaY, height, fitHeight * scale);
    }

    private static float clamp(float value, int viewport, float size) {
        float gap = viewport - size;
        return gap >= 0 ? gap / 2 : Math.max(gap, Math.min(value, 0));
    }

    float left() { return left; }
    float top() { return top; }
    float right() { return left + fitWidth * scale; }
    float bottom() { return top + fitHeight * scale; }
    float scale() { return scale; }
}
