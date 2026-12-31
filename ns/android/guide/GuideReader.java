package org.nx2a.guide;

import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.StateListDrawable;
import android.text.TextUtils;
import android.util.SparseArray;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.ViewGroup;
import android.view.ViewParent;
import android.widget.AbsListView;
import android.widget.BaseAdapter;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.TableLayout;
import android.widget.TableRow;
import android.widget.TextView;

import java.util.Collections;
import java.util.List;

final class GuideReader extends FrameLayout {
    private static final String PREFS_NAME = "org.nx2a.guide.reader";
    private static final String KEY_FONT_SP = "font_size_sp";
    private static final String KEY_REVISION = "revision";
    private static final String KEY_ROW_INDEX = "row_index";
    private static final String KEY_ROW_OFFSET_PX = "row_offset_px";
    private static final String KEY_CHAPTER_TITLE = "chapter_title";
    private static final String KEY_SECTION_TITLE = "section_title";

    private static final int STATE_LOADING = 0;
    private static final int STATE_READY = 1;
    private static final int STATE_ERROR = 2;

    private static final int VIEW_TYPE_CHAPTER = 0;
    private static final int VIEW_TYPE_SECTION = 1;
    private static final int VIEW_TYPE_HEADING = 2;
    private static final int VIEW_TYPE_BODY = 3;
    private static final int VIEW_TYPE_NOTE = 4;
    private static final int VIEW_TYPE_TABLE = 5;
    private static final int VIEW_TYPE_IMAGE = 6;
    private static final int VIEW_TYPE_COUNT = 7;

    private static final int COLOR_BG = 0xFF0E1621;
    private static final int COLOR_SURFACE = 0xFF131E2D;
    private static final int COLOR_SURFACE_ELEVATED = 0xFF172537;
    private static final int COLOR_CHAPTER_BG = 0xFF16263A;
    private static final int COLOR_NOTE_BG = 0xFF132533;
    private static final int COLOR_TABLE_BG = 0xFF121D2B;
    private static final int COLOR_TABLE_HEADER = 0xFF1A2D42;
    private static final int COLOR_TABLE_ROW_ALT = 0xFF162334;
    private static final int COLOR_TABLE_BORDER = 0xFF253A52;
    private static final int COLOR_DIVIDER = 0xFF23354C;
    private static final int COLOR_TEXT_BRIGHT = 0xFFF4F8FC;
    private static final int COLOR_TEXT_PRIMARY = 0xFFE6EEF7;
    private static final int COLOR_TEXT_SECTION = 0xFFD9F0EE;
    private static final int COLOR_TEXT_HEADING = 0xFFEDE2C8;
    private static final int COLOR_TEXT_SECONDARY = 0xFF93A8C0;
    private static final int COLOR_TEXT_DISABLED = 0xFF566B82;
    private static final int COLOR_ACCENT_TEAL = 0xFF45B8AC;
    private static final int COLOR_ACCENT_TEAL_BG = 0xFF16323B;
    private static final int COLOR_ACCENT_TEAL_PRESSED = 0xFF1F4550;
    private static final int COLOR_ACCENT_GOLD = 0xFFD9B25F;
    private static final int COLOR_ACCENT_GOLD_BG = 0xFF292418;
    private static final int COLOR_BUTTON_BG = 0xFF1B2B40;
    private static final int COLOR_BUTTON_PRESSED = 0xFF273D5A;
    private static final int COLOR_BUTTON_DISABLED = 0xFF131E2D;
    private static final int COLOR_BUTTON_STROKE = 0xFF2D4461;
    private static final int COLOR_SCRIM = 0xB8070D14;

    private static final String TEXT_LOADING_TITLE = "\u6b63\u5728\u8f7d\u5165\u79bb\u7ebf\u653b\u7565";
    private static final String TEXT_LOADING_SUBTITLE =
            "\u96f6\u4e4b\u8f68\u8ff9\uff1a\u6539 \u00b7 \u8f68\u8ff9\u7cfb\u5217 \u2013 Cafe";
    private static final String TEXT_ERROR_TITLE = "\u79bb\u7ebf\u653b\u7565\u6682\u4e0d\u53ef\u7528";
    private static final String TEXT_EMPTY_ERROR =
            "\u672a\u627e\u5230\u53ef\u663e\u793a\u7684\u653b\u7565\u5185\u5bb9";
    private static final String TEXT_CLOSE = "\u5173\u95ed";
    private static final String TEXT_TOC = "\u76ee\u5f55";
    private static final String TEXT_COLLAPSE = "\u6536\u8d77";
    private static final String TEXT_TAB_OUTLINE = "\u7ae0/\u5929";
    private static final String TEXT_TAB_FULL = "\u542b\u5c0f\u8282";
    private static final String TEXT_TAB_PICTURES = "\u914d\u56fe";
    private static final String TEXT_CURRENT_BADGE = "\u5f53\u524d";
    private static final String TEXT_CHAPTER_TAG = "\u7ae0\u8282";
    private static final String TEXT_NOTE_TAG = "\u653b\u7565\u63d0\u793a";
    private static final String TEXT_TABLE_SCROLL_HINT =
            "\u6570\u636e\u8868 \u00b7 \u5de6\u53f3\u6ed1\u52a8\u67e5\u770b";
    private static final String TEXT_TABLE_SINGLE = "\u6570\u636e\u8868";
    private static final String TEXT_FOOTER_SOURCE =
            "\u6765\u6e90\uff1a\u8f68\u8ff9\u7cfb\u5217 \u2013 Cafe";
    private static final String TEXT_FOOTER_MODE =
            "\u79bb\u7ebf\u624b\u52a8\u89e6\u63a7\u9605\u8bfb";
    private static final String TEXT_FONT_DOWN_WIDE = "\u5b57\u53f7-";
    private static final String TEXT_FONT_UP_WIDE = "\u5b57\u53f7+";
    private static final String TEXT_FONT_DOWN_COMPACT = "A-";
    private static final String TEXT_FONT_UP_COMPACT = "A+";
    private static final String TEXT_PAGE_UP_WIDE = "\u4e0a\u4e00\u9875";
    private static final String TEXT_PAGE_DOWN_WIDE = "\u4e0b\u4e00\u9875";
    private static final String TEXT_PAGE_UP_COMPACT = "\u4e0a\u9875";
    private static final String TEXT_PAGE_DOWN_COMPACT = "\u4e0b\u9875";
    private static final String TEXT_NO_TOC = "\u6682\u65e0\u76ee\u5f55";
    private static final String TEXT_UNIT_CHAPTER = "部分";
    private static final String TEXT_UNIT_SECTION = "\u8282";
    private static final String TEXT_UNIT_HEADING = "\u5c0f\u8282";
    private static final String TEXT_UNIT_PICTURE = "\u56fe";

    private final float density;
    private final SharedPreferences preferences;
    private Runnable closeAction;

    private final LinearLayout headerTitleGroup;
    private final TextView headerChapterView;
    private final TextView headerMetaView;
    private final TextView topCloseButton;
    private final FrameLayout progressTrackView;
    private final View progressFillView;

    private final ListView contentListView;
    private final GuideRowAdapter rowAdapter;
    private final LinearLayout loadingPanel;
    private final LinearLayout errorPanel;
    private final TextView errorMessageView;
    private final TextView errorCloseButton;

    private final FrameLayout tocOverlay;
    private final LinearLayout tocDrawerPanel;
    private final TextView tocSummaryView;
    private final TextView tocCloseButton;
    private final LinearLayout tocModeBar;
    private final TextView tocOutlineTabButton;
    private final TextView tocFullTabButton;
    private final TextView tocPicturesTabButton;
    private final ListView tocListView;
    private final TextView tocEmptyView;
    private final TocAdapter tocAdapter;

    private final TextView tocButton;
    private final TextView fontDownButton;
    private final TextView fontBadgeView;
    private final TextView fontUpButton;
    private final TextView pageUpButton;
    private final TextView pageDownButton;

    private final SparseArray<GuideNavigation.TableData> tableCache;
    private final GuidePictures pictures;

    private GuideNavigation navigation;
    private int viewState;
    private int fontSizeSp;
    private int currentRowIndex;
    private int currentRowOffsetPx;
    private int lastProgressPercent;
    private boolean compactLayout;
    private int tocMode;
    private boolean tocVisible;
    private boolean released;

    GuideReader(Context context, Runnable close) {
        super(context);
        this.density = context.getResources().getDisplayMetrics().density;
        this.preferences = openPreferences(context);
        this.closeAction = close;
        this.tableCache = new SparseArray<GuideNavigation.TableData>();
        this.viewState = STATE_LOADING;
        this.fontSizeSp = readSavedFontSizeSp();
        this.currentRowIndex = 0;
        this.currentRowOffsetPx = 0;
        this.lastProgressPercent = 0;
        this.compactLayout = GuideNavigation.isCompactWidthDp(
                context.getResources().getDisplayMetrics().widthPixels / Math.max(0.5f, this.density));
        this.tocMode = GuideNavigation.TOC_MODE_OUTLINE;
        this.tocVisible = false;
        this.released = false;

        setBackgroundColor(COLOR_BG);
        setClickable(true);
        setFocusable(false);
        setFocusableInTouchMode(false);

        LinearLayout rootColumn = new LinearLayout(context);
        rootColumn.setOrientation(LinearLayout.VERTICAL);
        addView(rootColumn, new LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout topBar = new LinearLayout(context);
        topBar.setOrientation(LinearLayout.HORIZONTAL);
        topBar.setGravity(Gravity.CENTER_VERTICAL);
        topBar.setBackgroundColor(COLOR_SURFACE);
        topBar.setPadding(dpToPx(14), dpToPx(8), dpToPx(12), dpToPx(8));
        topBar.setMinimumHeight(dpToPx(58));
        rootColumn.addView(topBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        this.headerTitleGroup = new LinearLayout(context);
        this.headerTitleGroup.setOrientation(LinearLayout.VERTICAL);
        this.headerTitleGroup.setGravity(Gravity.CENTER_VERTICAL);
        this.headerTitleGroup.setMinimumHeight(dpToPx(48));
        this.headerTitleGroup.setPadding(dpToPx(2), dpToPx(2), dpToPx(10), dpToPx(2));
        this.headerTitleGroup.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                if (!released && viewState == STATE_READY
                        && navigation != null && navigation.hasTocEntries()) {
                    setTocVisible(!tocVisible);
                }
            }
        });
        LinearLayout.LayoutParams titleGroupParams = new LinearLayout.LayoutParams(
                0,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                1.0f);
        topBar.addView(this.headerTitleGroup, titleGroupParams);

