package org.nx2a.guide;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

final class GuideNavigation {
    static final String KIND_CHAPTER = "chapter";
    static final String KIND_SECTION = "section";
    static final String KIND_HEADING = "heading";
    static final String KIND_BODY = "body";
    static final String KIND_NOTE = "note";
    static final String KIND_TABLE = "table";
    static final String KIND_IMAGE = "image";

    static final int TOC_MODE_OUTLINE = 0;
    static final int TOC_MODE_FULL = 1;
    static final int TOC_MODE_PICTURES = 2;

    static final int DEFAULT_FONT_SP = 20;
    static final int MIN_FONT_SP = 16;
    static final int MAX_FONT_SP = 30;
    static final int[] FONT_STEPS_SP = new int[] { 16, 18, 20, 22, 24, 26, 28, 30 };

    static final float COMPACT_WIDTH_DP = 420.0f;
    static final String DEFAULT_BOOK_TITLE = "\u79bb\u7ebf\u653b\u7565";
    static final String SOURCE_ATTRIBUTION = "\u8f68\u8ff9\u7cfb\u5217 \u2013 Cafe";
    static final String FALLBACK_PICTURE_PREFIX = "\u914d\u56fe ";
    static final String UNIT_PICTURE = "\u56fe";

    static final class RowData {
        final String kind;
        final String text;

        RowData(String rawKind, String rawText) {
            this.kind = normalizeKind(rawKind);
            this.text = rawText == null ? "" : rawText;
        }
    }

    static final class TocEntry {
        final int rowIndex;
        final String kind;
        final String title;
        final String chapterTitle;
        final String subtitle;
        final int level;
        final boolean selectable;

        TocEntry(int rowIndex, String kind, String title, String chapterTitle, int level) {
            this(rowIndex, kind, title, chapterTitle, "", level, true);
        }

        TocEntry(
                int rowIndex,
                String kind,
                String title,
                String chapterTitle,
                String subtitle,
                int level,
                boolean selectable) {
            this.rowIndex = rowIndex;
            this.kind = kind;
            this.title = title;
            this.chapterTitle = chapterTitle;
            this.subtitle = subtitle == null ? "" : subtitle;
            this.level = level;
            this.selectable = selectable;
        }
    }

    static final class LocationInfo {
        final int rowIndex;
        final String chapterTitle;
        final String sectionTitle;
        final String headingTitle;
        final int outlineIndex;
        final int fullTocIndex;
        final int pictureTocIndex;
        final int progressPercent;

        LocationInfo(
                int rowIndex,
                String chapterTitle,
                String sectionTitle,
                String headingTitle,
                int outlineIndex,
                int fullTocIndex,
                int pictureTocIndex,
                int progressPercent) {
            this.rowIndex = rowIndex;
            this.chapterTitle = chapterTitle;
            this.sectionTitle = sectionTitle;
            this.headingTitle = headingTitle;
            this.outlineIndex = outlineIndex;
            this.fullTocIndex = fullTocIndex;
            this.pictureTocIndex = pictureTocIndex;
            this.progressPercent = progressPercent;
        }
    }

    static final class RestoreTarget {
        final int rowIndex;
        final int offsetPx;
        final boolean matchedAnchor;

        RestoreTarget(int rowIndex, int offsetPx, boolean matchedAnchor) {
            this.rowIndex = rowIndex;
            this.offsetPx = offsetPx;
            this.matchedAnchor = matchedAnchor;
        }
    }

    static final class TableData {
        final List<String> headers;
        final List<List<String>> bodyRows;
        final int columnCount;

        TableData(List<String> headers, List<List<String>> bodyRows, int columnCount) {
            this.headers = headers;
            this.bodyRows = bodyRows;
            this.columnCount = columnCount;
        }

        boolean isEmpty() {
            return headers.isEmpty() && bodyRows.isEmpty();
        }
    }

    private static final class PictureRecord {
        final int rowIndex;
        final String chapterTitle;
        final String sectionTitle;
        final String caption;

