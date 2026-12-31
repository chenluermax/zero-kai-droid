package org.nx2a.guide;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;

public final class GuideNavigationTest {
    private static int passedCount;

    private static void check(String name, boolean condition) {
        if (!condition) {
            throw new AssertionError("FAILED: " + name);
        }
        passedCount++;
        System.out.println("PASS " + name);
    }

    private static List<GuideNavigation.RowData> sampleBookRows() {
        return Arrays.asList(
                new GuideNavigation.RowData("body", "\u524d\u7f6e\u8bf4\u660e"),
                new GuideNavigation.RowData("chapter", "\u5e8f\u7ae0 \u7279\u52a1\u652f\u63f4\u79d1"),
                new GuideNavigation.RowData("note", "DP\u8981\u70b9\uff1a\u6ce8\u610f\u5bf9\u8bdd\u9009\u9879"),
                new GuideNavigation.RowData("section", "\u7b2c1\u5929"),
                new GuideNavigation.RowData("heading", "\u5730\u4e0b\u7a7a\u95f4\u63a2\u7d22"),
                new GuideNavigation.RowData("body", "\u6cbf\u4e3b\u8def\u524d\u8fdb\u5e76\u56de\u6536\u5b9d\u7bb1\u3002"),
                new GuideNavigation.RowData("table", "\u7f16\u53f7\t\u5b9d\u7bb1\t\u5907\u6ce8\n01\t\u56de\u590d\u836f\t\u5fc5\u62ff"),
                new GuideNavigation.RowData("image", "  img/ch0_map.webp\t\u5730\u4e0b\u7a7a\u95f4\u5730\u56fe  "),
                new GuideNavigation.RowData("section", "\u7b2c2\u5929"),
                new GuideNavigation.RowData("body", "\u5b8c\u6210\u59d4\u6258\u540e\u8fd4\u56de\u652f\u63f4\u79d1\u3002"),
                new GuideNavigation.RowData("chapter", "\u7b2c\u4e00\u7ae0 \u795e\u72fc\u4e4b\u5348\u540e\n\u526f\u6807\u9898\u5ffd\u7565"),
                new GuideNavigation.RowData("section", "\u7b2c1\u5929"),
                new GuideNavigation.RowData("heading", "\u652f\u7ebf\u59d4\u6258"),
                new GuideNavigation.RowData("body", "\u68c0\u67e5\u7ec8\u7aef\u63a5\u53d6\u59d4\u6258\u3002")
        );
    }

    private static void testKindNormalization() {
        check("kind_chapter", "chapter".equals(GuideNavigation.normalizeKind("chapter")));
        check("kind_section", "section".equals(GuideNavigation.normalizeKind(" section ")));
        check("kind_heading", "heading".equals(GuideNavigation.normalizeKind("heading")));
        check("kind_body", "body".equals(GuideNavigation.normalizeKind("body")));
        check("kind_note", "note".equals(GuideNavigation.normalizeKind("note")));
        check("kind_table", "table".equals(GuideNavigation.normalizeKind("table")));
        check("kind_image", "image".equals(GuideNavigation.normalizeKind("image")));
        check("kind_image_trimmed", "image".equals(GuideNavigation.normalizeKind(" image ")));
        check("kind_unknown_fallback", "body".equals(GuideNavigation.normalizeKind("custom")));
        check("kind_null_fallback", "body".equals(GuideNavigation.normalizeKind(null)));
    }

