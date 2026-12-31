package org.nx2a.guide;

import android.app.KeyguardManager;
import android.app.NativeActivity;
import android.app.Presentation;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.Configuration;
import android.graphics.Insets;
import android.graphics.Rect;
import android.graphics.drawable.ColorDrawable;
import android.hardware.display.DeviceProductInfo;
import android.hardware.display.DisplayManager;
import android.media.MediaRouter;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.view.Display;
import android.view.Gravity;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;

import static android.view.ViewGroup.LayoutParams.MATCH_PARENT;
import static android.view.ViewGroup.LayoutParams.WRAP_CONTENT;
import static android.view.WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE;
import static android.view.WindowManager.LayoutParams.FLAG_SECURE;

public final class GuideActivity extends NativeActivity {
    private boolean resumed;
    private boolean top;
    private Monitor monitor;

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        update();
    }

    @Override
    public void onTopResumedActivityChanged(boolean active) {
        super.onTopResumedActivityChanged(active);
        top = active;
        update();
    }

    @Override
    public void onWindowFocusChanged(boolean focused) {
        if (!focused) revoke();
        super.onWindowFocusChanged(focused);
        if (focused) update();
    }

    @Override
    public void onConfigurationChanged(Configuration configuration) {
        if (monitor != null) monitor.changed();
        super.onConfigurationChanged(configuration);
        update();
    }

    @Override
    public void onDetachedFromWindow() {
        revoke();
        super.onDetachedFromWindow();
    }

    @Override
    protected void onPause() {
        resumed = false;
        revoke();
        super.onPause();
    }

    @Override
    protected void onStop() {
        revoke();
        super.onStop();
    }

    @Override
    protected void onDestroy() {
        revoke();
        super.onDestroy();
    }

    private boolean active() {
        return resumed && top && hasWindowFocus() && !isFinishing() && !isDestroyed();
    }

    private boolean foreground() {
        return active() && getWindow().getDecorView().isShown()
                && getSystemService(PowerManager.class).isInteractive()
                && !getSystemService(KeyguardManager.class).isKeyguardLocked();
    }

    private void update() {
        try {
            if (!GuideRoute.supported(Build.DEVICE, Build.MODEL) || !active()) {
                revoke();
            } else if (monitor == null) {
                monitor = new Monitor();
                monitor.start();
            }
        } catch (RuntimeException unavailable) {
            revoke();
        }
    }

    private void revoke() {
        Monitor previous = monitor;
        monitor = null;
        if (previous != null) previous.stop();
    }

    private static GuideRoute.Screen describe(Display display) {
        if (display == null) return null;
        int flags = display.getFlags();
        DeviceProductInfo product = display.getDeviceProductInfo();
        int connection = product == null ? DeviceProductInfo.CONNECTION_TO_SINK_UNKNOWN
                : product.getConnectionToSinkType();
        boolean available = display.isValid() && display.getState() == Display.STATE_ON
                && (flags & Display.FLAG_PRIVATE) == 0
                && connection != DeviceProductInfo.CONNECTION_TO_SINK_DIRECT
                && connection != DeviceProductInfo.CONNECTION_TO_SINK_TRANSITIVE;
        Display.Mode mode = display.getMode();
        return new GuideRoute.Screen(display.getDisplayId(), display.getName(),
                mode.getPhysicalWidth(), mode.getPhysicalHeight(), available,
                (flags & Display.FLAG_PRESENTATION) != 0);
    }

    private final class Monitor extends MediaRouter.SimpleCallback
            implements DisplayManager.DisplayListener, GuideRoute.Host {
        private static final long SETTLE_MS = 250;
        private final Handler main = new Handler(Looper.getMainLooper());
        private final GuideRoute.Recovery recovery = new GuideRoute.Recovery(this);
        private final DisplayManager displays = getSystemService(DisplayManager.class);
        private final MediaRouter router = getSystemService(MediaRouter.class);
        private final BroadcastReceiver power = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                changed();
            }
        };

        void start() {
            displays.registerDisplayListener(this, main);
            router.addCallback(MediaRouter.ROUTE_TYPE_LIVE_VIDEO, this);
            IntentFilter events = new IntentFilter(Intent.ACTION_SCREEN_OFF);
            events.addAction(Intent.ACTION_SCREEN_ON);
            events.addAction(Intent.ACTION_USER_PRESENT);
            registerReceiver(power, events);
            changed();
        }

        @Override
        public void schedule(Runnable check) {
            main.postDelayed(check, SETTLE_MS);
        }

        @Override
        public void cancel(Runnable check) {
            main.removeCallbacks(check);
        }

        @Override
        public GuideRoute.Panel create() {
            if (monitor != this) return null;
            if (!active()) {
                revoke();
                return null;
            }
            Display target = select();
            return target == null ? null : new LowerWindow(this, target);
        }

        Display select() {
            if (monitor != this) return null;
            Display host = getWindow().getDecorView().getDisplay();
            Display[] visible = displays.getDisplays(null);
            Display[] presentations = displays.getDisplays(DisplayManager.DISPLAY_CATEGORY_PRESENTATION);
            if (visible.length != 2 || presentations.length != 1) return null;
            MediaRouter.RouteInfo route = router.getSelectedRoute(MediaRouter.ROUTE_TYPE_LIVE_VIDEO);
            boolean local = route != null && route == router.getDefaultRoute()
                    && route.getPlaybackType() == MediaRouter.RouteInfo.PLAYBACK_TYPE_LOCAL
                    && route.isEnabled() && !route.isConnecting();
            int selected = GuideRoute.select(foreground(), describe(host),
                    new GuideRoute.Screen[]{describe(visible[0]), describe(visible[1])},
                    new GuideRoute.Screen[]{describe(presentations[0])},
                    local, local ? describe(route.getPresentationDisplay()) : null);
            return monitor == this && selected != GuideRoute.NONE ? presentations[0] : null;
        }

        void changed() {
            if (monitor == this) recovery.changed();
        }

        void stop() {
            recovery.stop();
            try {
                unregisterReceiver(power);
            } catch (RuntimeException unavailable) {}
            try {
                router.removeCallback(this);
            } catch (RuntimeException unavailable) {}
            try {
                displays.unregisterDisplayListener(this);
            } catch (RuntimeException unavailable) {}
        }

        @Override public void onDisplayAdded(int displayId) { changed(); }
        @Override public void onDisplayRemoved(int displayId) { changed(); }
        @Override public void onDisplayChanged(int displayId) { changed(); }

        @Override
        public void onRouteSelected(MediaRouter sender, int type, MediaRouter.RouteInfo route) {
            changed();
        }

        @Override
        public void onRouteUnselected(MediaRouter sender, int type, MediaRouter.RouteInfo route) {
            changed();
        }

        @Override
        public void onRouteChanged(MediaRouter sender, MediaRouter.RouteInfo route) {
            changed();
        }

        @Override
        public void onRoutePresentationDisplayChanged(MediaRouter sender, MediaRouter.RouteInfo route) {
            changed();
        }

        @Override
        public void onRouteAdded(MediaRouter sender, MediaRouter.RouteInfo route) {
            changed();
        }

        @Override
        public void onRouteRemoved(MediaRouter sender, MediaRouter.RouteInfo route) {
            changed();
        }
    }

    private final class LowerWindow extends Presentation implements GuideRoute.Panel, View.OnApplyWindowInsetsListener,
            View.OnLayoutChangeListener, DialogInterface.OnDismissListener {
        private static final int BACKGROUND = 0xff202124;
        private final Monitor owner;
        private final FrameLayout root;
        private final Button button;
        private GuideSession session;
        private final ConfirmTap tap = new ConfirmTap();
        private boolean presenting;
        private boolean started;

        LowerWindow(Monitor owner, Display target) {
            super(GuideActivity.this, target, android.R.style.Theme_Material_NoActionBar_Fullscreen);
            this.owner = owner;
            setCancelable(false);
            Window window = getWindow();
            window.addFlags(FLAG_NOT_FOCUSABLE | FLAG_SECURE);
            window.setBackgroundDrawable(new ColorDrawable(BACKGROUND));
            window.setDecorFitsSystemWindows(false);
            WindowManager.LayoutParams attributes = window.getAttributes();
            attributes.setFitInsetsTypes(0);
            attributes.layoutInDisplayCutoutMode =
                    WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS;
            window.setAttributes(attributes);
            root = new FrameLayout(getContext());
            root.setBackgroundColor(BACKGROUND);
            root.setClickable(true);
            root.setMotionEventSplittingEnabled(false);
            root.setOnApplyWindowInsetsListener(this);
            button = new Button(getContext());
            button.setText("点按打开攻略");
            button.setTextSize(22);
            button.setFocusable(false);
            int spacing = Math.round(24 * getContext().getResources().getDisplayMetrics().density);
            button.setPadding(spacing * 2, spacing, spacing * 2, spacing);
            button.setOnTouchListener(tap);
            root.addView(button, new FrameLayout.LayoutParams(WRAP_CONTENT, WRAP_CONTENT, Gravity.CENTER));
            setContentView(root, new FrameLayout.LayoutParams(MATCH_PARENT, MATCH_PARENT));
            window.setLayout(MATCH_PARENT, MATCH_PARENT);
            root.addOnLayoutChangeListener(this);
            setOnDismissListener(this);
        }

        @Override
        public WindowInsets onApplyWindowInsets(View view, WindowInsets insets) {
            Insets safe = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
            return insets;
        }

        @Override
        public void onLayoutChange(View view, int left, int top, int right, int bottom,
                                   int oldLeft, int oldTop, int oldRight, int oldBottom) {
            valid(true);
        }

        @Override
        public void onDismiss(DialogInterface dialog) {
            owner.recovery.retire(this);
        }

        @Override
        public void present() {
            if (!valid(false)) return;
            presenting = true;
            try {
                show();
            } finally {
                presenting = false;
                if (!owner.recovery.owns(this)) dismissWindow();
            }
        }

        @Override
        protected void onStart() {
            super.onStart();
            started = true;
        }

        @Override
        protected void onStop() {
            started = false;
            owner.recovery.retire(this);
            super.onStop();
        }

        @Override
        public void onWindowFocusChanged(boolean focused) {
            super.onWindowFocusChanged(focused);
            if (focused) owner.recovery.retire(this);
        }

        boolean valid(boolean attached) {
            if (!owner.recovery.owns(this)) return false;
            try {
                Display target = owner.select();
                if (target != null && target.getDisplayId() == getDisplay().getDisplayId()
                        && GuideActivity.describe(getDisplay()).lower()
                        && (!attached || covers(target)) && owner.recovery.owns(this)) return true;
            } catch (RuntimeException unavailable) {}
            owner.recovery.retire(this);
            return false;
        }

        private boolean covers(Display target) {
            if (!isShowing() || !root.isAttachedToWindow() || !root.isShown()
                    || root.getWindowVisibility() != View.VISIBLE || root.hasWindowFocus()
                    || root.getDisplay() == null || root.getDisplay().getDisplayId() != target.getDisplayId()) {
                return false;
            }
            Rect bounds = getWindow().getWindowManager().getMaximumWindowMetrics().getBounds();
            return root.getWidth() == bounds.width() && root.getHeight() == bounds.height();
        }

        @Override
        public boolean dispatchTouchEvent(MotionEvent event) {
            if (!owner.recovery.owns(this)) return true;
            try {
                int action = event.getActionMasked();
                if ((action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_UP) && !valid(true)) {
                    return true;
                }
                super.dispatchTouchEvent(event);
            } catch (RuntimeException unavailable) {
                owner.recovery.retire(this);
            }
            return true;
        }

        private final class ConfirmTap implements View.OnTouchListener {
            private int pointer = -1;
            private int device;
            private long downTime;

            void clear() {
                pointer = -1;
                device = -1;
                downTime = 0;
                button.setPressed(false);
            }

            private boolean within(View view, float localX, float localY) {
                return localX >= 0 && localX < view.getWidth()
                        && localY >= 0 && localY < view.getHeight();
            }

            @Override
            public boolean onTouch(View view, MotionEvent event) {
                int action = event.getActionMasked();
                InputDevice input = event.getDevice();
                if (action == MotionEvent.ACTION_DOWN) {
                    pointer = event.getPointerId(0);
                    device = event.getDeviceId();
                    downTime = event.getDownTime();
                }
                boolean inside = pointer >= 0 && event.getPointerCount() == 1
                        && pointer == event.getPointerId(0) && event.getDeviceId() == device
                        && downTime == event.getDownTime()
                        && input != null && input.getId() == device
                        && GuideRoute.lowerTouch(input.getName(), input.isVirtual(),
                                input.supportsSource(InputDevice.SOURCE_TOUCHSCREEN),
                                event.isFromSource(InputDevice.SOURCE_TOUCHSCREEN),
                                event.getToolType(0) == MotionEvent.TOOL_TYPE_FINGER)
                        && (event.getFlags() & (MotionEvent.FLAG_WINDOW_IS_OBSCURED
                        | MotionEvent.FLAG_WINDOW_IS_PARTIALLY_OBSCURED | MotionEvent.FLAG_CANCELED)) == 0
                        && within(view, event.getX(), event.getY());
                for (int sample = 0; inside && sample < event.getHistorySize(); sample++) {
                    inside = within(view, event.getHistoricalX(sample), event.getHistoricalY(sample));
                }
                if (!inside || (action != MotionEvent.ACTION_DOWN && action != MotionEvent.ACTION_MOVE)) {
                    pointer = -1;
                }
                view.setPressed(pointer >= 0);
                if (inside && action == MotionEvent.ACTION_UP && valid(true)) {
                    owner.recovery.confirm(LowerWindow.this);
                }
                return true;
            }
        }

        @Override
        public void read(Runnable close) {
            GuideSession next = new GuideSession(getContext(), close);
            if (!valid(true)) {
                next.release();
                return;
            }
            session = next;
            button.setVisibility(View.GONE);
            root.addView(session, MATCH_PARENT, MATCH_PARENT);
        }

        @Override
        public void standby() {
            release();
            if (valid(true)) button.setVisibility(View.VISIBLE);
        }

        private void release() {
            GuideSession previous = session;
            session = null;
            if (previous == null) return;
            try {
                previous.release();
            } finally {
                root.removeView(previous);
            }
        }

        @Override
        public void shutdown() {
            try {
                tap.clear();
                root.setVisibility(View.INVISIBLE);
                root.cancelPendingInputEvents();
            } catch (RuntimeException unavailable) {}
            try {
                release();
            } catch (RuntimeException unavailable) {}
            if (!presenting) dismissWindow();
        }

        private void dismissWindow() {
            if (!started) return;
            try {
                dismiss();
            } catch (RuntimeException unavailable) {}
            if (started) {
                try {
                    onStop();
                } catch (RuntimeException unavailable) {}
            }
        }
    }
}