        PictureRecord(int rowIndex, String chapterTitle, String sectionTitle, String caption) {
            this.rowIndex = rowIndex;
            this.chapterTitle = chapterTitle;
            this.sectionTitle = sectionTitle;
            this.caption = caption;
        }
    }

    private final String revision;
    private final List<RowData> rows;
    private final List<TocEntry> outlineEntries;
    private final List<TocEntry> fullTocEntries;
    private final List<TocEntry> pictureTocEntries;
    private final String[] chapterTitleByRow;
    private final String[] sectionTitleByRow;
    private final String[] headingTitleByRow;
    private final int[] outlineIndexByRow;
    private final int[] fullTocIndexByRow;
    private final int[] pictureTocIndexByRow;
    private final int chapterCount;
    private final int sectionCount;
    private final int headingCount;
    private final int pictureCount;

    GuideNavigation(String rawRevision, List<RowData> rawRows) {
        this.revision = rawRevision == null ? "" : rawRevision.trim();
        List<RowData> copiedRows = new ArrayList<RowData>();
        if (rawRows != null) {
            for (int rowIndex = 0; rowIndex < rawRows.size(); rowIndex++) {
                RowData item = rawRows.get(rowIndex);
                if (item != null) {
                    copiedRows.add(item);
                }
            }
        }
        this.rows = Collections.unmodifiableList(copiedRows);

        int rowCount = this.rows.size();
        this.chapterTitleByRow = new String[rowCount];
        this.sectionTitleByRow = new String[rowCount];
        this.headingTitleByRow = new String[rowCount];
        this.outlineIndexByRow = new int[rowCount];
        this.fullTocIndexByRow = new int[rowCount];
        this.pictureTocIndexByRow = new int[rowCount];

        List<TocEntry> builtOutline = new ArrayList<TocEntry>();
        List<TocEntry> builtFullToc = new ArrayList<TocEntry>();
        List<PictureRecord> collectedPictures = new ArrayList<PictureRecord>();

        String activeChapter = DEFAULT_BOOK_TITLE;
        String activeSection = "";
        String activeHeading = "";
        int activeOutlineIndex = -1;
        int activeFullTocIndex = -1;
        int foundChapters = 0;
        int foundSections = 0;
        int foundHeadings = 0;

        for (int rowIndex = 0; rowIndex < rowCount; rowIndex++) {
            RowData currentRow = this.rows.get(rowIndex);
            String rowKind = currentRow.kind;

            if (KIND_CHAPTER.equals(rowKind)) {
                String compactTitle = compactHeadingText(currentRow.text);
                activeChapter = compactTitle.isEmpty() ? DEFAULT_BOOK_TITLE : compactTitle;
                activeSection = "";
                activeHeading = "";
                TocEntry entry = new TocEntry(rowIndex, KIND_CHAPTER, activeChapter, activeChapter, 0);
                builtOutline.add(entry);
                builtFullToc.add(entry);
                activeOutlineIndex = builtOutline.size() - 1;
                activeFullTocIndex = builtFullToc.size() - 1;
                foundChapters++;
            } else if (KIND_SECTION.equals(rowKind)) {
                String compactTitle = compactHeadingText(currentRow.text);
                activeSection = compactTitle;
                activeHeading = "";
                if (!compactTitle.isEmpty()) {
                    TocEntry entry = new TocEntry(rowIndex, KIND_SECTION, compactTitle, activeChapter, 1);
                    builtOutline.add(entry);
                    builtFullToc.add(entry);
                    activeOutlineIndex = builtOutline.size() - 1;
                    activeFullTocIndex = builtFullToc.size() - 1;
                    foundSections++;
                }
            } else if (KIND_HEADING.equals(rowKind)) {
                String compactTitle = compactHeadingText(currentRow.text);
                activeHeading = compactTitle;
                if (!compactTitle.isEmpty()) {
                    TocEntry entry = new TocEntry(rowIndex, KIND_HEADING, compactTitle, activeChapter, 2);
                    builtFullToc.add(entry);
                    activeFullTocIndex = builtFullToc.size() - 1;
                    foundHeadings++;
                }
            } else if (KIND_IMAGE.equals(rowKind)) {
                int ordinal = collectedPictures.size() + 1;
                String caption = extractImageCaption(currentRow.text, ordinal);
                collectedPictures.add(new PictureRecord(rowIndex, activeChapter, activeSection, caption));
            }

            this.chapterTitleByRow[rowIndex] = activeChapter;
            this.sectionTitleByRow[rowIndex] = activeSection;
            this.headingTitleByRow[rowIndex] = activeHeading;
            this.outlineIndexByRow[rowIndex] = activeOutlineIndex;
            this.fullTocIndexByRow[rowIndex] = activeFullTocIndex;
            this.pictureTocIndexByRow[rowIndex] = -1;
        }

        List<TocEntry> builtPictures = new ArrayList<TocEntry>();
        int[] pictureEntryIndexByRow = new int[rowCount];
        for (int rowIndex = 0; rowIndex < rowCount; rowIndex++) {
            pictureEntryIndexByRow[rowIndex] = -1;
        }

        int groupStart = 0;
        while (groupStart < collectedPictures.size()) {
            String groupChapter = collectedPictures.get(groupStart).chapterTitle;
            int groupEnd = groupStart + 1;
            while (groupEnd < collectedPictures.size()
                    && groupChapter.equals(collectedPictures.get(groupEnd).chapterTitle)) {
                groupEnd++;
            }
            int groupSize = groupEnd - groupStart;
            int firstPictureRow = collectedPictures.get(groupStart).rowIndex;
            builtPictures.add(new TocEntry(
                    firstPictureRow,
                    KIND_CHAPTER,
                    groupChapter,
                    groupChapter,
                    groupSize + " " + UNIT_PICTURE,
                    0,
                    false));
            for (int picIndex = groupStart; picIndex < groupEnd; picIndex++) {
                PictureRecord record = collectedPictures.get(picIndex);
                String hintSubtitle = record.sectionTitle.isEmpty()
                        ? record.chapterTitle
                        : record.chapterTitle + " \u00b7 " + record.sectionTitle;
                int entryPosition = builtPictures.size();
                builtPictures.add(new TocEntry(
                        record.rowIndex,
                        KIND_IMAGE,
                        record.caption,
                        record.chapterTitle,
                        hintSubtitle,
                        1,
                        true));
                pictureEntryIndexByRow[record.rowIndex] = entryPosition;
            }
            groupStart = groupEnd;
        }

        int activePictureTocIndex = -1;
        for (int rowIndex = 0; rowIndex < rowCount; rowIndex++) {
            if (pictureEntryIndexByRow[rowIndex] >= 0) {
                activePictureTocIndex = pictureEntryIndexByRow[rowIndex];
            }
            this.pictureTocIndexByRow[rowIndex] = activePictureTocIndex;
        }

        this.outlineEntries = Collections.unmodifiableList(builtOutline);
        this.fullTocEntries = Collections.unmodifiableList(builtFullToc);
        this.pictureTocEntries = Collections.unmodifiableList(builtPictures);
        this.chapterCount = foundChapters;
        this.sectionCount = foundSections;
        this.headingCount = foundHeadings;
        this.pictureCount = collectedPictures.size();
    }