    private static void testOutlineAndLocations() {
        GuideNavigation nav = new GuideNavigation("rev-2026-01", sampleBookRows());
        check("row_count", nav.getRowCount() == 14);
        check("chapter_count", nav.getChapterCount() == 2);
        check("section_count", nav.getSectionCount() == 3);
        check("heading_count", nav.getHeadingCount() == 2);
        check("has_toc_and_headings", nav.hasTocEntries() && nav.hasHeadings());
        check("image_row_text_preserved_verbatim",
                "image".equals(nav.getRow(7).kind)
                        && "  img/ch0_map.webp\t\u5730\u4e0b\u7a7a\u95f4\u5730\u56fe  ".equals(nav.getRow(7).text));

        List<GuideNavigation.TocEntry> outline = nav.getOutlineEntries();
        List<GuideNavigation.TocEntry> fullToc = nav.getFullTocEntries();
        check("outline_size_chapters_and_days", outline.size() == 5);
        check("full_toc_size_with_headings", fullToc.size() == 7);
        check("multiline_chapter_compacted",
                "\u7b2c\u4e00\u7ae0 \u795e\u72fc\u4e4b\u5348\u540e".equals(outline.get(3).title));
        check("outline_levels",
                outline.get(0).level == 0
                        && outline.get(1).level == 1
                        && outline.get(2).level == 1
                        && outline.get(3).level == 0
                        && outline.get(4).level == 1);
        check("full_toc_heading_level", fullToc.get(2).level == 2 && fullToc.get(2).rowIndex == 4);

        GuideNavigation.LocationInfo beforeChapter = nav.locationAt(0);
        check("before_chapter_fallback_title",
                GuideNavigation.DEFAULT_BOOK_TITLE.equals(beforeChapter.chapterTitle)
                        && beforeChapter.sectionTitle.isEmpty()
                        && beforeChapter.outlineIndex == -1
                        && beforeChapter.progressPercent == 0);

        GuideNavigation.LocationInfo chapterNote = nav.locationAt(2);
        check("chapter_note_location",
                "\u5e8f\u7ae0 \u7279\u52a1\u652f\u63f4\u79d1".equals(chapterNote.chapterTitle)
                        && chapterNote.sectionTitle.isEmpty()
                        && chapterNote.outlineIndex == 0);

        GuideNavigation.LocationInfo midHeading = nav.locationAt(6);
        check("mid_heading_location",
                "\u5e8f\u7ae0 \u7279\u52a1\u652f\u63f4\u79d1".equals(midHeading.chapterTitle)
                        && "\u7b2c1\u5929".equals(midHeading.sectionTitle)
                        && "\u5730\u4e0b\u7a7a\u95f4\u63a2\u7d22".equals(midHeading.headingTitle)
                        && midHeading.outlineIndex == 1
                        && midHeading.fullTocIndex == 2
                        && midHeading.progressPercent == 46);

        GuideNavigation.LocationInfo imageLocation = nav.locationAt(7);
        check("image_row_inherits_location_not_toc",
                "\u5e8f\u7ae0 \u7279\u52a1\u652f\u63f4\u79d1".equals(imageLocation.chapterTitle)
                        && "\u7b2c1\u5929".equals(imageLocation.sectionTitle)
                        && "\u5730\u4e0b\u7a7a\u95f4\u63a2\u7d22".equals(imageLocation.headingTitle)
                        && imageLocation.outlineIndex == 1
                        && imageLocation.fullTocIndex == 2);

        GuideNavigation.LocationInfo dayTwo = nav.locationAt(9);
        check("section_clears_previous_heading",
                "\u7b2c2\u5929".equals(dayTwo.sectionTitle)
                        && dayTwo.headingTitle.isEmpty()
                        && dayTwo.outlineIndex == 2
                        && dayTwo.fullTocIndex == 3);

        GuideNavigation.LocationInfo endClamped = nav.locationAt(999);
        check("location_clamps_high",
                endClamped.rowIndex == 13
                        && endClamped.progressPercent == 100
                        && "\u7b2c\u4e00\u7ae0 \u795e\u72fc\u4e4b\u5348\u540e".equals(endClamped.chapterTitle)
                        && "\u7b2c1\u5929".equals(endClamped.sectionTitle));

        GuideNavigation.LocationInfo lowClamped = nav.locationAt(-5);
        check("location_clamps_low", lowClamped.rowIndex == 0 && lowClamped.progressPercent == 0);
    }

