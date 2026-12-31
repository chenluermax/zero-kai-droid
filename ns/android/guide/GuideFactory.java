package org.nx2a.guide;

import android.app.Activity;
import android.app.AppComponentFactory;
import android.app.NativeActivity;
import android.content.Intent;
import android.os.Build;

public final class GuideFactory extends AppComponentFactory {
    @Override
    public Activity instantiateActivity(ClassLoader loader, String name, Intent intent)
            throws InstantiationException, IllegalAccessException, ClassNotFoundException {
        if (NativeActivity.class.getName().equals(name) && GuideRoute.supported(Build.DEVICE, Build.MODEL)) {
            return new GuideActivity();
        }
        return super.instantiateActivity(loader, name, intent);
    }
}