    static String normalizeKind(String rawKind) {
        if (rawKind == null) {
            return KIND_BODY;
        }
        String trimmed = rawKind.trim();
        if (KIND_CHAPTER.equals(trimmed)
                || KIND_SECTION.equals(trimmed)
                || KIND_HEADING.equals(trimmed)
                || KIND_BODY.equals(trimmed)
                || KIND_NOTE.equals(trimmed)
                || KIND_TABLE.equals(trimmed)
                || KIND_IMAGE.equals(trimmed)) {
            return trimmed;
        }
        return KIND_BODY;
    }

    static String compactHeadingText(String rawText) {
        if (rawText == null) {
            return "";
        }
        String normalized = rawText.replace('\r', '\n').trim();
        int newlinePos = normalized.indexOf('\n');
        if (newlinePos >= 0) {
            normalized = normalized.substring(0, newlinePos).trim();
        }
        return normalized;
    }

    static String extractImageCaption(String rawText, int ordinal) {
        String fallback = FALLBACK_PICTURE_PREFIX + Math.max(1, ordinal);
        if (rawText == null || rawText.isEmpty()) {
            return fallback;
        }
        String candidate = rawText;
        int tabPos = rawText.indexOf('\t');
        if (tabPos == 64 && isHexSequence(rawText, 0, 64)) {
            candidate = rawText.substring(65);
        } else if (tabPos >= 16 && isHexSequence(rawText, 0, tabPos)) {
            candidate = rawText.substring(tabPos + 1);
        } else {
            String trimmedRaw = rawText.trim();
            if (trimmedRaw.length() >= 32 && isHexSequence(trimmedRaw, 0, trimmedRaw.length())) {
                return fallback;
            }
        }
        String cleaned = compactHeadingText(candidate);
        if (cleaned.isEmpty()) {
            return fallback;
        }
        if (cleaned.length() >= 32 && isHexSequence(cleaned, 0, cleaned.length())) {
            return fallback;
        }
        return cleaned;
    }