    private static void testFontScaleAndPagination() {
        check("default_font_is_20sp", GuideNavigation.DEFAULT_FONT_SP == 20);
        check("clamp_below_min", GuideNavigation.clampFontSizeSp(10) == 16);
        check("clamp_above_max", GuideNavigation.clampFontSizeSp(42) == 30);
        check("clamp_odd_snaps_to_step", GuideNavigation.clampFontSizeSp(21) == 20);

        int current = GuideNavigation.MIN_FONT_SP;
        int stepsUp = 0;
        while (GuideNavigation.canIncreaseFontSize(current)) {
            int next = GuideNavigation.increaseFontSizeSp(current);
            check("font_step_strictly_increases_" + stepsUp, next > current);
            current = next;
            stepsUp++;
        }
        check("font_reaches_max_30sp", current == 30 && stepsUp == 7);
        check("font_max_clamped", GuideNavigation.increaseFontSizeSp(30) == 30);

        int stepsDown = 0;
        while (GuideNavigation.canDecreaseFontSize(current)) {
            int prev = GuideNavigation.decreaseFontSizeSp(current);
            check("font_step_strictly_decreases_" + stepsDown, prev < current);
            current = prev;
            stepsDown++;
        }
        check("font_reaches_min_16sp", current == 16 && stepsDown == 7);
        check("font_min_clamped", GuideNavigation.decreaseFontSizeSp(16) == 16);

        check("page_step_zero_viewport", GuideNavigation.computePageStepPx(0) == 0);
        check("page_step_negative_viewport", GuideNavigation.computePageStepPx(-100) == 0);
        check("page_step_85_percent", GuideNavigation.computePageStepPx(1000) == 850);
        check("page_step_tiny_positive", GuideNavigation.computePageStepPx(1) == 1);

        check("compact_width_narrow", GuideNavigation.isCompactWidthDp(360.0f));
        check("compact_width_boundary", !GuideNavigation.isCompactWidthDp(420.0f));
        check("compact_width_wide", !GuideNavigation.isCompactWidthDp(540.0f));
    }

    private static void testRestoreTargets() {
        GuideNavigation nav = new GuideNavigation("rev-v2", sampleBookRows());

        GuideNavigation.RestoreTarget exact = nav.resolveRestore(
                "rev-v2", 7, -44, "\u5e8f\u7ae0 \u7279\u52a1\u652f\u63f4\u79d1", "\u7b2c1\u5929");
        check("restore_same_revision_exact_on_image_row",
                exact.rowIndex == 7 && exact.offsetPx == -44 && exact.matchedAnchor);

        GuideNavigation.RestoreTarget clampedOffsetAndRow = nav.resolveRestore(
                "rev-v2", 500, 25, "", "");
        check("restore_same_revision_clamps",
                clampedOffsetAndRow.rowIndex == 13
                        && clampedOffsetAndRow.offsetPx == 0
                        && clampedOffsetAndRow.matchedAnchor);

        GuideNavigation.RestoreTarget relinkSection = nav.resolveRestore(
                "rev-v1",
                2,
                -30,
                "\u7b2c\u4e00\u7ae0 \u795e\u72fc\u4e4b\u5348\u540e",
                "\u7b2c1\u5929");
        check("restore_new_revision_matches_chapter_and_day",
                relinkSection.rowIndex == 11
                        && relinkSection.offsetPx == 0
                        && relinkSection.matchedAnchor);

        GuideNavigation.RestoreTarget relinkChapter = nav.resolveRestore(
                "rev-v1",
                2,
                -30,
                "\u7b2c\u4e00\u7ae0 \u795e\u72fc\u4e4b\u5348\u540e",
                "\u5df2\u6539\u540d\u5929\u6570");
        check("restore_new_revision_falls_back_to_chapter",
                relinkChapter.rowIndex == 10
                        && relinkChapter.offsetPx == 0
                        && relinkChapter.matchedAnchor);

        GuideNavigation.RestoreTarget unmapped = nav.resolveRestore(
                "rev-v1", 8, -10, "\u4e0d\u5b58\u5728\u7ae0\u8282", "\u7b2c9\u5929");
        check("restore_new_revision_unmatched_starts_at_top",
                unmapped.rowIndex == 0 && unmapped.offsetPx == 0 && !unmapped.matchedAnchor);

        GuideNavigation emptyNav = new GuideNavigation("rev-empty", Collections.<GuideNavigation.RowData>emptyList());
        GuideNavigation.RestoreTarget emptyRestore = emptyNav.resolveRestore("rev-empty", 3, -10, "", "");
        check("restore_empty_book_safe",
                emptyRestore.rowIndex == 0 && emptyRestore.offsetPx == 0 && !emptyRestore.matchedAnchor);
    }