        this.headerChapterView = new TextView(context);
        this.headerChapterView.setTextColor(COLOR_TEXT_BRIGHT);
        this.headerChapterView.setTypeface(Typeface.DEFAULT_BOLD);
        this.headerChapterView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16.0f);
        this.headerChapterView.setSingleLine(true);
        this.headerChapterView.setEllipsize(TextUtils.TruncateAt.END);
        this.headerTitleGroup.addView(this.headerChapterView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        this.headerMetaView = new TextView(context);
        this.headerMetaView.setTextColor(COLOR_TEXT_SECONDARY);
        this.headerMetaView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
        this.headerMetaView.setSingleLine(true);
        this.headerMetaView.setEllipsize(TextUtils.TruncateAt.END);
        LinearLayout.LayoutParams metaParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        metaParams.topMargin = dpToPx(2);
        this.headerTitleGroup.addView(this.headerMetaView, metaParams);

        this.topCloseButton = createActionButton(context, TEXT_CLOSE, false);
        this.topCloseButton.setMinimumWidth(dpToPx(68));
        this.topCloseButton.setMinimumHeight(dpToPx(48));
        this.topCloseButton.setPadding(dpToPx(14), dpToPx(8), dpToPx(14), dpToPx(8));
        this.topCloseButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                triggerClose();
            }
        });
        topBar.addView(this.topCloseButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                dpToPx(48)));

        this.progressTrackView = new FrameLayout(context);
        this.progressTrackView.setBackgroundColor(COLOR_DIVIDER);
        rootColumn.addView(this.progressTrackView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dpToPx(2)));

        this.progressFillView = new View(context);
        this.progressFillView.setBackgroundColor(COLOR_ACCENT_TEAL);
        this.progressTrackView.addView(this.progressFillView, new LayoutParams(
                0,
                ViewGroup.LayoutParams.MATCH_PARENT));

        FrameLayout contentStage = new FrameLayout(context);
        contentStage.setBackgroundColor(COLOR_BG);
        LinearLayout.LayoutParams stageParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1.0f);
        rootColumn.addView(contentStage, stageParams);

        this.contentListView = new ListView(context);
        this.contentListView.setBackgroundColor(COLOR_BG);
        this.contentListView.setCacheColorHint(COLOR_BG);
        this.contentListView.setDivider(null);
        this.contentListView.setDividerHeight(0);
        this.contentListView.setSelector(new ColorDrawable(Color.TRANSPARENT));
        this.contentListView.setClipToPadding(false);
        this.contentListView.setPadding(0, dpToPx(8), 0, dpToPx(12));
        this.contentListView.setScrollbarFadingEnabled(true);
        this.contentListView.setFocusable(false);
        this.contentListView.setFocusableInTouchMode(false);
        this.contentListView.addFooterView(buildFooterView(context), null, false);
        this.rowAdapter = new GuideRowAdapter(context);
        this.contentListView.setAdapter(this.rowAdapter);
        this.contentListView.setOnScrollListener(new AbsListView.OnScrollListener() {
            @Override
            public void onScrollStateChanged(AbsListView listView, int scrollState) {
                if (released || viewState != STATE_READY) {
                    return;
                }
                if (scrollState == SCROLL_STATE_IDLE) {
                    syncReadingPosition(true);
                }
            }

            @Override
            public void onScroll(
                    AbsListView listView,
                    int firstVisibleItem,
                    int visibleItemCount,
                    int totalItemCount) {
                if (released || viewState != STATE_READY || navigation == null) {
                    return;
                }
                if (visibleItemCount > 0 && firstVisibleItem != currentRowIndex) {
                    currentRowIndex = navigation.clampRowIndex(firstVisibleItem);
                    updateHeaderForCurrentLocation();
                }
            }
        });
        contentStage.addView(this.contentListView, new LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        this.loadingPanel = buildLoadingPanel(context);
        contentStage.addView(this.loadingPanel, new LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        this.errorPanel = new LinearLayout(context);
        this.errorPanel.setOrientation(LinearLayout.VERTICAL);
        this.errorPanel.setGravity(Gravity.CENTER);
        this.errorPanel.setPadding(dpToPx(24), dpToPx(24), dpToPx(24), dpToPx(24));

        LinearLayout errorCard = new LinearLayout(context);
        errorCard.setOrientation(LinearLayout.VERTICAL);
        errorCard.setBackground(createRoundedDrawable(
                COLOR_SURFACE_ELEVATED, COLOR_DIVIDER, dpToPx(1), dpToPx(12)));
        LinearLayout.LayoutParams errorCardParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        errorCard.setPadding(0, 0, 0, dpToPx(20));

        View errorAccentBar = new View(context);
        errorAccentBar.setBackground(createTopRoundedDrawable(COLOR_ACCENT_GOLD, dpToPx(12)));
        errorCard.addView(errorAccentBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dpToPx(4)));

        TextView errorTitleView = new TextView(context);
        errorTitleView.setText(TEXT_ERROR_TITLE);
        errorTitleView.setTextColor(COLOR_TEXT_BRIGHT);
        errorTitleView.setTypeface(Typeface.DEFAULT_BOLD);
        errorTitleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18.0f);
        errorTitleView.setPadding(dpToPx(20), dpToPx(18), dpToPx(20), dpToPx(8));
        errorCard.addView(errorTitleView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        this.errorMessageView = new TextView(context);
        this.errorMessageView.setTextColor(COLOR_TEXT_PRIMARY);
        this.errorMessageView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15.0f);
        this.errorMessageView.setLineSpacing(dpToPx(3), 1.35f);
        this.errorMessageView.setPadding(dpToPx(20), 0, dpToPx(20), dpToPx(12));
        errorCard.addView(this.errorMessageView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        TextView errorSourceView = new TextView(context);
        errorSourceView.setText(TEXT_FOOTER_SOURCE);
        errorSourceView.setTextColor(COLOR_TEXT_SECONDARY);
        errorSourceView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
        errorSourceView.setPadding(dpToPx(20), 0, dpToPx(20), dpToPx(16));
        errorCard.addView(errorSourceView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        this.errorCloseButton = createActionButton(context, TEXT_CLOSE, true);
        this.errorCloseButton.setMinimumWidth(dpToPx(128));
        this.errorCloseButton.setMinimumHeight(dpToPx(48));
        this.errorCloseButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                triggerClose();
            }
        });
        LinearLayout.LayoutParams errorBtnParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                dpToPx(48));
        errorBtnParams.leftMargin = dpToPx(20);
        errorBtnParams.rightMargin = dpToPx(20);
        errorCard.addView(this.errorCloseButton, errorBtnParams);

        this.errorPanel.addView(errorCard, errorCardParams);
        contentStage.addView(this.errorPanel, new LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        this.tocOverlay = new FrameLayout(context);
        this.tocOverlay.setBackgroundColor(COLOR_SCRIM);
        this.tocOverlay.setVisibility(GONE);
        this.tocOverlay.setClickable(true);
        this.tocOverlay.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                setTocVisible(false);
            }
        });

        this.tocDrawerPanel = new LinearLayout(context);
        this.tocDrawerPanel.setOrientation(LinearLayout.VERTICAL);
        this.tocDrawerPanel.setBackgroundColor(COLOR_SURFACE);
        this.tocDrawerPanel.setElevation(dpToPx(8));
        this.tocDrawerPanel.setClickable(true);
        this.tocOverlay.addView(this.tocDrawerPanel, new LayoutParams(
                dpToPx(320),
                ViewGroup.LayoutParams.MATCH_PARENT,
                Gravity.START));

        LinearLayout tocHeader = new LinearLayout(context);
        tocHeader.setOrientation(LinearLayout.HORIZONTAL);
        tocHeader.setGravity(Gravity.CENTER_VERTICAL);
        tocHeader.setBackgroundColor(COLOR_SURFACE_ELEVATED);
        tocHeader.setPadding(dpToPx(16), dpToPx(10), dpToPx(12), dpToPx(10));
        this.tocDrawerPanel.addView(tocHeader, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        LinearLayout tocHeaderText = new LinearLayout(context);
        tocHeaderText.setOrientation(LinearLayout.VERTICAL);
        tocHeader.addView(tocHeaderText, new LinearLayout.LayoutParams(
                0,
                ViewGroup.LayoutParams.WRAP_CONTENT,
                1.0f));

        TextView tocTitleView = new TextView(context);
        tocTitleView.setText(TEXT_TOC);
        tocTitleView.setTextColor(COLOR_TEXT_BRIGHT);
        tocTitleView.setTypeface(Typeface.DEFAULT_BOLD);
        tocTitleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17.0f);
        tocTitleView.setSingleLine(true);
        tocHeaderText.addView(tocTitleView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        this.tocSummaryView = new TextView(context);
        this.tocSummaryView.setTextColor(COLOR_TEXT_SECONDARY);
        this.tocSummaryView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
        this.tocSummaryView.setSingleLine(true);
        this.tocSummaryView.setEllipsize(TextUtils.TruncateAt.END);
        tocHeaderText.addView(this.tocSummaryView, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        this.tocCloseButton = createActionButton(context, TEXT_COLLAPSE, false);
        this.tocCloseButton.setMinimumWidth(dpToPx(64));
        this.tocCloseButton.setMinimumHeight(dpToPx(48));
        this.tocCloseButton.setPadding(dpToPx(12), dpToPx(6), dpToPx(12), dpToPx(6));
        this.tocCloseButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                setTocVisible(false);
            }
        });
        tocHeader.addView(this.tocCloseButton, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                dpToPx(48)));

        this.tocModeBar = new LinearLayout(context);
        this.tocModeBar.setOrientation(LinearLayout.HORIZONTAL);
        this.tocModeBar.setBackgroundColor(COLOR_SURFACE);
        this.tocModeBar.setPadding(dpToPx(10), dpToPx(8), dpToPx(10), dpToPx(8));
        this.tocDrawerPanel.addView(this.tocModeBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        this.tocOutlineTabButton = createActionButton(context, TEXT_TAB_OUTLINE, true);
        this.tocOutlineTabButton.setMinimumHeight(dpToPx(48));
        this.tocOutlineTabButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        this.tocOutlineTabButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                if (!released && tocMode != GuideNavigation.TOC_MODE_OUTLINE) {
                    tocMode = GuideNavigation.TOC_MODE_OUTLINE;
                    refreshTocDrawer(true);
                }
            }
        });
        this.tocModeBar.addView(this.tocOutlineTabButton, new LinearLayout.LayoutParams(
                0,
                dpToPx(48),
                1.0f));

        this.tocFullTabButton = createActionButton(context, TEXT_TAB_FULL, false);
        this.tocFullTabButton.setMinimumHeight(dpToPx(48));
        this.tocFullTabButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        this.tocFullTabButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                if (!released && tocMode != GuideNavigation.TOC_MODE_FULL) {
                    tocMode = GuideNavigation.TOC_MODE_FULL;
                    refreshTocDrawer(true);
                }
            }
        });
        this.tocModeBar.addView(this.tocFullTabButton, new LinearLayout.LayoutParams(
                0,
                dpToPx(48),
                1.0f));

        this.tocPicturesTabButton = createActionButton(context, TEXT_TAB_PICTURES, false);
        this.tocPicturesTabButton.setMinimumHeight(dpToPx(48));
        this.tocPicturesTabButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
        this.tocPicturesTabButton.setVisibility(GONE);
        this.tocPicturesTabButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                if (!released && navigation != null && navigation.hasPictures()
                        && tocMode != GuideNavigation.TOC_MODE_PICTURES) {
                    tocMode = GuideNavigation.TOC_MODE_PICTURES;
                    refreshTocDrawer(true);
                }
            }
        });
        this.tocModeBar.addView(this.tocPicturesTabButton, new LinearLayout.LayoutParams(
                0,
                dpToPx(48),
                1.0f));

        View tocHeaderDivider = new View(context);
        tocHeaderDivider.setBackgroundColor(COLOR_DIVIDER);
        this.tocDrawerPanel.addView(tocHeaderDivider, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dpToPx(1)));

        FrameLayout tocListHost = new FrameLayout(context);
        this.tocDrawerPanel.addView(tocListHost, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                0,
                1.0f));

        this.tocListView = new ListView(context);
        this.tocListView.setBackgroundColor(COLOR_SURFACE);
        this.tocListView.setCacheColorHint(COLOR_SURFACE);
        this.tocListView.setDivider(new ColorDrawable(COLOR_DIVIDER));
        this.tocListView.setDividerHeight(dpToPx(1));
        this.tocListView.setSelector(new ColorDrawable(Color.TRANSPARENT));
        this.tocListView.setFocusable(false);
        this.tocListView.setFocusableInTouchMode(false);
        this.tocAdapter = new TocAdapter(context);
        this.tocListView.setAdapter(this.tocAdapter);
        tocListHost.addView(this.tocListView, new LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        this.tocEmptyView = new TextView(context);
        this.tocEmptyView.setText(TEXT_NO_TOC);
        this.tocEmptyView.setTextColor(COLOR_TEXT_SECONDARY);
        this.tocEmptyView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15.0f);
        this.tocEmptyView.setGravity(Gravity.CENTER);
        this.tocEmptyView.setVisibility(GONE);
        tocListHost.addView(this.tocEmptyView, new LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        contentStage.addView(this.tocOverlay, new LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT));

        View bottomDivider = new View(context);
        bottomDivider.setBackgroundColor(COLOR_DIVIDER);
        rootColumn.addView(bottomDivider, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dpToPx(1)));

        LinearLayout bottomBar = new LinearLayout(context);
        bottomBar.setOrientation(LinearLayout.HORIZONTAL);
        bottomBar.setGravity(Gravity.CENTER_VERTICAL);
        bottomBar.setBackgroundColor(COLOR_SURFACE);
        bottomBar.setPadding(dpToPx(8), dpToPx(8), dpToPx(8), dpToPx(8));
        rootColumn.addView(bottomBar, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));

        this.tocButton = createActionButton(context, TEXT_TOC, true);
        this.tocButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                if (!released && viewState == STATE_READY
                        && navigation != null && navigation.hasTocEntries()) {
                    setTocVisible(!tocVisible);
                }
            }
        });
        bottomBar.addView(this.tocButton, createBottomButtonParams(1.05f, 0, dpToPx(3)));

        this.fontDownButton = createActionButton(context, TEXT_FONT_DOWN_COMPACT, false);
        this.fontDownButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                changeFontSize(GuideNavigation.decreaseFontSizeSp(fontSizeSp));
            }
        });
        bottomBar.addView(this.fontDownButton, createBottomButtonParams(0.95f, dpToPx(3), dpToPx(3)));

        this.fontBadgeView = new TextView(context);
        this.fontBadgeView.setTextColor(COLOR_ACCENT_GOLD);
        this.fontBadgeView.setTypeface(Typeface.DEFAULT_BOLD);
        this.fontBadgeView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.0f);
        this.fontBadgeView.setGravity(Gravity.CENTER);
        this.fontBadgeView.setSingleLine(true);
        this.fontBadgeView.setPadding(dpToPx(6), dpToPx(4), dpToPx(6), dpToPx(4));
        this.fontBadgeView.setBackground(createRoundedDrawable(
                COLOR_ACCENT_GOLD_BG, COLOR_DIVIDER, dpToPx(1), dpToPx(8)));
        LinearLayout.LayoutParams badgeParams = new LinearLayout.LayoutParams(
                dpToPx(54),
                dpToPx(42));
        badgeParams.leftMargin = dpToPx(2);
        badgeParams.rightMargin = dpToPx(2);
        bottomBar.addView(this.fontBadgeView, badgeParams);

        this.fontUpButton = createActionButton(context, TEXT_FONT_UP_COMPACT, false);
        this.fontUpButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                changeFontSize(GuideNavigation.increaseFontSizeSp(fontSizeSp));
            }
        });
        bottomBar.addView(this.fontUpButton, createBottomButtonParams(0.95f, dpToPx(3), dpToPx(3)));

        this.pageUpButton = createActionButton(context, TEXT_PAGE_UP_COMPACT, false);
        this.pageUpButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                scrollByPage(-1);
            }
        });
        bottomBar.addView(this.pageUpButton, createBottomButtonParams(1.05f, dpToPx(3), dpToPx(3)));

        this.pageDownButton = createActionButton(context, TEXT_PAGE_DOWN_COMPACT, false);
        this.pageDownButton.setOnClickListener(new OnClickListener() {
            @Override
            public void onClick(View clickedView) {
                scrollByPage(1);
            }
        });
        bottomBar.addView(this.pageDownButton, createBottomButtonParams(1.05f, dpToPx(3), 0));

        applyResponsiveChrome(getWidth());
        applyStateVisibility();
        updateControlsState();
        this.pictures = new GuidePictures(this);
    }

    void showBook(GuideNavigation prepared) {
        if (released) {
            return;
        }
        if (prepared == null || prepared.getRowCount() == 0) {
            showError(TEXT_EMPTY_ERROR);
            return;
        }

        this.tableCache.clear();
        this.navigation = prepared;
        this.viewState = STATE_READY;
        this.tocMode = this.navigation.resolveTocMode(GuideNavigation.TOC_MODE_OUTLINE);
        setTocVisible(false);

        GuideNavigation.RestoreTarget restoreTarget = resolveSavedRestore(this.navigation);
        this.currentRowIndex = restoreTarget.rowIndex;
        this.currentRowOffsetPx = restoreTarget.offsetPx;

        this.rowAdapter.notifyDataSetChanged();
        this.contentListView.setSelectionFromTop(restoreTarget.rowIndex, restoreTarget.offsetPx);

        applyStateVisibility();
        updateHeaderForCurrentLocation();
        updateControlsState();
        refreshTocDrawer(false);
    }

    void showError(String text) {
        if (released) {
            return;
        }
        this.viewState = STATE_ERROR;
        setTocVisible(false);
        String resolvedText = (text == null || text.trim().isEmpty()) ? TEXT_EMPTY_ERROR : text.trim();
        this.errorMessageView.setText(resolvedText);
        this.headerChapterView.setText(TEXT_ERROR_TITLE);
        this.headerMetaView.setText(GuideNavigation.SOURCE_ATTRIBUTION);
        updateProgressBar(0);
        applyStateVisibility();
        updateControlsState();
    }

    void release() {
        if (released) {
            return;
        }
        if (viewState == STATE_READY && navigation != null) {
            saveCurrentPosition();
        }
        this.released = true;
        this.closeAction = null;
        this.navigation = null;
        this.tableCache.clear();
        this.contentListView.setOnScrollListener(null);
        this.contentListView.setAdapter(null);
        this.tocListView.setAdapter(null);
        this.pictures.close();
        this.headerTitleGroup.setOnClickListener(null);
        this.topCloseButton.setOnClickListener(null);
        this.errorCloseButton.setOnClickListener(null);
        this.tocOverlay.setOnClickListener(null);
        this.tocCloseButton.setOnClickListener(null);
        this.tocOutlineTabButton.setOnClickListener(null);
        this.tocFullTabButton.setOnClickListener(null);
        this.tocPicturesTabButton.setOnClickListener(null);
        this.tocButton.setOnClickListener(null);
        this.fontDownButton.setOnClickListener(null);
        this.fontUpButton.setOnClickListener(null);
        this.pageUpButton.setOnClickListener(null);
        this.pageDownButton.setOnClickListener(null);
    }

    @Override
    protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        super.onSizeChanged(width, height, oldWidth, oldHeight);
        if (!released && width > 0) {
            applyResponsiveChrome(width);
            updateProgressBar(lastProgressPercent);
        }
    }

    @Override
    protected void onDetachedFromWindow() {
        if (!released && viewState == STATE_READY && navigation != null) {
            saveCurrentPosition();
        }
        super.onDetachedFromWindow();
    }

    private void triggerClose() {
        if (released) {
            return;
        }
        if (viewState == STATE_READY && navigation != null) {
            saveCurrentPosition();
        }
        Runnable pendingClose = this.closeAction;
        if (pendingClose != null) {
            pendingClose.run();
        }
    }

    private void applyStateVisibility() {
        if (viewState == STATE_LOADING) {
            this.loadingPanel.setVisibility(VISIBLE);
            this.contentListView.setVisibility(GONE);
            this.errorPanel.setVisibility(GONE);
            this.headerChapterView.setText(TEXT_LOADING_TITLE);
            this.headerMetaView.setText(TEXT_LOADING_SUBTITLE);
            updateProgressBar(0);
        } else if (viewState == STATE_READY) {
            this.loadingPanel.setVisibility(GONE);
            this.contentListView.setVisibility(VISIBLE);
            this.errorPanel.setVisibility(GONE);
        } else {
            this.loadingPanel.setVisibility(GONE);
            this.contentListView.setVisibility(GONE);
            this.errorPanel.setVisibility(VISIBLE);
        }
    }

    private void applyResponsiveChrome(int pixelWidth) {
        int effectiveWidth = pixelWidth > 0
                ? pixelWidth
                : getResources().getDisplayMetrics().widthPixels;
        float widthDp = effectiveWidth / Math.max(0.5f, density);
        boolean nextCompact = GuideNavigation.isCompactWidthDp(widthDp);
        this.compactLayout = nextCompact;

        if (nextCompact) {
            this.fontDownButton.setText(TEXT_FONT_DOWN_COMPACT);
            this.fontUpButton.setText(TEXT_FONT_UP_COMPACT);
            this.pageUpButton.setText(TEXT_PAGE_UP_COMPACT);
            this.pageDownButton.setText(TEXT_PAGE_DOWN_COMPACT);
            this.fontBadgeView.setVisibility(GONE);
            float compactTextSp = 14.0f;
            this.tocButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, compactTextSp);
            this.fontDownButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, compactTextSp);
            this.fontUpButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, compactTextSp);
            this.pageUpButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, compactTextSp);
            this.pageDownButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, compactTextSp);
        } else {
            this.fontDownButton.setText(TEXT_FONT_DOWN_WIDE);
            this.fontUpButton.setText(TEXT_FONT_UP_WIDE);
            this.pageUpButton.setText(TEXT_PAGE_UP_WIDE);
            this.pageDownButton.setText(TEXT_PAGE_DOWN_WIDE);
            this.fontBadgeView.setVisibility(VISIBLE);
            float wideTextSp = 15.0f;
            this.tocButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, wideTextSp);
            this.fontDownButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, wideTextSp);
            this.fontUpButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, wideTextSp);
            this.pageUpButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, wideTextSp);
            this.pageDownButton.setTextSize(TypedValue.COMPLEX_UNIT_SP, wideTextSp);
        }

        int drawerWidth = Math.min((int) (effectiveWidth * 0.86f), dpToPx(440));
        int minDrawerWidth = Math.min(effectiveWidth, dpToPx(280));
        ViewGroup.LayoutParams drawerParams = this.tocDrawerPanel.getLayoutParams();
        if (drawerParams != null) {
            int resolvedWidth = Math.max(minDrawerWidth, drawerWidth);
            if (drawerParams.width != resolvedWidth) {
                drawerParams.width = resolvedWidth;
                this.tocDrawerPanel.setLayoutParams(drawerParams);
            }
        }

        if (viewState == STATE_READY && navigation != null) {
            updateHeaderForCurrentLocation();
        }
    }

    private void updateControlsState() {
        boolean ready = viewState == STATE_READY && navigation != null && navigation.getRowCount() > 0;
        boolean hasToc = ready && navigation.hasTocEntries();
        boolean canDecrease = GuideNavigation.canDecreaseFontSize(fontSizeSp);
        boolean canIncrease = GuideNavigation.canIncreaseFontSize(fontSizeSp);

        setButtonEnabled(this.tocButton, hasToc, true);
        setButtonEnabled(this.fontDownButton, canDecrease, false);
        setButtonEnabled(this.fontUpButton, canIncrease, false);
        setButtonEnabled(this.pageUpButton, ready, false);
        setButtonEnabled(this.pageDownButton, ready, false);

        this.fontBadgeView.setText(fontSizeSp + "sp");
    }

    private void setButtonEnabled(TextView button, boolean enabled, boolean accentStyle) {
        button.setEnabled(enabled);
        if (!enabled) {
            button.setTextColor(COLOR_TEXT_DISABLED);
        } else if (accentStyle) {
            button.setTextColor(COLOR_TEXT_SECTION);
        } else {
            button.setTextColor(COLOR_TEXT_BRIGHT);
        }
    }

    private void changeFontSize(int nextFontSp) {
        if (released) {
            return;
        }
        int clampedFontSp = GuideNavigation.clampFontSizeSp(nextFontSp);
        if (clampedFontSp == this.fontSizeSp) {
            return;
        }
        int anchorRow = this.currentRowIndex;
        int anchorOffset = this.contentListView.getChildCount() > 0
                ? readCurrentFirstChildTop()
                : this.currentRowOffsetPx;
        this.fontSizeSp = clampedFontSp;
        this.currentRowOffsetPx = anchorOffset;
        saveFontSizePreference(clampedFontSp);
        updateControlsState();
        if (viewState == STATE_READY && navigation != null) {
            this.rowAdapter.notifyDataSetChanged();
            this.contentListView.setSelectionFromTop(anchorRow, anchorOffset);
            updateHeaderForCurrentLocation();
        }
    }

    private void scrollByPage(int direction) {
        if (released || viewState != STATE_READY || navigation == null) {
            return;
        }
        if (tocVisible) {
            setTocVisible(false);
        }
        int viewportHeight = this.contentListView.getHeight()
                - this.contentListView.getPaddingTop()
                - this.contentListView.getPaddingBottom();
        int pageStepPx = GuideNavigation.computePageStepPx(viewportHeight);
        if (pageStepPx <= 0) {
            return;
        }
        this.contentListView.scrollListBy(direction * pageStepPx);
        syncReadingPosition(true);
    }

    private void setTocVisible(boolean visible) {
        if (released) {
            return;
        }
        if (visible && (viewState != STATE_READY || navigation == null || !navigation.hasTocEntries())) {
            visible = false;
        }
        this.tocVisible = visible;
        this.tocOverlay.setVisibility(visible ? VISIBLE : GONE);
        if (visible) {
            refreshTocDrawer(true);
        }
    }

    private void refreshTocDrawer(boolean scrollToActive) {
        if (navigation == null) {
            this.tocAdapter.setEntries(Collections.<GuideNavigation.TocEntry>emptyList(), -1);
            this.tocSummaryView.setText("");
            this.tocModeBar.setVisibility(GONE);
            this.tocEmptyView.setVisibility(VISIBLE);
            this.tocListView.setVisibility(GONE);
            return;
        }

        boolean showOutlineTab = !navigation.getOutlineEntries().isEmpty();
        boolean showFullTab = navigation.hasHeadings();
        boolean showPicturesTab = navigation.hasPictures();
        int visibleTabCount = (showOutlineTab ? 1 : 0)
                + (showFullTab ? 1 : 0)
                + (showPicturesTab ? 1 : 0);

        this.tocOutlineTabButton.setVisibility(showOutlineTab ? VISIBLE : GONE);
        this.tocFullTabButton.setVisibility(showFullTab ? VISIBLE : GONE);
        this.tocPicturesTabButton.setVisibility(showPicturesTab ? VISIBLE : GONE);
        this.tocModeBar.setVisibility(visibleTabCount > 1 ? VISIBLE : GONE);
        applyTocTabMargins(showOutlineTab, showFullTab, showPicturesTab);

        this.tocMode = navigation.resolveTocMode(this.tocMode);
        updateTocTabAppearance();

        StringBuilder summaryBuilder = new StringBuilder();
        if (navigation.getChapterCount() > 0) {
            summaryBuilder.append(navigation.getChapterCount()).append(' ').append(TEXT_UNIT_CHAPTER);
        }
        if (navigation.getSectionCount() > 0) {
            if (summaryBuilder.length() > 0) {
                summaryBuilder.append(" \u00b7 ");
            }
            summaryBuilder.append(navigation.getSectionCount()).append(' ').append(TEXT_UNIT_SECTION);
        }
        if (showFullTab) {
            if (summaryBuilder.length() > 0) {
                summaryBuilder.append(" \u00b7 ");
            }
            summaryBuilder.append(navigation.getHeadingCount()).append(' ').append(TEXT_UNIT_HEADING);
        }
        if (showPicturesTab) {
            if (summaryBuilder.length() > 0) {
                summaryBuilder.append(" \u00b7 ");
            }
            summaryBuilder.append(navigation.getPictureCount()).append(' ').append(TEXT_UNIT_PICTURE);
        }
        this.tocSummaryView.setText(summaryBuilder.toString());

        List<GuideNavigation.TocEntry> entries;
        GuideNavigation.LocationInfo location = navigation.locationAt(this.currentRowIndex);
        int activeEntryIndex;
        if (this.tocMode == GuideNavigation.TOC_MODE_PICTURES) {
            entries = navigation.getPictureTocEntries();
            activeEntryIndex = location.pictureTocIndex;
        } else if (this.tocMode == GuideNavigation.TOC_MODE_FULL) {
            entries = navigation.getFullTocEntries();
            activeEntryIndex = location.fullTocIndex;
        } else {
            entries = navigation.getOutlineEntries();
            activeEntryIndex = location.outlineIndex;
        }
        if (activeEntryIndex >= entries.size()) {
            activeEntryIndex = entries.size() - 1;
        }

        this.tocAdapter.setEntries(entries, activeEntryIndex);
        boolean isEmpty = entries.isEmpty();
        this.tocEmptyView.setVisibility(isEmpty ? VISIBLE : GONE);
        this.tocListView.setVisibility(isEmpty ? GONE : VISIBLE);

        if (scrollToActive && !isEmpty) {
            int scrollIndex = activeEntryIndex >= 0 ? activeEntryIndex : 0;
            this.tocListView.setSelectionFromTop(scrollIndex, dpToPx(72));
        }
    }

    private void applyTocTabMargins(boolean showOutline, boolean showFull, boolean showPictures) {
        int gapPx = dpToPx(4);
        boolean seenAny = false;
        if (showOutline) {
            setTabMargin(this.tocOutlineTabButton, 0, (showFull || showPictures) ? gapPx : 0);
            seenAny = true;
        }
        if (showFull) {
            setTabMargin(this.tocFullTabButton, seenAny ? gapPx : 0, showPictures ? gapPx : 0);
            seenAny = true;
        }
        if (showPictures) {
            setTabMargin(this.tocPicturesTabButton, seenAny ? gapPx : 0, 0);
        }
    }

    private void setTabMargin(TextView tabButton, int leftPx, int rightPx) {
        ViewGroup.LayoutParams rawParams = tabButton.getLayoutParams();
        if (rawParams instanceof LinearLayout.LayoutParams) {
            LinearLayout.LayoutParams layoutParams = (LinearLayout.LayoutParams) rawParams;
            if (layoutParams.leftMargin != leftPx || layoutParams.rightMargin != rightPx) {
                layoutParams.leftMargin = leftPx;
                layoutParams.rightMargin = rightPx;
                tabButton.setLayoutParams(layoutParams);
            }
        }
    }

    private void updateTocTabAppearance() {
        applyTabStyle(this.tocOutlineTabButton, this.tocMode == GuideNavigation.TOC_MODE_OUTLINE);
        applyTabStyle(this.tocFullTabButton, this.tocMode == GuideNavigation.TOC_MODE_FULL);
        applyTabStyle(this.tocPicturesTabButton, this.tocMode == GuideNavigation.TOC_MODE_PICTURES);
    }

    private void applyTabStyle(TextView tabButton, boolean selected) {
        if (selected) {
            tabButton.setBackground(createButtonBackground(true));
            tabButton.setTextColor(COLOR_TEXT_SECTION);
        } else {
            tabButton.setBackground(createButtonBackground(false));
            tabButton.setTextColor(COLOR_TEXT_SECONDARY);
        }
    }

    private void jumpToRow(int targetRowIndex) {
        if (released || viewState != STATE_READY || navigation == null) {
            return;
        }
        int clampedRow = navigation.clampRowIndex(targetRowIndex);
        this.currentRowIndex = clampedRow;
        this.currentRowOffsetPx = 0;
        this.contentListView.setSelectionFromTop(clampedRow, 0);
        updateHeaderForCurrentLocation();
        savePositionValues(clampedRow, 0);
        setTocVisible(false);
    }

    private void syncReadingPosition(boolean persist) {
        if (released || viewState != STATE_READY || navigation == null) {
            return;
        }
        int clampedRow = this.contentListView.getChildCount() > 0
                ? navigation.clampRowIndex(this.contentListView.getFirstVisiblePosition())
                : this.currentRowIndex;
        int topOffset = this.contentListView.getChildCount() > 0
                ? readCurrentFirstChildTop()
                : this.currentRowOffsetPx;
        this.currentRowIndex = clampedRow;
        this.currentRowOffsetPx = topOffset;
        updateHeaderForCurrentLocation();
        if (persist) {
            savePositionValues(clampedRow, topOffset);
        }
    }

    private int readCurrentFirstChildTop() {
        if (this.contentListView.getChildCount() <= 0) {
            return 0;
        }
        View firstChild = this.contentListView.getChildAt(0);
        if (firstChild == null) {
            return 0;
        }
        int adjustedTop = firstChild.getTop() - this.contentListView.getPaddingTop();
        return Math.min(0, adjustedTop);
    }

    private void updateHeaderForCurrentLocation() {
        if (navigation == null) {
            return;
        }
        GuideNavigation.LocationInfo location = navigation.locationAt(this.currentRowIndex);
        this.headerChapterView.setText(location.chapterTitle);
        this.headerMetaView.setText(GuideNavigation.formatHeaderMeta(
                location,
                navigation.getRowCount(),
                this.fontSizeSp,
                this.compactLayout));
        updateProgressBar(location.progressPercent);
    }

    private void updateProgressBar(int percent) {
        int clampedPercent = Math.max(0, Math.min(100, percent));
        this.lastProgressPercent = clampedPercent;
        int trackWidth = this.progressTrackView.getWidth();
        if (trackWidth <= 0) {
            trackWidth = getWidth();
        }
        if (trackWidth <= 0) {
            return;
        }
        int targetWidth = (int) ((trackWidth * clampedPercent) / 100.0f);
        ViewGroup.LayoutParams fillParams = this.progressFillView.getLayoutParams();
        if (fillParams != null && fillParams.width != targetWidth) {
            fillParams.width = targetWidth;
            this.progressFillView.setLayoutParams(fillParams);
        }
    }

    private SharedPreferences openPreferences(Context context) {
        try {
            Context appContext = context.getApplicationContext();
            Context targetContext = appContext != null ? appContext : context;
            return targetContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
        } catch (RuntimeException ignored) {
            return null;
        }
    }

    private int readSavedFontSizeSp() {
        if (preferences == null) {
            return GuideNavigation.DEFAULT_FONT_SP;
        }
        try {
            int saved = preferences.getInt(KEY_FONT_SP, GuideNavigation.DEFAULT_FONT_SP);
            return GuideNavigation.clampFontSizeSp(saved);
        } catch (RuntimeException ignored) {
            return GuideNavigation.DEFAULT_FONT_SP;
        }
    }

    private void saveFontSizePreference(int fontSp) {
        if (preferences == null) {
            return;
        }
        try {
            preferences.edit().putInt(KEY_FONT_SP, fontSp).apply();
        } catch (RuntimeException ignored) {
            return;
        }
    }

    private GuideNavigation.RestoreTarget resolveSavedRestore(GuideNavigation targetNavigation) {
        if (preferences == null) {
            return new GuideNavigation.RestoreTarget(0, 0, false);
        }
        try {
            String savedRevision = preferences.getString(KEY_REVISION, "");
            int savedRow = preferences.getInt(KEY_ROW_INDEX, 0);
            int savedOffset = preferences.getInt(KEY_ROW_OFFSET_PX, 0);
            String savedChapter = preferences.getString(KEY_CHAPTER_TITLE, "");
            String savedSection = preferences.getString(KEY_SECTION_TITLE, "");
            return targetNavigation.resolveRestore(
                    savedRevision,
                    savedRow,
                    savedOffset,
                    savedChapter,
                    savedSection);
        } catch (RuntimeException ignored) {
            return new GuideNavigation.RestoreTarget(0, 0, false);
        }
    }

    private void saveCurrentPosition() {
        if (navigation == null) {
            return;
        }
        int clampedRow = this.contentListView.getChildCount() > 0
                ? navigation.clampRowIndex(this.contentListView.getFirstVisiblePosition())
                : this.currentRowIndex;
        int topOffset = this.contentListView.getChildCount() > 0
                ? readCurrentFirstChildTop()
                : this.currentRowOffsetPx;
        this.currentRowIndex = clampedRow;
        this.currentRowOffsetPx = topOffset;
        savePositionValues(clampedRow, topOffset);
    }

    private void savePositionValues(int rowIndex, int offsetPx) {
        if (preferences == null || navigation == null) {
            return;
        }
        GuideNavigation.LocationInfo location = navigation.locationAt(rowIndex);
        try {
            preferences.edit()
                    .putInt(KEY_FONT_SP, this.fontSizeSp)
                    .putString(KEY_REVISION, navigation.getRevision())
                    .putInt(KEY_ROW_INDEX, location.rowIndex)
                    .putInt(KEY_ROW_OFFSET_PX, Math.min(0, offsetPx))
                    .putString(KEY_CHAPTER_TITLE, location.chapterTitle)
                    .putString(KEY_SECTION_TITLE, location.sectionTitle)
                    .apply();
        } catch (RuntimeException ignored) {
            return;
        }
    }

    private GuideNavigation.TableData getCachedTable(int rowIndex, String rawText) {
        GuideNavigation.TableData cached = this.tableCache.get(rowIndex);
        if (cached == null) {
            cached = GuideNavigation.parseTable(rawText);
            this.tableCache.put(rowIndex, cached);
        }
        return cached;
    }

    private LinearLayout buildLoadingPanel(Context context) {
        LinearLayout wrapper = new LinearLayout(context);
        wrapper.setOrientation(LinearLayout.VERTICAL);
        wrapper.setGravity(Gravity.CENTER);
        wrapper.setPadding(dpToPx(24), dpToPx(24), dpToPx(24), dpToPx(24));

        LinearLayout card = new LinearLayout(context);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setGravity(Gravity.CENTER_HORIZONTAL);
        card.setBackground(createRoundedDrawable(
                COLOR_SURFACE_ELEVATED, COLOR_DIVIDER, dpToPx(1), dpToPx(12)));
        card.setPadding(dpToPx(28), dpToPx(26), dpToPx(28), dpToPx(26));

        ProgressBar spinner = new ProgressBar(context);
        spinner.setIndeterminate(true);
        spinner.setIndeterminateTintList(ColorStateList.valueOf(COLOR_ACCENT_TEAL));
        card.addView(spinner, new LinearLayout.LayoutParams(dpToPx(42), dpToPx(42)));

        TextView titleView = new TextView(context);
        titleView.setText(TEXT_LOADING_TITLE);
        titleView.setTextColor(COLOR_TEXT_BRIGHT);
        titleView.setTypeface(Typeface.DEFAULT_BOLD);
        titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17.0f);
        titleView.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        titleParams.topMargin = dpToPx(14);
        card.addView(titleView, titleParams);

        TextView subtitleView = new TextView(context);
        subtitleView.setText(TEXT_LOADING_SUBTITLE);
        subtitleView.setTextColor(COLOR_TEXT_SECONDARY);
        subtitleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.0f);
        subtitleView.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams subParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        subParams.topMargin = dpToPx(6);
        card.addView(subtitleView, subParams);

        wrapper.addView(card, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        return wrapper;
    }

    private View buildFooterView(Context context) {
        LinearLayout footer = new LinearLayout(context);
        footer.setOrientation(LinearLayout.VERTICAL);
        footer.setGravity(Gravity.CENTER_HORIZONTAL);
        footer.setPadding(dpToPx(20), dpToPx(22), dpToPx(20), dpToPx(34));

        View rule = new View(context);
        rule.setBackgroundColor(COLOR_DIVIDER);
        footer.addView(rule, new LinearLayout.LayoutParams(dpToPx(96), dpToPx(1)));

        TextView sourceView = new TextView(context);
        sourceView.setText(TEXT_FOOTER_SOURCE);
        sourceView.setTextColor(COLOR_TEXT_SECONDARY);
        sourceView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.0f);
        sourceView.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams sourceParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        sourceParams.topMargin = dpToPx(12);
        footer.addView(sourceView, sourceParams);

        TextView modeView = new TextView(context);
        modeView.setText(TEXT_FOOTER_MODE);
        modeView.setTextColor(COLOR_TEXT_DISABLED);
        modeView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
        modeView.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams modeParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        modeParams.topMargin = dpToPx(4);
        footer.addView(modeView, modeParams);

        return footer;
    }

    private TextView createActionButton(Context context, String label, boolean accentStyle) {
        TextView button = new TextView(context);
        button.setText(label);
        button.setTextColor(accentStyle ? COLOR_TEXT_SECTION : COLOR_TEXT_BRIGHT);
        button.setTypeface(Typeface.DEFAULT_BOLD);
        button.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.0f);
        button.setGravity(Gravity.CENTER);
        button.setSingleLine(true);
        button.setEllipsize(TextUtils.TruncateAt.END);
        button.setMinimumHeight(dpToPx(50));
        button.setPadding(dpToPx(6), dpToPx(8), dpToPx(6), dpToPx(8));
        button.setBackground(createButtonBackground(accentStyle));
        button.setClickable(true);
        button.setFocusable(false);
        button.setFocusableInTouchMode(false);
        return button;
    }

    private LinearLayout.LayoutParams createBottomButtonParams(
            float weight,
            int leftMarginPx,
            int rightMarginPx) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
                0,
                dpToPx(50),
                weight);
        params.leftMargin = leftMarginPx;
        params.rightMargin = rightMarginPx;
        return params;
    }

    private StateListDrawable createButtonBackground(boolean accentStyle) {
        int radiusPx = dpToPx(10);
        int strokePx = dpToPx(1);
        int normalFill = accentStyle ? COLOR_ACCENT_TEAL_BG : COLOR_BUTTON_BG;
        int pressedFill = accentStyle ? COLOR_ACCENT_TEAL_PRESSED : COLOR_BUTTON_PRESSED;
        int normalStroke = accentStyle ? COLOR_ACCENT_TEAL : COLOR_BUTTON_STROKE;

        StateListDrawable states = new StateListDrawable();
        states.addState(
                new int[] { -android.R.attr.state_enabled },
                createRoundedDrawable(COLOR_BUTTON_DISABLED, COLOR_DIVIDER, strokePx, radiusPx));
        states.addState(
                new int[] { android.R.attr.state_pressed },
                createRoundedDrawable(pressedFill, normalStroke, strokePx, radiusPx));
        states.addState(
                new int[] {},
                createRoundedDrawable(normalFill, normalStroke, strokePx, radiusPx));
        return states;
    }

    private GradientDrawable createRoundedDrawable(
            int fillColor,
            int strokeColor,
            int strokeWidthPx,
            int radiusPx) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setShape(GradientDrawable.RECTANGLE);
        drawable.setColor(fillColor);
        drawable.setCornerRadius(radiusPx);
        if (strokeWidthPx > 0) {
            drawable.setStroke(strokeWidthPx, strokeColor);
        }
        return drawable;
    }

    private GradientDrawable createTopRoundedDrawable(int fillColor, int radiusPx) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setShape(GradientDrawable.RECTANGLE);
        drawable.setColor(fillColor);
        drawable.setCornerRadii(new float[] {
                radiusPx, radiusPx,
                radiusPx, radiusPx,
                0.0f, 0.0f,
                0.0f, 0.0f
        });
        return drawable;
    }

    private int dpToPx(int dpValue) {
        return Math.round(dpValue * density);
    }

    private static int viewTypeForKind(String kind) {
        if (GuideNavigation.KIND_CHAPTER.equals(kind)) {
            return VIEW_TYPE_CHAPTER;
        }
        if (GuideNavigation.KIND_SECTION.equals(kind)) {
            return VIEW_TYPE_SECTION;
        }
        if (GuideNavigation.KIND_HEADING.equals(kind)) {
            return VIEW_TYPE_HEADING;
        }
        if (GuideNavigation.KIND_NOTE.equals(kind)) {
            return VIEW_TYPE_NOTE;
        }
        if (GuideNavigation.KIND_TABLE.equals(kind)) {
            return VIEW_TYPE_TABLE;
        }
        if (GuideNavigation.KIND_IMAGE.equals(kind)) {
            return VIEW_TYPE_IMAGE;
        }
        return VIEW_TYPE_BODY;
    }

    private final class GuideRowAdapter extends BaseAdapter {
        private final Context adapterContext;

        GuideRowAdapter(Context context) {
            this.adapterContext = context;
        }

        @Override
        public int getCount() {
            return navigation == null ? 0 : navigation.getRowCount();
        }

        @Override
        public Object getItem(int position) {
            return navigation == null ? null : navigation.getRow(position);
        }

        @Override
        public long getItemId(int position) {
            return position;
        }

        @Override
        public int getViewTypeCount() {
            return VIEW_TYPE_COUNT;
        }

        @Override
        public int getItemViewType(int position) {
            if (navigation == null) {
                return VIEW_TYPE_BODY;
            }
            return viewTypeForKind(navigation.getRow(position).kind);
        }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            GuideNavigation.RowData row = navigation.getRow(position);
            int viewType = viewTypeForKind(row.kind);

            if (viewType == VIEW_TYPE_TABLE) {
                return bindTableView(position, row.text, convertView);
            }
            if (viewType == VIEW_TYPE_IMAGE) {
                return pictures.bind(convertView, row.text, fontSizeSp);
            }

            TextRowHolder holder;
            View rowView = convertView;
            if (rowView == null || !(rowView.getTag() instanceof TextRowHolder)) {
                holder = createTextRowHolder(viewType);
                rowView = holder.rootView;
                rowView.setTag(holder);
            } else {
                holder = (TextRowHolder) rowView.getTag();
            }

            if (holder.boundFontSp != fontSizeSp) {
                applyTypography(holder, viewType, fontSizeSp);
                holder.boundFontSp = fontSizeSp;
            }
            holder.primaryTextView.setText(row.text);
            return rowView;
        }

        private TextRowHolder createTextRowHolder(int viewType) {
            int horizontalPad = dpToPx(18);
            if (viewType == VIEW_TYPE_CHAPTER) {
                LinearLayout outer = new LinearLayout(adapterContext);
                outer.setOrientation(LinearLayout.VERTICAL);
                outer.setPadding(horizontalPad, dpToPx(18), horizontalPad, dpToPx(8));

                LinearLayout card = new LinearLayout(adapterContext);
                card.setOrientation(LinearLayout.VERTICAL);
                card.setBackground(createRoundedDrawable(
                        COLOR_CHAPTER_BG, COLOR_DIVIDER, dpToPx(1), dpToPx(10)));

                View accentBar = new View(adapterContext);
                accentBar.setBackground(createTopRoundedDrawable(COLOR_ACCENT_TEAL, dpToPx(10)));
                card.addView(accentBar, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        dpToPx(3)));

                TextView badgeView = new TextView(adapterContext);
                badgeView.setText(TEXT_CHAPTER_TAG);
                badgeView.setTextColor(COLOR_ACCENT_GOLD);
                badgeView.setTypeface(Typeface.DEFAULT_BOLD);
                badgeView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
                badgeView.setPadding(dpToPx(16), dpToPx(12), dpToPx(16), dpToPx(2));
                card.addView(badgeView, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                TextView titleView = new TextView(adapterContext);
                titleView.setTextColor(COLOR_TEXT_BRIGHT);
                titleView.setTypeface(Typeface.DEFAULT_BOLD);
                titleView.setLineSpacing(dpToPx(3), 1.25f);
                titleView.setPadding(dpToPx(16), dpToPx(2), dpToPx(16), dpToPx(14));
                card.addView(titleView, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                outer.addView(card, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));
                return new TextRowHolder(outer, titleView);
            }

            if (viewType == VIEW_TYPE_SECTION) {
                LinearLayout outer = new LinearLayout(adapterContext);
                outer.setOrientation(LinearLayout.VERTICAL);
                outer.setPadding(horizontalPad, dpToPx(16), horizontalPad, dpToPx(6));

                LinearLayout headerRow = new LinearLayout(adapterContext);
                headerRow.setOrientation(LinearLayout.HORIZONTAL);
                headerRow.setGravity(Gravity.CENTER_VERTICAL);

                View marker = new View(adapterContext);
                marker.setBackground(createRoundedDrawable(COLOR_ACCENT_TEAL, 0, 0, dpToPx(2)));
                LinearLayout.LayoutParams markerParams = new LinearLayout.LayoutParams(
                        dpToPx(4),
                        dpToPx(22));
                markerParams.rightMargin = dpToPx(10);
                headerRow.addView(marker, markerParams);

                TextView sectionView = new TextView(adapterContext);
                sectionView.setTextColor(COLOR_TEXT_SECTION);
                sectionView.setTypeface(Typeface.DEFAULT_BOLD);
                sectionView.setLineSpacing(dpToPx(2), 1.28f);
                headerRow.addView(sectionView, new LinearLayout.LayoutParams(
                        0,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        1.0f));

                outer.addView(headerRow, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                View underline = new View(adapterContext);
                underline.setBackgroundColor(COLOR_DIVIDER);
                LinearLayout.LayoutParams lineParams = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        dpToPx(1));
                lineParams.topMargin = dpToPx(8);
                outer.addView(underline, lineParams);

                return new TextRowHolder(outer, sectionView);
            }

            if (viewType == VIEW_TYPE_HEADING) {
                LinearLayout outer = new LinearLayout(adapterContext);
                outer.setOrientation(LinearLayout.HORIZONTAL);
                outer.setGravity(Gravity.CENTER_VERTICAL);
                outer.setPadding(horizontalPad, dpToPx(12), horizontalPad, dpToPx(4));

                View marker = new View(adapterContext);
                marker.setBackground(createRoundedDrawable(COLOR_ACCENT_GOLD, 0, 0, dpToPx(3)));
                LinearLayout.LayoutParams markerParams = new LinearLayout.LayoutParams(
                        dpToPx(6),
                        dpToPx(6));
                markerParams.rightMargin = dpToPx(8);
                outer.addView(marker, markerParams);

                TextView headingView = new TextView(adapterContext);
                headingView.setTextColor(COLOR_TEXT_HEADING);
                headingView.setTypeface(Typeface.DEFAULT_BOLD);
                headingView.setLineSpacing(dpToPx(2), 1.3f);
                outer.addView(headingView, new LinearLayout.LayoutParams(
                        0,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        1.0f));

                return new TextRowHolder(outer, headingView);
            }

            if (viewType == VIEW_TYPE_NOTE) {
                LinearLayout outer = new LinearLayout(adapterContext);
                outer.setOrientation(LinearLayout.VERTICAL);
                outer.setPadding(horizontalPad, dpToPx(6), horizontalPad, dpToPx(8));

                LinearLayout card = new LinearLayout(adapterContext);
                card.setOrientation(LinearLayout.HORIZONTAL);
                card.setBackground(createRoundedDrawable(
                        COLOR_NOTE_BG, COLOR_TABLE_BORDER, dpToPx(1), dpToPx(8)));

                View goldBar = new View(adapterContext);
                goldBar.setBackgroundColor(COLOR_ACCENT_GOLD);
                card.addView(goldBar, new LinearLayout.LayoutParams(
                        dpToPx(4),
                        ViewGroup.LayoutParams.MATCH_PARENT));

                LinearLayout textColumn = new LinearLayout(adapterContext);
                textColumn.setOrientation(LinearLayout.VERTICAL);
                textColumn.setPadding(dpToPx(12), dpToPx(10), dpToPx(14), dpToPx(12));

                TextView tagView = new TextView(adapterContext);
                tagView.setText(TEXT_NOTE_TAG);
                tagView.setTextColor(COLOR_ACCENT_GOLD);
                tagView.setTypeface(Typeface.DEFAULT_BOLD);
                tagView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
                textColumn.addView(tagView, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                TextView noteTextView = new TextView(adapterContext);
                noteTextView.setTextColor(COLOR_TEXT_BRIGHT);
                noteTextView.setLineSpacing(dpToPx(3), 1.38f);
                LinearLayout.LayoutParams noteParams = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT);
                noteParams.topMargin = dpToPx(4);
                textColumn.addView(noteTextView, noteParams);

                card.addView(textColumn, new LinearLayout.LayoutParams(
                        0,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        1.0f));
                outer.addView(card, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));
                return new TextRowHolder(outer, noteTextView);
            }

            LinearLayout bodyOuter = new LinearLayout(adapterContext);
            bodyOuter.setOrientation(LinearLayout.VERTICAL);
            bodyOuter.setPadding(horizontalPad, dpToPx(4), horizontalPad, dpToPx(6));

            TextView bodyView = new TextView(adapterContext);
            bodyView.setTextColor(COLOR_TEXT_PRIMARY);
            bodyView.setLineSpacing(dpToPx(4), 1.44f);
            bodyOuter.addView(bodyView, new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT));
            return new TextRowHolder(bodyOuter, bodyView);
        }

        private void applyTypography(TextRowHolder holder, int viewType, int bodySp) {
            float resolvedSp;
            if (viewType == VIEW_TYPE_CHAPTER) {
                resolvedSp = Math.min(34.0f, bodySp + 4.0f);
            } else if (viewType == VIEW_TYPE_SECTION) {
                resolvedSp = Math.min(32.0f, bodySp + 2.5f);
            } else if (viewType == VIEW_TYPE_HEADING) {
                resolvedSp = Math.min(31.0f, bodySp + 1.0f);
            } else if (viewType == VIEW_TYPE_NOTE) {
                resolvedSp = Math.max(15.0f, bodySp - 1.0f);
            } else {
                resolvedSp = bodySp;
            }
            holder.primaryTextView.setTextSize(TypedValue.COMPLEX_UNIT_SP, resolvedSp);
        }

        private View bindTableView(int position, String rawText, View convertView) {
            TableRowHolder holder;
            View rowView = convertView;
            if (rowView == null || !(rowView.getTag() instanceof TableRowHolder)) {
                int horizontalPad = dpToPx(16);
                LinearLayout outer = new LinearLayout(adapterContext);
                outer.setOrientation(LinearLayout.VERTICAL);
                outer.setPadding(horizontalPad, dpToPx(8), horizontalPad, dpToPx(10));

                LinearLayout frame = new LinearLayout(adapterContext);
                frame.setOrientation(LinearLayout.VERTICAL);
                frame.setBackground(createRoundedDrawable(
                        COLOR_TABLE_BG, COLOR_TABLE_BORDER, dpToPx(1), dpToPx(8)));

                TextView captionView = new TextView(adapterContext);
                captionView.setTextColor(COLOR_ACCENT_TEAL);
                captionView.setTypeface(Typeface.DEFAULT_BOLD);
                captionView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
                captionView.setPadding(dpToPx(12), dpToPx(7), dpToPx(12), dpToPx(6));
                frame.addView(captionView, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                View captionRule = new View(adapterContext);
                captionRule.setBackgroundColor(COLOR_TABLE_BORDER);
                frame.addView(captionRule, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        dpToPx(1)));

                TableHorizontalScrollView scrollView = new TableHorizontalScrollView(adapterContext);
                scrollView.setFillViewport(true);
                scrollView.setHorizontalScrollBarEnabled(true);
                scrollView.setFocusable(false);
                scrollView.setFocusableInTouchMode(false);

                TableLayout tableLayout = new TableLayout(adapterContext);
                tableLayout.setStretchAllColumns(true);
                scrollView.addView(tableLayout, new HorizontalScrollView.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                frame.addView(scrollView, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));
                outer.addView(frame, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                holder = new TableRowHolder(outer, captionView, scrollView, tableLayout);
                rowView = outer;
                rowView.setTag(holder);
            } else {
                holder = (TableRowHolder) rowView.getTag();
            }

            boolean rowChanged = holder.boundRowIndex != position;
            if (rowChanged || holder.boundFontSp != fontSizeSp) {
                GuideNavigation.TableData tableData = getCachedTable(position, rawText);
                holder.captionView.setText(tableData.columnCount > 1
                        ? TEXT_TABLE_SCROLL_HINT
                        : TEXT_TABLE_SINGLE);
                populateTableGrid(holder.tableLayout, tableData, Math.max(14.0f, fontSizeSp - 2.0f));
                holder.boundRowIndex = position;
                holder.boundFontSp = fontSizeSp;
                if (rowChanged) {
                    holder.scrollView.scrollTo(0, 0);
                }
            }
            return rowView;
        }

        private void populateTableGrid(
                TableLayout tableLayout,
                GuideNavigation.TableData tableData,
                float cellSp) {
            tableLayout.removeAllViews();
            if (tableData.isEmpty()) {
                return;
            }
            int cellPadH = dpToPx(11);
            int cellPadV = dpToPx(8);
            int maxCellWidthPx = dpToPx(280);
            int borderPx = dpToPx(1);

            if (!tableData.headers.isEmpty()) {
                TableRow headerRow = new TableRow(adapterContext);
                headerRow.setBackgroundColor(COLOR_TABLE_HEADER);
                for (int colIndex = 0; colIndex < tableData.headers.size(); colIndex++) {
                    TextView headerCell = createTableCell(
                            tableData.headers.get(colIndex),
                            cellSp,
                            true,
                            COLOR_TEXT_BRIGHT,
                            COLOR_TABLE_HEADER,
                            cellPadH,
                            cellPadV,
                            maxCellWidthPx,
                            borderPx);
                    headerRow.addView(headerCell);
                }
                tableLayout.addView(headerRow);
            }

            for (int rowIndex = 0; rowIndex < tableData.bodyRows.size(); rowIndex++) {
                List<String> rowCells = tableData.bodyRows.get(rowIndex);
                int rowColor = (rowIndex % 2 == 0) ? COLOR_TABLE_BG : COLOR_TABLE_ROW_ALT;
                TableRow bodyRow = new TableRow(adapterContext);
                bodyRow.setBackgroundColor(rowColor);
                for (int colIndex = 0; colIndex < rowCells.size(); colIndex++) {
                    TextView cellView = createTableCell(
                            rowCells.get(colIndex),
                            cellSp,
                            false,
                            COLOR_TEXT_PRIMARY,
                            rowColor,
                            cellPadH,
                            cellPadV,
                            maxCellWidthPx,
                            borderPx);
                    bodyRow.addView(cellView);
                }
                tableLayout.addView(bodyRow);
            }
        }

        private TextView createTableCell(
                String text,
                float cellSp,
                boolean bold,
                int textColor,
                int fillColor,
                int padH,
                int padV,
                int maxWidthPx,
                int borderPx) {
            TextView cell = new TextView(adapterContext);
            cell.setText(text);
            cell.setTextColor(textColor);
            cell.setTextSize(TypedValue.COMPLEX_UNIT_SP, cellSp);
            if (bold) {
                cell.setTypeface(Typeface.DEFAULT_BOLD);
            }
            cell.setLineSpacing(dpToPx(2), 1.3f);
            cell.setPadding(padH, padV, padH, padV);
            cell.setMaxWidth(maxWidthPx);
            cell.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
            GradientDrawable cellBorder = new GradientDrawable();
            cellBorder.setShape(GradientDrawable.RECTANGLE);
            cellBorder.setColor(fillColor);
            cellBorder.setStroke(borderPx, COLOR_TABLE_BORDER);
            cell.setBackground(cellBorder);
            TableRow.LayoutParams cellParams = new TableRow.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.MATCH_PARENT);
            cell.setLayoutParams(cellParams);
            return cell;
        }
    }

    private final class TocAdapter extends BaseAdapter {
        private final Context adapterContext;
        private List<GuideNavigation.TocEntry> entries;
        private int activeIndex;

        TocAdapter(Context context) {
            this.adapterContext = context;
            this.entries = Collections.emptyList();
            this.activeIndex = -1;
        }

        void setEntries(List<GuideNavigation.TocEntry> nextEntries, int nextActiveIndex) {
            this.entries = nextEntries == null
                    ? Collections.<GuideNavigation.TocEntry>emptyList()
                    : nextEntries;
            this.activeIndex = nextActiveIndex;
            notifyDataSetChanged();
        }

        @Override
        public int getCount() {
            return entries.size();
        }

        @Override
        public Object getItem(int position) {
            return entries.get(position);
        }

        @Override
        public long getItemId(int position) {
            return position;
        }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            TocItemHolder holder;
            View itemView = convertView;
            if (itemView == null || !(itemView.getTag() instanceof TocItemHolder)) {
                LinearLayout rowLayout = new LinearLayout(adapterContext);
                rowLayout.setOrientation(LinearLayout.HORIZONTAL);
                rowLayout.setGravity(Gravity.CENTER_VERTICAL);
                rowLayout.setMinimumHeight(dpToPx(48));

                View markerView = new View(adapterContext);
                rowLayout.addView(markerView, new LinearLayout.LayoutParams(dpToPx(4), dpToPx(24)));

                LinearLayout textColumn = new LinearLayout(adapterContext);
                textColumn.setOrientation(LinearLayout.VERTICAL);
                LinearLayout.LayoutParams textColumnParams = new LinearLayout.LayoutParams(
                        0,
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        1.0f);
                textColumnParams.leftMargin = dpToPx(10);
                textColumnParams.rightMargin = dpToPx(8);
                rowLayout.addView(textColumn, textColumnParams);

                TextView titleView = new TextView(adapterContext);
                titleView.setMaxLines(2);
                titleView.setEllipsize(TextUtils.TruncateAt.END);
                titleView.setLineSpacing(dpToPx(1), 1.2f);
                textColumn.addView(titleView, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                TextView subtitleView = new TextView(adapterContext);
                subtitleView.setTextColor(COLOR_TEXT_SECONDARY);
                subtitleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
                subtitleView.setSingleLine(true);
                subtitleView.setEllipsize(TextUtils.TruncateAt.END);
                LinearLayout.LayoutParams subtitleParams = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT);
                subtitleParams.topMargin = dpToPx(2);
                textColumn.addView(subtitleView, subtitleParams);

                TextView countView = new TextView(adapterContext);
                countView.setTextColor(COLOR_ACCENT_GOLD);
                countView.setTypeface(Typeface.DEFAULT_BOLD);
                countView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.0f);
                countView.setSingleLine(true);
                rowLayout.addView(countView, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                TextView badgeView = new TextView(adapterContext);
                badgeView.setText(TEXT_CURRENT_BADGE);
                badgeView.setTextColor(COLOR_ACCENT_GOLD);
                badgeView.setTypeface(Typeface.DEFAULT_BOLD);
                badgeView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.0f);
                badgeView.setPadding(dpToPx(7), dpToPx(3), dpToPx(7), dpToPx(3));
                badgeView.setBackground(createRoundedDrawable(
                        COLOR_ACCENT_GOLD_BG, COLOR_ACCENT_GOLD, dpToPx(1), dpToPx(6)));
                rowLayout.addView(badgeView, new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.WRAP_CONTENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT));

                holder = new TocItemHolder(
                        rowLayout,
                        markerView,
                        titleView,
                        subtitleView,
                        countView,
                        badgeView);
                itemView = rowLayout;
                itemView.setTag(holder);
            } else {
                holder = (TocItemHolder) itemView.getTag();
            }

            final GuideNavigation.TocEntry entry = entries.get(position);
            if (!entry.selectable) {
                holder.rootView.setMinimumHeight(dpToPx(38));
                holder.rootView.setPadding(dpToPx(14), dpToPx(8), dpToPx(14), dpToPx(8));
                holder.rootView.setBackgroundColor(COLOR_SURFACE_ELEVATED);
                holder.markerView.setBackground(createRoundedDrawable(COLOR_ACCENT_GOLD, 0, 0, dpToPx(2)));
                holder.titleView.setTypeface(Typeface.DEFAULT_BOLD);
                holder.titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
                holder.titleView.setTextColor(COLOR_ACCENT_GOLD);
                holder.titleView.setText(entry.title);
                holder.subtitleView.setVisibility(GONE);
                holder.countView.setText(entry.subtitle);
                holder.countView.setVisibility(entry.subtitle.isEmpty() ? GONE : VISIBLE);
                holder.badgeView.setVisibility(GONE);
                holder.rootView.setOnClickListener(null);
                holder.rootView.setClickable(false);
                return itemView;
            }

            boolean isActive = position == activeIndex;
            boolean isPictureItem = GuideNavigation.KIND_IMAGE.equals(entry.kind);
            int leftPadPx;
            int minHeightPx;
            if (isPictureItem) {
                leftPadPx = dpToPx(22);
                minHeightPx = dpToPx(52);
                holder.markerView.setBackground(createRoundedDrawable(COLOR_ACCENT_TEAL, 0, 0, dpToPx(2)));
                holder.titleView.setTypeface(Typeface.DEFAULT_BOLD);
                holder.titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.0f);
                holder.titleView.setTextColor(COLOR_TEXT_BRIGHT);
                holder.subtitleView.setText(entry.subtitle);
                holder.subtitleView.setVisibility(entry.subtitle.isEmpty() ? GONE : VISIBLE);
            } else if (entry.level == 0) {
                leftPadPx = dpToPx(14);
                minHeightPx = dpToPx(52);
                holder.markerView.setBackground(createRoundedDrawable(COLOR_ACCENT_GOLD, 0, 0, dpToPx(2)));
                holder.titleView.setTypeface(Typeface.DEFAULT_BOLD);
                holder.titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15.0f);
                holder.titleView.setTextColor(COLOR_TEXT_BRIGHT);
                holder.subtitleView.setVisibility(GONE);
            } else if (entry.level == 1) {
                leftPadPx = dpToPx(28);
                minHeightPx = dpToPx(48);
                holder.markerView.setBackground(createRoundedDrawable(COLOR_ACCENT_TEAL, 0, 0, dpToPx(2)));
                holder.titleView.setTypeface(Typeface.DEFAULT);
                holder.titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14.0f);
                holder.titleView.setTextColor(COLOR_TEXT_SECTION);
                holder.subtitleView.setVisibility(GONE);
            } else {
                leftPadPx = dpToPx(42);
                minHeightPx = dpToPx(48);
                holder.markerView.setBackground(createRoundedDrawable(COLOR_TEXT_DISABLED, 0, 0, dpToPx(2)));
                holder.titleView.setTypeface(Typeface.DEFAULT);
                holder.titleView.setTextSize(TypedValue.COMPLEX_UNIT_SP, 13.5f);
                holder.titleView.setTextColor(COLOR_TEXT_SECONDARY);
                holder.subtitleView.setVisibility(GONE);
            }

            holder.countView.setVisibility(GONE);
            holder.rootView.setMinimumHeight(minHeightPx);
            holder.rootView.setPadding(leftPadPx, dpToPx(10), dpToPx(14), dpToPx(10));
            if (isActive) {
                holder.rootView.setBackgroundColor(COLOR_ACCENT_TEAL_BG);
            } else if (!isPictureItem && entry.level == 0) {
                holder.rootView.setBackgroundColor(COLOR_SURFACE_ELEVATED);
            } else {
                holder.rootView.setBackgroundColor(COLOR_SURFACE);
            }

            holder.titleView.setText(entry.title);
            holder.badgeView.setVisibility(isActive ? VISIBLE : GONE);
            holder.rootView.setClickable(true);
            holder.rootView.setOnClickListener(new OnClickListener() {
                @Override
                public void onClick(View clickedView) {
                    jumpToRow(entry.rowIndex);
                }
            });
            return itemView;
        }
    }

    private static final class TextRowHolder {
        final View rootView;
        final TextView primaryTextView;
        int boundFontSp;

        TextRowHolder(View rootView, TextView primaryTextView) {
            this.rootView = rootView;
            this.primaryTextView = primaryTextView;
            this.boundFontSp = -1;
        }
    }

    private static final class TableRowHolder {
        final View rootView;
        final TextView captionView;
        final TableHorizontalScrollView scrollView;
        final TableLayout tableLayout;
        int boundRowIndex;
        int boundFontSp;

        TableRowHolder(
                View rootView,
                TextView captionView,
                TableHorizontalScrollView scrollView,
                TableLayout tableLayout) {
            this.rootView = rootView;
            this.captionView = captionView;
            this.scrollView = scrollView;
            this.tableLayout = tableLayout;
            this.boundRowIndex = -1;
            this.boundFontSp = -1;
        }
    }

    private static final class TocItemHolder {
        final LinearLayout rootView;
        final View markerView;
        final TextView titleView;
        final TextView subtitleView;
        final TextView countView;
        final TextView badgeView;

        TocItemHolder(
                LinearLayout rootView,
                View markerView,
                TextView titleView,
                TextView subtitleView,
                TextView countView,
                TextView badgeView) {
            this.rootView = rootView;
            this.markerView = markerView;
            this.titleView = titleView;
            this.subtitleView = subtitleView;
            this.countView = countView;
            this.badgeView = badgeView;
        }
    }

    private static final class TableHorizontalScrollView extends HorizontalScrollView {
        private final int touchSlop;
        private float downPosX;
        private float downPosY;
        private boolean draggingHorizontal;
        private boolean draggingVertical;

        TableHorizontalScrollView(Context context) {
            super(context);
            this.touchSlop = ViewConfiguration.get(context).getScaledTouchSlop();
        }

        @Override
        public boolean onInterceptTouchEvent(MotionEvent event) {
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN) {
                downPosX = event.getX();
                downPosY = event.getY();
                draggingHorizontal = false;
                draggingVertical = false;
                requestParentDisallow(false);
            } else if (action == MotionEvent.ACTION_MOVE) {
                float deltaX = Math.abs(event.getX() - downPosX);
                float deltaY = Math.abs(event.getY() - downPosY);
                if (!draggingHorizontal && !draggingVertical) {
                    if (deltaX > touchSlop && deltaX > deltaY) {
                        if (canScrollHorizontally(-1) || canScrollHorizontally(1)) {
                            draggingHorizontal = true;
                            requestParentDisallow(true);
                        }
                    } else if (deltaY > touchSlop && deltaY >= deltaX) {
                        draggingVertical = true;
                        requestParentDisallow(false);
                    }
                }
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                draggingHorizontal = false;
                draggingVertical = false;
                requestParentDisallow(false);
            }
            return super.onInterceptTouchEvent(event);
        }

        @Override
        public boolean onTouchEvent(MotionEvent event) {
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_MOVE && !draggingHorizontal && !draggingVertical) {
                float deltaX = Math.abs(event.getX() - downPosX);
                float deltaY = Math.abs(event.getY() - downPosY);
                if (deltaX > touchSlop && deltaX > deltaY) {
                    if (canScrollHorizontally(-1) || canScrollHorizontally(1)) {
                        draggingHorizontal = true;
                        requestParentDisallow(true);
                    }
                } else if (deltaY > touchSlop && deltaY >= deltaX) {
                    draggingVertical = true;
                    requestParentDisallow(false);
                }
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                draggingHorizontal = false;
                draggingVertical = false;
                requestParentDisallow(false);
            }
            return super.onTouchEvent(event);
        }

        private void requestParentDisallow(boolean disallow) {
            ViewParent parent = getParent();
            if (parent != null) {
                parent.requestDisallowInterceptTouchEvent(disallow);
            }
        }
    }
}