    private static boolean isHexSequence(String text, int startIndex, int endIndex) {
        if (endIndex <= startIndex || endIndex > text.length()) {
            return false;
        }
        for (int charIndex = startIndex; charIndex < endIndex; charIndex++) {
            char symbol = text.charAt(charIndex);
            boolean isDigit = symbol >= '0' && symbol <= '9';
            boolean isLowerHex = symbol >= 'a' && symbol <= 'f';
            boolean isUpperHex = symbol >= 'A' && symbol <= 'F';
            if (!isDigit && !isLowerHex && !isUpperHex) {
                return false;
            }
        }
        return true;
    }

    static int clampFontSizeSp(int requestedSp) {
        if (requestedSp <= MIN_FONT_SP) {
            return MIN_FONT_SP;
        }
        if (requestedSp >= MAX_FONT_SP) {
            return MAX_FONT_SP;
        }
        int bestStep = DEFAULT_FONT_SP;
        int smallestGap = Integer.MAX_VALUE;
        for (int stepIndex = 0; stepIndex < FONT_STEPS_SP.length; stepIndex++) {
            int candidate = FONT_STEPS_SP[stepIndex];
            int gap = Math.abs(candidate - requestedSp);
            if (gap < smallestGap) {
                smallestGap = gap;
                bestStep = candidate;
            }
        }
        return bestStep;
    }

    static int decreaseFontSizeSp(int currentSp) {
        int clamped = clampFontSizeSp(currentSp);
        for (int stepIndex = FONT_STEPS_SP.length - 1; stepIndex > 0; stepIndex--) {
            if (FONT_STEPS_SP[stepIndex] == clamped) {
                return FONT_STEPS_SP[stepIndex - 1];
            }
        }
        return MIN_FONT_SP;
    }

    static int increaseFontSizeSp(int currentSp) {
        int clamped = clampFontSizeSp(currentSp);
        for (int stepIndex = 0; stepIndex < FONT_STEPS_SP.length - 1; stepIndex++) {
            if (FONT_STEPS_SP[stepIndex] == clamped) {
                return FONT_STEPS_SP[stepIndex + 1];
            }
        }
        return MAX_FONT_SP;
    }

    static boolean canDecreaseFontSize(int currentSp) {
        return clampFontSizeSp(currentSp) > MIN_FONT_SP;
    }

    static boolean canIncreaseFontSize(int currentSp) {
        return clampFontSizeSp(currentSp) < MAX_FONT_SP;
    }

    static int computePageStepPx(int viewportHeightPx) {
        if (viewportHeightPx <= 0) {
            return 0;
        }
        int step = (int) (viewportHeightPx * 0.85f);
        return Math.max(1, step);
    }

    static boolean isCompactWidthDp(float widthDp) {
        return widthDp < COMPACT_WIDTH_DP;
    }

