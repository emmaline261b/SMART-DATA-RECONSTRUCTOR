import java.io.IOException;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.Locale;
import java.util.Set;
import java.util.TreeSet;

import org.apache.pdfbox.Loader;
import org.apache.pdfbox.contentstream.operator.color.*;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.common.PDRectangle;
import org.apache.pdfbox.pdmodel.font.PDFont;
import org.apache.pdfbox.pdmodel.font.PDFontDescriptor;
import org.apache.pdfbox.pdmodel.graphics.color.PDColor;
import org.apache.pdfbox.pdmodel.graphics.state.RenderingMode;
import org.apache.pdfbox.text.PDFTextStripper;
import org.apache.pdfbox.text.TextPosition;


public class PhysicalDocumentReader extends PDFTextStripper {

    private int characterIndex = 0;

    public PhysicalDocumentReader() throws IOException {
        super();

        setSortByPosition(false);
        setSuppressDuplicateOverlappingText(false);

        // PDFTextStripper ignores colour operators by default, so every
        // glyph would report the initial (black) colour. Register them.
        addOperator(new SetStrokingColorSpace(this));
        addOperator(new SetNonStrokingColorSpace(this));
        addOperator(new SetStrokingDeviceCMYKColor(this));
        addOperator(new SetNonStrokingDeviceCMYKColor(this));
        addOperator(new SetNonStrokingDeviceRGBColor(this));
        addOperator(new SetStrokingDeviceRGBColor(this));
        addOperator(new SetNonStrokingDeviceGrayColor(this));
        addOperator(new SetStrokingDeviceGrayColor(this));
        addOperator(new SetStrokingColor(this));
        addOperator(new SetStrokingColorN(this));
        addOperator(new SetNonStrokingColor(this));
        addOperator(new SetNonStrokingColorN(this));
    }

    private static String encode(String value) {

        if (value == null) {
            return "";
        }

        return Base64.getEncoder().encodeToString(
            value.getBytes(StandardCharsets.UTF_8)
        );
    }

    private static String optionalBoolean(Boolean value) {

        return value == null
            ? "unknown"
            : value.toString();
    }

    @Override
    protected void processTextPosition(TextPosition position) {

        characterIndex++;

        String text = position.getUnicode();

        if (text == null || text.isEmpty()) {
            return;
        }

        PDFont font = position.getFont();

        String fontName = font != null
            ? font.getName()
            : null;

        PDFontDescriptor descriptor = font != null
            ? font.getFontDescriptor()
            : null;

        Boolean bold = null;
        Boolean italic = null;

        if (descriptor != null) {

            float weight = descriptor.getFontWeight();

            if (weight > 0) {
                bold = weight >= 700;
            } else if (descriptor.isForceBold()) {
                bold = true;
            }

            italic = descriptor.isItalic();
        }

        if (fontName != null) {

            String normalized = fontName.toLowerCase(
                Locale.ROOT
            );

            if (normalized.contains("bold")
                || normalized.contains("black")
                || normalized.contains("heavy")
                || normalized.contains("demi")) {

                bold = true;
            }

            if (normalized.contains("italic")
                || normalized.contains("oblique")) {

                italic = true;
            }
        }

        double x = position.getX();
        double y = position.getY();

        double width = position.getWidth();
        double height = position.getHeight();

        double fontSize = position.getFontSizeInPt();

        double direction = position.getDir();

        double characterSpacing = getGraphicsState()
            .getTextState()
            .getCharacterSpacing();

        double wordSpacing = getGraphicsState()
            .getTextState()
            .getWordSpacing();

        int rgb = -1;
        double opacity = Double.NaN;

        try {

            RenderingMode mode = getGraphicsState()
                .getTextState()
                .getRenderingMode();

            if (mode.isFill()) {

                PDColor color = getGraphicsState()
                    .getNonStrokingColor();

                rgb = color.toRGB();

                opacity = getGraphicsState()
                    .getNonStrokeAlphaConstant();

            } else if (mode.isStroke()) {

                PDColor color = getGraphicsState()
                    .getStrokingColor();

                rgb = color.toRGB();

                opacity = getGraphicsState()
                    .getAlphaConstant();
            }

        } catch (IOException | RuntimeException exception) {

            rgb = -1;
            opacity = Double.NaN;
        }

        System.out.printf(
            Locale.ROOT,
            "TEXT\t%d\t%s\t%.8f\t%.8f\t%.8f\t%.8f"
                + "\t%.8f\t%.8f\t%s\t%s\t%s"
                + "\t%d\t%.8f\t%.8f\t%.8f"
            + "\t%.8f\t%.8f\t%.8f\t%.8f%n",

            characterIndex,
            encode(text),

            x,
            y,
            width,
            height,

            direction,
            fontSize,

            encode(fontName),

            optionalBoolean(bold),
            optionalBoolean(italic),

            rgb,
            opacity,

            characterSpacing,
            wordSpacing,

            // direction-adjusted geometry = upright reading coordinates
            // on the displayed (rotated) page
            (double) position.getXDirAdj(),
            (double) position.getYDirAdj(),
            (double) position.getWidthDirAdj(),
            (double) position.getHeightDir()
        );
    }

    private void readPage(
        PDDocument document,
        int pageNumber
    ) throws IOException {

        PDPage page = document.getPage(pageNumber - 1);

        PDRectangle cropBox = page.getCropBox();

        int rotation = Math.floorMod(
            page.getRotation(),
            360
        );

        double width = cropBox.getWidth();
        double height = cropBox.getHeight();

        if (rotation == 90 || rotation == 270) {

            double temporary = width;

            width = height;
            height = temporary;
        }

        System.out.printf(
            Locale.ROOT,
            "PAGE\t%d\t%.8f\t%.8f\t%d\t%.8f\t%.8f\t%.8f\t%.8f\t%.8f%n",

            pageNumber,
            width,
            height,
            rotation,
            page.getUserUnit(),
            cropBox.getLowerLeftX(),
            cropBox.getLowerLeftY(),
            cropBox.getUpperRightX(),
            cropBox.getUpperRightY()
        );

        characterIndex = 0;

        setStartPage(pageNumber);
        setEndPage(pageNumber);

        getText(document);

        new GraphicsReader(page).run();

        System.out.println("END_PAGE");
    }

    public static void main(String[] args) throws IOException {

        if (args.length < 1) {

            throw new IllegalArgumentException(
                "Expected PDF path and optional page numbers."
            );
        }

        File source = new File(args[0]);

        try (PDDocument document = Loader.loadPDF(source)) {

            int pageCount = document.getNumberOfPages();

            Set<Integer> selectedPages = new TreeSet<>();

            if (args.length == 1) {

                for (int page = 1; page <= pageCount; page++) {
                    selectedPages.add(page);
                }

            } else {

                for (int index = 1; index < args.length; index++) {

                    int page = Integer.parseInt(args[index]);

                    if (page < 1 || page > pageCount) {

                        throw new IllegalArgumentException(
                            "Invalid page number: " + page
                        );
                    }

                    selectedPages.add(page);
                }
            }

            PhysicalDocumentReader reader =
                new PhysicalDocumentReader();

            System.out.printf(
                Locale.ROOT,
                "DOCUMENT\t%d%n",
                selectedPages.size()
            );

            for (int page : selectedPages) {
                reader.readPage(document, page);
            }

            System.out.println("END_DOCUMENT");
        }
    }
}