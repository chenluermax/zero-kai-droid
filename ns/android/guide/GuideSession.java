package org.nx2a.guide;

import android.content.Context;
import android.content.res.AssetManager;
import android.os.Handler;
import android.os.Looper;
import android.os.Process;
import android.widget.FrameLayout;

import java.io.IOException;
import java.io.InputStream;

final class GuideSession extends FrameLayout {
    private final Handler main = new Handler(Looper.getMainLooper());
    private final GuideReader reader;
    private final Thread loader;
    private volatile boolean released;

    GuideSession(Context context, Runnable close) {
        super(context);
        reader = new GuideReader(context, close);
        addView(reader, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT));
        AssetManager assets = context.getAssets();
        loader = new Thread(() -> load(assets), "ZeroGuide");
        loader.start();
    }

    private void load(AssetManager assets) {
        Process.setThreadPriority(Process.THREAD_PRIORITY_BACKGROUND);
        try (InputStream input = assets.open(GuideBook.ASSET, AssetManager.ACCESS_STREAMING)) {
            GuideBook book = GuideBook.read(input);
            if (released) return;
            GuideNavigation navigation = new GuideNavigation(book.revision, book.rows);
            if (released) return;
            main.post(() -> {
                if (!released) reader.showBook(navigation);
            });
        } catch (IOException | RuntimeException failure) {
            if (!released) main.post(() -> {
                if (!released) reader.showError("攻略暂时无法读取，请关闭后重试。上屏游戏可继续。");
            });
        }
    }

    void release() {
        if (released) return;
        released = true;
        loader.interrupt();
        main.removeCallbacksAndMessages(null);
        reader.release();
        removeAllViews();
    }
}