    static TableData parseTable(String rawText) {
        if (rawText == null || rawText.trim().isEmpty()) {
            return new TableData(
                    Collections.<String>emptyList(),
                    Collections.<List<String>>emptyList(),
                    0);
        }
        String normalized = rawText.replace("\r\n", "\n").replace('\r', '\n');
        String[] rawLines = normalized.split("\n", -1);
        List<String[]> parsedLines = new ArrayList<String[]>();
        int maxColumns = 0;

        for (int lineIndex = 0; lineIndex < rawLines.length; lineIndex++) {
            String line = rawLines[lineIndex];
            if (line.trim().isEmpty()) {
                continue;
            }
            String[] cells = line.split("\t", -1);
            if (cells.length > maxColumns) {
                maxColumns = cells.length;
            }
            parsedLines.add(cells);
        }

        if (parsedLines.isEmpty() || maxColumns == 0) {
            return new TableData(
                    Collections.<String>emptyList(),
                    Collections.<List<String>>emptyList(),
                    0);
        }

        List<List<String>> normalizedRows = new ArrayList<List<String>>(parsedLines.size());
        for (int lineIndex = 0; lineIndex < parsedLines.size(); lineIndex++) {
            String[] cells = parsedLines.get(lineIndex);
            List<String> paddedRow = new ArrayList<String>(maxColumns);
            for (int colIndex = 0; colIndex < maxColumns; colIndex++) {
                String cellValue = colIndex < cells.length ? cells[colIndex].trim() : "";
                paddedRow.add(cellValue);
            }
            normalizedRows.add(Collections.unmodifiableList(paddedRow));
        }

        if (normalizedRows.size() == 1) {
            return new TableData(
                    Collections.<String>emptyList(),
                    Collections.unmodifiableList(normalizedRows),
                    maxColumns);
        }

        List<String> headers = normalizedRows.get(0);
        List<List<String>> bodyRows = Collections.unmodifiableList(
                normalizedRows.subList(1, normalizedRows.size()));
        return new TableData(headers, bodyRows, maxColumns);
    }

    static String formatHeaderMeta(
            LocationInfo location,
            int totalRows,
            int fontSp,
            boolean includeFontSp) {
        StringBuilder builder = new StringBuilder();
        if (location != null && !location.sectionTitle.isEmpty()) {
            builder.append(location.sectionTitle);
        }
        if (totalRows > 0 && location != null) {
            if (builder.length() > 0) {
                builder.append(" \u00b7 ");
            }
            builder.append(location.rowIndex + 1).append('/').append(totalRows);
        }
        if (includeFontSp) {
            if (builder.length() > 0) {
                builder.append(" \u00b7 ");
            }
            builder.append(clampFontSizeSp(fontSp)).append("sp");
        }
        if (builder.length() > 0) {
            builder.append(" \u00b7 ");
        }
        builder.append(SOURCE_ATTRIBUTION);
        return builder.toString();
    }

    String getRevision() {
        return revision;
    }

    int getRowCount() {
        return rows.size();
    }

    RowData getRow(int rowIndex) {
        return rows.get(rowIndex);
    }

    List<TocEntry> getOutlineEntries() {
        return outlineEntries;
    }

    List<TocEntry> getFullTocEntries() {
        return fullTocEntries;
    }

    List<TocEntry> getPictureTocEntries() {
        return pictureTocEntries;
    }

    int getChapterCount() {
        return chapterCount;
    }

    int getSectionCount() {
        return sectionCount;
    }

    int getHeadingCount() {
        return headingCount;
    }

    int getPictureCount() {
        return pictureCount;
    }

    boolean hasHeadings() {
        return headingCount > 0;
    }

    boolean hasPictures() {
        return pictureCount > 0;
    }

    boolean hasTocEntries() {
        return !fullTocEntries.isEmpty() || !pictureTocEntries.isEmpty();
    }

