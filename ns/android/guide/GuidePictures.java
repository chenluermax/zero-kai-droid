package org.nx2a.guide;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.content.res.AssetManager;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import android.os.Process;
import android.util.LruCache;
import android.view.GestureDetector;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.DataInputStream;
import java.io.IOException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.function.Consumer;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;

final class GuidePictures {
    private final FrameLayout reader;
    private final AssetManager assets;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final LruCache<String, Bitmap> previews = new LruCache<String, Bitmap>(6 << 20) {
        @Override protected int sizeOf(String key, Bitmap bitmap) {
            return bitmap.getAllocationByteCount();
        }
    };
    private HandlerThread thread;
    private Handler work;
    private volatile boolean closed;
    private LinearLayout viewer;
    private Request fullRequest;

    GuidePictures(FrameLayout reader) {
        this.reader = reader;
        assets = reader.getContext().getAssets();
        reader.setMotionEventSplittingEnabled(false);
    }

    View bind(View recycled, String text, int fontSize) {
        Preview preview = recycled instanceof Preview ? (Preview) recycled : new Preview(reader.getContext());
        preview.bind(text.substring(0, 64), text.substring(65), fontSize);
        return preview;
    }

    private int dp(int value) {
        return Math.round(value * reader.getResources().getDisplayMetrics().density);
    }

    private RippleDrawable feedback(int color) {
        return new RippleDrawable(ColorStateList.valueOf(0x5545B8AC), new ColorDrawable(color), null);
    }

    private final class Preview extends LinearLayout {
        private final ImageView image;
        private final TextView label;
        private String key;
        private String caption;
        private Request request;

        Preview(Context context) {
            super(context);
            setOrientation(VERTICAL);
            setPadding(dp(16), dp(6), dp(16), dp(6));
            setBackground(feedback(0xff131e2d));
            image = new ImageView(context);
            image.setScaleType(ImageView.ScaleType.FIT_CENTER);
            int height = Math.min(dp(220), getResources().getDisplayMetrics().heightPixels / 2);
            addView(image, MATCH_PARENT, height);
            label = new TextView(context);
            label.setGravity(Gravity.CENTER);
            label.setTextColor(0xffb4e7e2);
            label.setPadding(dp(4), dp(6), dp(4), dp(4));
            addView(label, MATCH_PARENT, WRAP_CONTENT);
            setOnClickListener(clicked -> open(key, caption));
            setFocusable(false);
        }

        void bind(String next, String description, int fontSize) {
            clear();
            key = next;
            caption = description;
            label.setTextSize(Math.max(16, fontSize - 2));
            label.setText(caption + "  ·  点按放大");
            if (isAttachedToWindow()) load();
        }

        private void load() {
            if (closed || key == null || request != null) return;
            Bitmap existing = previews.get(key);
            if (existing != null) {
                image.setImageBitmap(existing);
                return;
            }
            request = new Request(key, false, bitmap -> {
                if (bitmap == null) {
                    label.setText(caption + "  ·  暂时无法预览");
                } else {
                    previews.put(key, bitmap);
                    image.setImageBitmap(bitmap);
                }
            });
        }

        private void clear() {
            if (request != null) request.cancel();
            request = null;
            image.setImageDrawable(null);
        }

        @Override protected void onAttachedToWindow() {
            super.onAttachedToWindow();
            load();
        }

        @Override protected void onDetachedFromWindow() {
            clear();
            super.onDetachedFromWindow();
        }
    }

    private final class Request implements Runnable {
        private final String key;
        private final boolean full;
        private final Consumer<Bitmap> receive;
        private volatile boolean cancelled;

        Request(String key, boolean full, Consumer<Bitmap> receive) {
            this.key = key;
            this.full = full;
            this.receive = receive;
            if (work == null) {
                thread = new HandlerThread("GuidePictures", Process.THREAD_PRIORITY_BACKGROUND);
                thread.start();
                work = new Handler(thread.getLooper());
            }
            if (full) work.postAtFrontOfQueue(this);
            else work.post(this);
        }

        void cancel() {
            cancelled = true;
            work.removeCallbacks(this);
        }

        @Override public void run() {
            if (closed || cancelled) return;
            Bitmap result = decode();
            if (!closed && !cancelled) {
                main.post(() -> {
                    if (!closed && !cancelled) receive.accept(result);
                });
            }
        }

        private Bitmap decode() {
            try (AssetFileDescriptor file = assets.openFd("guide/pictures/" + key)) {
                long size = file.getLength();
                if (size < 1 || size > (4 << 20)) return null;
                byte[] encoded = new byte[(int) size];
                try (DataInputStream input = new DataInputStream(file.createInputStream())) {
                    input.readFully(encoded);
                }
                if (!key.equals(GuideBook.hex(MessageDigest.getInstance("SHA-256").digest(encoded)))) return null;
                BitmapFactory.Options settings = new BitmapFactory.Options();
                settings.inJustDecodeBounds = true;
                BitmapFactory.decodeByteArray(encoded, 0, encoded.length, settings);
                settings.inSampleSize = GuideZoom.sampleSize(settings.outWidth, settings.outHeight, full);
                if (closed || cancelled || settings.inSampleSize == 0) return null;
                settings.inJustDecodeBounds = false;
                settings.inScaled = false;
                settings.inPreferredConfig = Bitmap.Config.ARGB_8888;
                return BitmapFactory.decodeByteArray(encoded, 0, encoded.length, settings);
            } catch (IOException | NoSuchAlgorithmException | RuntimeException | OutOfMemoryError unavailable) {
                return null;
            }
        }
    }

