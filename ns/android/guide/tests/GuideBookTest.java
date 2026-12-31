package org.nx2a.guide;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

public final class GuideBookTest {
    private static int checks;

    private static void check(boolean value) {
        if (!value) throw new AssertionError("book check " + checks);
        checks++;
    }

    private static byte[] fixture(int firstKind, int kind, int count, byte[] text) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (DataOutputStream output = new DataOutputStream(bytes)) {
            output.writeInt(0x5a473032);
            output.writeInt(count + 1);
            output.writeByte(firstKind);
            output.writeShort(1);
            output.writeByte(49);
            for (int row = 0; row < count; row++) {
                output.writeByte(kind);
                output.writeShort(text.length);
                output.write(text);
            }
        }
        return bytes.toByteArray();
    }

    private static void reject(byte[] bytes) {
        try {
            GuideBook.read(new ByteArrayInputStream(bytes));
            throw new AssertionError("accepted damaged book");
        } catch (IOException expected) {
            checks++;
        }
    }

    private static void inspectApk(String path) throws Exception {
        try (ZipFile apk = new ZipFile(path)) {
            GuideBook book;
            try (InputStream input = apk.getInputStream(apk.getEntry("assets/" + GuideBook.ASSET))) {
                book = GuideBook.read(input);
            }
            int chapters = 0;
            int sections = 0;
            int tables = 0;
            int headings = 0;
            Set<String> pictures = new HashSet<>();
            for (GuideNavigation.RowData row : book.rows) {
                if (row.kind.equals("chapter")) chapters++;
                if (row.kind.equals("section")) sections++;
                if (row.kind.equals("heading")) headings++;
                if (row.kind.equals("table")) tables++;
                if (!row.kind.equals("image")) continue;
                String key = row.text.substring(0, 64);
                String name = "assets/guide/pictures/" + key;
                ZipEntry entry = apk.getEntry(name);
                check(entry != null && entry.getMethod() == ZipEntry.STORED && entry.getSize() <= (4 << 20));
                check(pictures.add(name));
                check(row.text.substring(65).startsWith("图 " + pictures.size() + " · "));
                MessageDigest digest = MessageDigest.getInstance("SHA-256");
                byte[] data = new byte[8192];
                try (InputStream input = apk.getInputStream(entry)) {
                    int length;
                    while ((length = input.read(data)) != -1) digest.update(data, 0, length);
                }
                check(key.equals(GuideBook.hex(digest.digest())));
            }
            check(chapters == 9 && sections == 17 && tables == 14 && headings == 231);
            check(book.rows.size() == 2771 && pictures.size() == 56);
            check(apk.size() == 17 + pictures.size());
            GuideNavigation navigation = new GuideNavigation(book.revision, book.rows);
            check(navigation.getPictureCount() == pictures.size());
            int shown = 0;
            for (GuideNavigation.TocEntry entry : navigation.getPictureTocEntries()) {
                if (!entry.kind.equals("image")) continue;
                GuideNavigation.RowData row = navigation.getRow(entry.rowIndex);
                check(entry.title.equals(row.text.substring(65)));
                GuideNavigation.RestoreTarget restore = navigation.resolveRestore(
                        book.revision, entry.rowIndex, -54, "", "");
                check(restore.rowIndex == entry.rowIndex && restore.offsetPx == -54);
                shown++;
            }
            check(shown == 56);
            System.out.println("Guide snapshot " + book.revision + " · " + pictures.size() + " pictures");
        }
    }

    public static void main(String[] args) throws Exception {
        String key = GuideBook.hex(new byte[32]);
        byte[] illustration = (key + "\t测试图").getBytes(StandardCharsets.UTF_8);
        byte[] valid = fixture(0, 6, 1, illustration);
        GuideBook book = GuideBook.read(new ByteArrayInputStream(valid));
        check(book.revision.equals(GuideBook.hex(MessageDigest.getInstance("SHA-256").digest(valid))));
        check(book.rows.size() == 2 && "image".equals(book.rows.get(1).kind));
        reject(Arrays.copyOf(valid, valid.length + 1));
        reject(Arrays.copyOf(valid, valid.length - 1));
        reject(fixture(0, 6, 97, illustration));
        reject(fixture(0, 6, 1, ("../" + key + "\tX").getBytes(StandardCharsets.UTF_8)));
        reject(fixture(0, 6, 1, (key + "\t").getBytes(StandardCharsets.UTF_8)));
        reject(fixture(0, 6, 1, (key + "\tX\nY").getBytes(StandardCharsets.UTF_8)));
        reject(fixture(0, 7, 1, illustration));
        reject(fixture(1, 3, 1, illustration));
        reject(fixture(0, 3, 0, illustration));
        reject(fixture(0, 3, 1, new byte[]{(byte) 0xff}));
        reject(fixture(0, 3, 1, new byte[]{65, 0}));
        byte[] longRow = new byte[4097];
        Arrays.fill(longRow, (byte) 65);
        reject(fixture(0, 3, 1, longRow));
        reject(fixture(0, 3, 1024, Arrays.copyOf(longRow, 4096)));
        valid[0] = 0;
        reject(valid);
        if (args.length > 0) inspectApk(args[0]);
        System.out.println("GuideBookTest PASS " + checks);
    }
}