    private static void testTableParsing() {
        GuideNavigation.TableData empty = GuideNavigation.parseTable("   \n\r\n  ");
        check("table_empty", empty.isEmpty() && empty.columnCount == 0);

        GuideNavigation.TableData singleRow = GuideNavigation.parseTable("\u4ec5\u4e00\u884c\t\u6570\u503c");
        check("table_single_row",
                !singleRow.isEmpty()
                        && singleRow.headers.isEmpty()
                        && singleRow.bodyRows.size() == 1
                        && singleRow.columnCount == 2
                        && "\u4ec5\u4e00\u884c".equals(singleRow.bodyRows.get(0).get(0))
                        && "\u6570\u503c".equals(singleRow.bodyRows.get(0).get(1)));

        String raggedRaw = "\u7269\u54c1\t\u4f4d\u7f6e\t\u5907\u6ce8\r\n"
                + "\r\n"
                + "\u84dd\u8272\u56de\u8def\t\u5317\u4fa7\r\n"
                + "\u91d1\u5e01\t\u5357\u4fa7\t\u53ef\u9009\t\u989d\u5916\u5217\n";
        GuideNavigation.TableData ragged = GuideNavigation.parseTable(raggedRaw);
        check("table_ragged_columns_padded",
                ragged.columnCount == 4
                        && ragged.headers.size() == 4
                        && "".equals(ragged.headers.get(3))
                        && ragged.bodyRows.size() == 2
                        && ragged.bodyRows.get(0).size() == 4
                        && "".equals(ragged.bodyRows.get(0).get(2))
                        && "\u989d\u5916\u5217".equals(ragged.bodyRows.get(1).get(3)));
    }

    private static void testHeaderMetaAndScale() {
        GuideNavigation nav = new GuideNavigation("rev-meta", sampleBookRows());
        GuideNavigation.LocationInfo location = nav.locationAt(5);
        String compactMeta = GuideNavigation.formatHeaderMeta(location, nav.getRowCount(), 22, true);
        String wideMeta = GuideNavigation.formatHeaderMeta(location, nav.getRowCount(), 22, false);
        check("header_meta_compact_has_day_progress_font_source",
                compactMeta.contains("\u7b2c1\u5929")
                        && compactMeta.contains("6/14")
                        && compactMeta.contains("22sp")
                        && compactMeta.contains(GuideNavigation.SOURCE_ATTRIBUTION));
        check("header_meta_wide_omits_duplicate_font",
                wideMeta.contains("\u7b2c1\u5929")
                        && wideMeta.contains("6/14")
                        && !wideMeta.contains("22sp")
                        && wideMeta.contains(GuideNavigation.SOURCE_ATTRIBUTION));

        List<GuideNavigation.RowData> largeRows = new ArrayList<GuideNavigation.RowData>(5200);
        for (int chapterNum = 1; chapterNum <= 10; chapterNum++) {
            largeRows.add(new GuideNavigation.RowData("chapter", "\u7b2c" + chapterNum + "\u7ae0"));
            for (int dayNum = 1; dayNum <= 5; dayNum++) {
                largeRows.add(new GuideNavigation.RowData("section", "\u7b2c" + dayNum + "\u5929"));
                largeRows.add(new GuideNavigation.RowData("heading", "\u8981\u70b9 " + chapterNum + "-" + dayNum));
                for (int lineNum = 0; lineNum < 100; lineNum++) {
                    largeRows.add(new GuideNavigation.RowData("body", "\u6b63\u6587\u6bb5\u843d " + lineNum));
                }
            }
        }
        GuideNavigation largeNav = new GuideNavigation("rev-5k", largeRows);
        GuideNavigation.LocationInfo midLarge = largeNav.locationAt(2600);
        check("large_book_5k_counts",
                largeNav.getRowCount() == 5110
                        && largeNav.getChapterCount() == 10
                        && largeNav.getSectionCount() == 50
                        && largeNav.getHeadingCount() == 50);
        check("large_book_5k_mid_location",
                midLarge.rowIndex == 2600
                        && !midLarge.chapterTitle.isEmpty()
                        && !midLarge.sectionTitle.isEmpty()
                        && midLarge.outlineIndex >= 0
                        && midLarge.fullTocIndex >= 0);
    }