    private void open(String key, String caption) {
        if (closed || viewer != null) return;
        Context context = reader.getContext();
        viewer = new LinearLayout(context);
        viewer.setOrientation(LinearLayout.VERTICAL);
        viewer.setBackgroundColor(0xff090f17);
        viewer.setClickable(true);
        viewer.setMotionEventSplittingEnabled(false);
        FrameLayout area = new FrameLayout(context);
        area.setMotionEventSplittingEnabled(false);
        viewer.addView(area, new LinearLayout.LayoutParams(MATCH_PARENT, 0, 1));
        ZoomView picture = new ZoomView(context);
        picture.setContentDescription(caption + "，双指缩放，单指移动");
        area.addView(picture, MATCH_PARENT, MATCH_PARENT);
        TextView message = new TextView(context);
        message.setText("正在载入大图…");
        message.setTextColor(0xfff4f8fc);
        message.setTextSize(18);
        message.setGravity(Gravity.CENTER);
        area.addView(message, MATCH_PARENT, MATCH_PARENT);
        LinearLayout controls = new LinearLayout(context);
        controls.setPadding(dp(6), dp(5), dp(6), dp(5));
        controls.setMotionEventSplittingEnabled(false);
        viewer.addView(controls, MATCH_PARENT, WRAP_CONTENT);
        button(controls, "−", "缩小", () -> picture.zoom(1 / 1.5f));
        button(controls, "全图", "恢复全图", picture::reset);
        button(controls, "＋", "放大", () -> picture.zoom(1.5f));
        button(controls, "返回", "返回攻略", this::dismiss);
        reader.addView(viewer, MATCH_PARENT, MATCH_PARENT);
        fullRequest = new Request(key, true, bitmap -> {
            if (bitmap == null) {
                message.setText("大图暂时无法打开，请返回攻略。");
            } else {
                picture.setBitmap(bitmap);
                message.setVisibility(View.GONE);
            }
        });
    }

    private void button(LinearLayout controls, String title, String description, Runnable action) {
        TextView button = new TextView(controls.getContext());
        button.setText(title);
        button.setContentDescription(description);
        button.setTextSize(title.length() == 1 ? 22 : 17);
        button.setTextColor(0xffe6eef7);
        button.setGravity(Gravity.CENTER);
        button.setBackground(feedback(controls.getChildCount() == 3 ? 0xff175652 : 0xff1b2b40));
        button.setOnClickListener(clicked -> action.run());
        button.setFocusable(false);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(0, dp(52), 1);
        params.setMargins(dp(3), 0, dp(3), 0);
        controls.addView(button, params);
    }

    private void dismiss() {
        if (fullRequest != null) fullRequest.cancel();
        fullRequest = null;
        if (viewer != null) reader.removeView(viewer);
        viewer = null;
    }

    void close() {
        if (closed) return;
        closed = true;
        dismiss();
        if (thread != null) thread.quit();
        main.removeCallbacksAndMessages(null);
        previews.evictAll();
    }

    private static final class ZoomView extends View {
        private final GuideZoom placement = new GuideZoom();
        private final RectF bounds = new RectF();
        private final Paint paint = new Paint(Paint.FILTER_BITMAP_FLAG);
        private final ScaleGestureDetector pinch;
        private final GestureDetector gestures;
        private Bitmap bitmap;

        ZoomView(Context context) {
            super(context);
            pinch = new ScaleGestureDetector(context, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
                @Override public boolean onScale(ScaleGestureDetector detector) {
                    placement.zoom(detector.getScaleFactor(), detector.getFocusX(), detector.getFocusY());
                    invalidate();
                    return true;
                }
            });
            pinch.setQuickScaleEnabled(false);
            gestures = new GestureDetector(context, new GestureDetector.SimpleOnGestureListener() {
                @Override public boolean onDown(MotionEvent event) {
                    return true;
                }

                @Override public boolean onDoubleTap(MotionEvent event) {
                    if (placement.scale() > 1) placement.reset();
                    else placement.zoom(2.5f, event.getX(), event.getY());
                    invalidate();
                    return true;
                }

                @Override public boolean onScroll(MotionEvent start, MotionEvent current, float distanceX, float distanceY) {
                    if (current.getPointerCount() == 1 && !pinch.isInProgress()) {
                        placement.pan(-distanceX, -distanceY);
                        invalidate();
                    }
                    return true;
                }
            });
            gestures.setIsLongpressEnabled(false);
        }

        void setBitmap(Bitmap value) {
            bitmap = value;
            reset();
        }

        void reset() {
            if (bitmap == null) return;
            placement.layout(getWidth(), getHeight(), bitmap.getWidth(), bitmap.getHeight());
            invalidate();
        }

        void zoom(float factor) {
            placement.zoom(factor, getWidth() / 2f, getHeight() / 2f);
            invalidate();
        }

        @Override protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
            reset();
        }

        @Override protected void onDraw(Canvas canvas) {
            if (bitmap == null) return;
            bounds.set(placement.left(), placement.top(), placement.right(), placement.bottom());
            canvas.drawBitmap(bitmap, null, bounds, paint);
        }

        @Override public boolean onTouchEvent(MotionEvent event) {
            pinch.onTouchEvent(event);
            gestures.onTouchEvent(event);
            return true;
        }
    }
}
