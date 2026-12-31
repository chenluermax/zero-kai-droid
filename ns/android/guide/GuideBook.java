package org.nx2a.guide;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InterruptedIOException;
import java.nio.ByteBuffer;
import java.nio.charset.CharsetDecoder;
import java.nio.charset.StandardCharsets;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.regex.Pattern;

final class GuideBook {
    static final String ASSET = "guide/zero.bin";
    private static final String[] KINDS = {"chapter", "section", "heading", "body", "note", "table", "image"};
    private static final Pattern IMAGE = Pattern.compile("[0-9a-f]{64}\\t[^\\p{Cntrl}]{1,160}");

    final String revision;
    final List<GuideNavigation.RowData> rows;

    private GuideBook(String revision, List<GuideNavigation.RowData> rows) {
        this.revision = revision;
        this.rows = Collections.unmodifiableList(rows);
    }

    static GuideBook read(InputStream source) throws IOException {
        MessageDigest digest;
        try {
            digest = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException impossible) {
            throw new AssertionError(impossible);
        }
        DataInputStream stream = new DataInputStream(new DigestInputStream(new BufferedInputStream(source), digest));
        if (stream.readInt() != 0x5a473032) throw new IOException("Guide format");
        int count = stream.readInt();
        if (count < 2 || count > 12000) throw new IOException("Guide size");
        ArrayList<GuideNavigation.RowData> rows = new ArrayList<>(count);
        CharsetDecoder decoder = StandardCharsets.UTF_8.newDecoder();
        byte[] buffer = new byte[3 * 4096];
        int remaining = 4194304 - 8;
        int pictures = 0;
        for (int index = 0; index < count; index++) {
            if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException();
            int kind = stream.readUnsignedByte();
            int length = stream.readUnsignedShort();
            remaining -= length + 3;
            if (kind >= KINDS.length || (index == 0 && kind != 0) || length == 0
                    || length > buffer.length || remaining < 0) {
                throw new IOException("Invalid guide row");
            }
            stream.readFully(buffer, 0, length);
            String text = decoder.decode(ByteBuffer.wrap(buffer, 0, length)).toString();
            if (text.length() > 4096 || text.trim().isEmpty() || text.indexOf('\0') >= 0) {
                throw new IOException("Invalid guide text");
            }
            if ("image".equals(KINDS[kind]) && (++pictures > 96 || !IMAGE.matcher(text).matches())) {
                throw new IOException("Invalid illustration");
            }
            rows.add(new GuideNavigation.RowData(KINDS[kind], text));
        }
        if (stream.read() != -1) throw new IOException("Trailing guide bytes");
        return new GuideBook(hex(digest.digest()), rows);
    }

    static String hex(byte[] bytes) {
        StringBuilder revision = new StringBuilder();
        for (byte value : bytes) {
            revision.append(Character.forDigit((value >>> 4) & 15, 16));
            revision.append(Character.forDigit(value & 15, 16));
        }
        return revision.toString();
    }
}