    private static String hexId64(int seed) {
        String hexDigits = "0123456789abcdef";
        StringBuilder builder = new StringBuilder(64);
        int state = seed * 31 + 7;
        for (int pos = 0; pos < 64; pos++) {
            state = (state * 17 + pos * 13 + 5) & 0x7fffffff;
            builder.append(hexDigits.charAt(state & 15));
        }
        return builder.toString();
    }

    private static void testPictureTocAndCaptionParsing() {
        String hashOne = hexId64(1);
        String hashTwo = hexId64(2);
        String hashThree = hexId64(3);

        String parsedNormal = GuideNavigation.extractImageCaption(
                hashOne + "\t\u56fe01 \u5730\u4e0b\u7a7a\u95f4\u5730\u56fe", 1);
        check("image_caption_extracts_after_64hex_tab",
                "\u56fe01 \u5730\u4e0b\u7a7a\u95f4\u5730\u56fe".equals(parsedNormal)
                        && !parsedNormal.contains(hashOne));

        String parsedMultiline = GuideNavigation.extractImageCaption(
                hashTwo + "\t \u56fe02 \u5b9d\u7bb1\u4f4d\u7f6e \n\u989d\u5916\u8bf4\u660e", 2);
        check("image_caption_compacts_multiline",
                "\u56fe02 \u5b9d\u7bb1\u4f4d\u7f6e".equals(parsedMultiline));

        String parsedEmptyCaption = GuideNavigation.extractImageCaption(hashThree + "\t   ", 3);
        check("image_caption_empty_never_shows_id",
                "\u914d\u56fe 3".equals(parsedEmptyCaption) && !parsedEmptyCaption.contains(hashThree));

        String parsedRawHashOnly = GuideNavigation.extractImageCaption(hashOne, 4);
        check("image_caption_raw_hash_never_shows_id",
                "\u914d\u56fe 4".equals(parsedRawHashOnly) && !parsedRawHashOnly.contains(hashOne));

        String upperHash = hashTwo.toUpperCase();
        String parsedUpperHex = GuideNavigation.extractImageCaption(
                upperHash + "\t\u56fe05 \u8def\u7ebf\u56fe", 5);
        check("image_caption_upper_hex_stripped",
                "\u56fe05 \u8def\u7ebf\u56fe".equals(parsedUpperHex) && !parsedUpperHex.contains(upperHash));

        List<GuideNavigation.RowData> noPictureRows = Arrays.asList(
                new GuideNavigation.RowData("chapter", "\u5e8f\u7ae0"),
                new GuideNavigation.RowData("section", "\u7b2c1\u5929"),
                new GuideNavigation.RowData("body", "\u7eaf\u6587\u5b57\u653b\u7565")
        );
        GuideNavigation noPictureNav = new GuideNavigation("rev-no-pic", noPictureRows);
        check("no_pictures_hides_picture_tab",
                !noPictureNav.hasPictures()
                        && noPictureNav.getPictureCount() == 0
                        && noPictureNav.getPictureTocEntries().isEmpty()
                        && noPictureNav.resolveTocMode(GuideNavigation.TOC_MODE_PICTURES)
                                == GuideNavigation.TOC_MODE_OUTLINE);

        List<GuideNavigation.RowData> pictureOnlyRows = Arrays.asList(
                new GuideNavigation.RowData("image", hashOne + "\t\u56fe01 \u72ec\u7acb\u5730\u56fe")
        );
        GuideNavigation pictureOnlyNav = new GuideNavigation("rev-pic-only", pictureOnlyRows);
        check("pictures_only_book_uses_pictures_mode",
                pictureOnlyNav.hasTocEntries()
                        && pictureOnlyNav.hasPictures()
                        && pictureOnlyNav.resolveTocMode(GuideNavigation.TOC_MODE_OUTLINE)
                                == GuideNavigation.TOC_MODE_PICTURES
                        && pictureOnlyNav.getPictureTocEntries().size() == 2
                        && pictureOnlyNav.getPictureTocEntries().get(1).rowIndex == 0);

        List<GuideNavigation.RowData> fiftySixRows = new ArrayList<GuideNavigation.RowData>(240);
        int pictureOrdinal = 0;
        for (int chapterIndex = 0; chapterIndex < 8; chapterIndex++) {
            fiftySixRows.add(new GuideNavigation.RowData(
                    "chapter", "\u7b2c" + (chapterIndex + 1) + "\u7ae0"));
            if (chapterIndex == 2) {
                fiftySixRows.add(new GuideNavigation.RowData("body", "\u672c\u7ae0\u65e0\u914d\u56fe"));
                continue;
            }
            for (int dayIndex = 0; dayIndex < 2; dayIndex++) {
                fiftySixRows.add(new GuideNavigation.RowData(
                        "section", "\u7b2c" + (dayIndex + 1) + "\u5929"));
                for (int picSlot = 0; picSlot < 4; picSlot++) {
                    pictureOrdinal++;
                    String pictureHash = hexId64(100 + pictureOrdinal);
                    String caption = "\u56fe" + pictureOrdinal + " \u5730\u56fe\u8bf4\u660e" + pictureOrdinal;
                    fiftySixRows.add(new GuideNavigation.RowData("image", pictureHash + "\t" + caption));
                    fiftySixRows.add(new GuideNavigation.RowData("body", "\u6b63\u6587 " + pictureOrdinal));
                }
            }
        }
        GuideNavigation fiftySixNav = new GuideNavigation("rev-56-pics", fiftySixRows);
        List<GuideNavigation.TocEntry> pictureToc = fiftySixNav.getPictureTocEntries();
        check("fifty_six_pictures_count_and_groups",
                fiftySixNav.getPictureCount() == 56
                        && fiftySixNav.hasPictures()
                        && fiftySixNav.resolveTocMode(GuideNavigation.TOC_MODE_PICTURES)
                                == GuideNavigation.TOC_MODE_PICTURES
                        && pictureToc.size() == 56 + 7);

        int groupHeadersSeen = 0;
        int selectablePicturesSeen = 0;
        boolean leakedAnyHexId = false;
        boolean allTargetsAreImageRows = true;
        for (int tocIndex = 0; tocIndex < pictureToc.size(); tocIndex++) {
            GuideNavigation.TocEntry entry = pictureToc.get(tocIndex);
            if (!entry.selectable) {
                groupHeadersSeen++;
                if (!"8 \u56fe".equals(entry.subtitle) || "\u7b2c3\u7ae0".equals(entry.title)) {
                    allTargetsAreImageRows = false;
                }
            } else {
                selectablePicturesSeen++;
                GuideNavigation.RowData targetRow = fiftySixNav.getRow(entry.rowIndex);
                if (!GuideNavigation.KIND_IMAGE.equals(targetRow.kind)) {
                    allTargetsAreImageRows = false;
                }
                String rawHashPrefix = targetRow.text.substring(0, 64);
                if (entry.title.contains(rawHashPrefix) || entry.subtitle.contains(rawHashPrefix)) {
                    leakedAnyHexId = true;
                }
                if (entry.subtitle.isEmpty() || !entry.subtitle.contains(entry.chapterTitle)) {
                    allTargetsAreImageRows = false;
                }
            }
        }
        check("fifty_six_pictures_grouped_clean_no_id_leak",
                groupHeadersSeen == 7
                        && selectablePicturesSeen == 56
                        && !leakedAnyHexId
                        && allTargetsAreImageRows);

        GuideNavigation.TocEntry lastPictureEntry = pictureToc.get(pictureToc.size() - 1);
        GuideNavigation.LocationInfo afterLastPicture = fiftySixNav.locationAt(lastPictureEntry.rowIndex + 1);
        check("picture_toc_active_index_tracks_reading_position",
                afterLastPicture.pictureTocIndex == pictureToc.size() - 1
                        && !afterLastPicture.chapterTitle.contains(hexId64(156)));
    }

    public static void main(String[] args) {
        testKindNormalization();
        testOutlineAndLocations();
        testFontScaleAndPagination();
        testRestoreTargets();
        testTableParsing();
        testHeaderMetaAndScale();
        testPictureTocAndCaptionParsing();
        System.out.println(passedCount + " passed");
    }
}