    int resolveTocMode(int requestedMode) {
        if (requestedMode == TOC_MODE_PICTURES) {
            if (hasPictures()) {
                return TOC_MODE_PICTURES;
            }
            if (!outlineEntries.isEmpty()) {
                return TOC_MODE_OUTLINE;
            }
            if (!fullTocEntries.isEmpty()) {
                return TOC_MODE_FULL;
            }
            return TOC_MODE_OUTLINE;
        }
        if (requestedMode == TOC_MODE_FULL) {
            if (hasHeadings()) {
                return TOC_MODE_FULL;
            }
            if (!outlineEntries.isEmpty()) {
                return TOC_MODE_OUTLINE;
            }
            if (hasPictures()) {
                return TOC_MODE_PICTURES;
            }
            return TOC_MODE_OUTLINE;
        }
        if (!outlineEntries.isEmpty()) {
            return TOC_MODE_OUTLINE;
        }
        if (!fullTocEntries.isEmpty()) {
            return TOC_MODE_FULL;
        }
        if (hasPictures()) {
            return TOC_MODE_PICTURES;
        }
        return TOC_MODE_OUTLINE;
    }

    LocationInfo locationAt(int requestedRowIndex) {
        int rowCount = rows.size();
        if (rowCount == 0) {
            return new LocationInfo(0, DEFAULT_BOOK_TITLE, "", "", -1, -1, -1, 0);
        }
        int clampedIndex = clampRowIndex(requestedRowIndex);
        int percent;
        if (rowCount <= 1) {
            percent = 100;
        } else {
            percent = (int) Math.round((clampedIndex * 100.0d) / (rowCount - 1));
        }
        return new LocationInfo(
                clampedIndex,
                chapterTitleByRow[clampedIndex],
                sectionTitleByRow[clampedIndex],
                headingTitleByRow[clampedIndex],
                outlineIndexByRow[clampedIndex],
                fullTocIndexByRow[clampedIndex],
                pictureTocIndexByRow[clampedIndex],
                percent);
    }

    int clampRowIndex(int requestedRowIndex) {
        int rowCount = rows.size();
        if (rowCount == 0 || requestedRowIndex <= 0) {
            return 0;
        }
        if (requestedRowIndex >= rowCount) {
            return rowCount - 1;
        }
        return requestedRowIndex;
    }

    RestoreTarget resolveRestore(
            String savedRevision,
            int savedRowIndex,
            int savedOffsetPx,
            String savedChapterTitle,
            String savedSectionTitle) {
        if (rows.isEmpty()) {
            return new RestoreTarget(0, 0, false);
        }
        String normalizedSavedRev = savedRevision == null ? "" : savedRevision.trim();
        if (revision.equals(normalizedSavedRev)) {
            int clampedIndex = clampRowIndex(savedRowIndex);
            int clampedOffset = Math.min(0, savedOffsetPx);
            return new RestoreTarget(clampedIndex, clampedOffset, true);
        }
        String normalizedChapter = savedChapterTitle == null ? "" : savedChapterTitle.trim();
        String normalizedSection = savedSectionTitle == null ? "" : savedSectionTitle.trim();

        if (!normalizedChapter.isEmpty() && !normalizedSection.isEmpty()) {
            for (int entryIndex = 0; entryIndex < outlineEntries.size(); entryIndex++) {
                TocEntry entry = outlineEntries.get(entryIndex);
                if (KIND_SECTION.equals(entry.kind)
                        && normalizedChapter.equals(entry.chapterTitle)
                        && normalizedSection.equals(entry.title)) {
                    return new RestoreTarget(entry.rowIndex, 0, true);
                }
            }
        }
        if (!normalizedChapter.isEmpty()) {
            for (int entryIndex = 0; entryIndex < outlineEntries.size(); entryIndex++) {
                TocEntry entry = outlineEntries.get(entryIndex);
                if (KIND_CHAPTER.equals(entry.kind) && normalizedChapter.equals(entry.title)) {
                    return new RestoreTarget(entry.rowIndex, 0, true);
                }
            }
        }
        return new RestoreTarget(0, 0, false);
    }
}
