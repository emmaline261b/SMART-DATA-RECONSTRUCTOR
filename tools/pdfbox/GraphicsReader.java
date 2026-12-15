import java.awt.geom.Point2D;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

import org.apache.pdfbox.contentstream.PDFGraphicsStreamEngine;
import org.apache.pdfbox.cos.COSName;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.graphics.image.PDImage;

/**
 * Emits vector graphics (rectangles, straight segments, images) of a page.
 *
 * Output records (PDF user space, origin bottom-left of the page):
 *   GRAPHIC  kind  x0  y0  x1  y1  filled  stroked
 */
public class GraphicsReader extends PDFGraphicsStreamEngine {

    private final List<double[]> pending = new ArrayList<>();
    private final List<String> kinds = new ArrayList<>();
    private Point2D current = new Point2D.Float(0, 0);
    private Point2D subpathStart = new Point2D.Float(0, 0);

    public GraphicsReader(PDPage page) {
        super(page);
    }

    public void run() throws IOException {
        processPage(getPage());
    }

    private void add(String kind, double x0, double y0, double x1, double y1) {
        pending.add(new double[] {
            Math.min(x0, x1), Math.min(y0, y1), Math.max(x0, x1), Math.max(y0, y1)
        });
        kinds.add(kind);
    }

    private void flush(boolean filled, boolean stroked) {
        for (int i = 0; i < pending.size(); i++) {
            double[] b = pending.get(i);
            System.out.printf(Locale.ROOT, "GRAPHIC\t%s\t%.4f\t%.4f\t%.4f\t%.4f\t%s\t%s%n",
                kinds.get(i), b[0], b[1], b[2], b[3], filled, stroked);
        }
        pending.clear();
        kinds.clear();
    }

    @Override
    public void appendRectangle(Point2D p0, Point2D p1, Point2D p2, Point2D p3) {
        double minX = Math.min(Math.min(p0.getX(), p1.getX()), Math.min(p2.getX(), p3.getX()));
        double maxX = Math.max(Math.max(p0.getX(), p1.getX()), Math.max(p2.getX(), p3.getX()));
        double minY = Math.min(Math.min(p0.getY(), p1.getY()), Math.min(p2.getY(), p3.getY()));
        double maxY = Math.max(Math.max(p0.getY(), p1.getY()), Math.max(p2.getY(), p3.getY()));
        add("rectangle", minX, minY, maxX, maxY);
        current = p0;
        subpathStart = p0;
    }

    @Override
    public void drawImage(PDImage pdImage) {
        var ctm = getGraphicsState().getCurrentTransformationMatrix();
        Point2D.Float a = ctm.transformPoint(0, 0);
        Point2D.Float b = ctm.transformPoint(1, 1);
        System.out.printf(Locale.ROOT, "GRAPHIC\timage\t%.4f\t%.4f\t%.4f\t%.4f\tfalse\tfalse%n",
            Math.min(a.x, b.x), Math.min(a.y, b.y), Math.max(a.x, b.x), Math.max(a.y, b.y));
    }

    @Override public void clip(int windingRule) { }

    /** Text is read by PDFTextStripper; skip glyph rendering (Type 3 glyph
     *  procedures would otherwise be reported as tiny path segments). */
    @Override
    protected void showText(byte[] string) { }

    @Override
    public void moveTo(float x, float y) {
        current = new Point2D.Float(x, y);
        subpathStart = current;
    }

    @Override
    public void lineTo(float x, float y) {
        add("line", current.getX(), current.getY(), x, y);
        current = new Point2D.Float(x, y);
    }

    @Override
    public void curveTo(float x1, float y1, float x2, float y2, float x3, float y3) {
        current = new Point2D.Float(x3, y3);
    }

    @Override public Point2D getCurrentPoint() { return current; }

    @Override
    public void closePath() {
        if (!current.equals(subpathStart)) {
            add("line", current.getX(), current.getY(), subpathStart.getX(), subpathStart.getY());
        }
        current = subpathStart;
    }

    @Override public void endPath() { pending.clear(); kinds.clear(); }
    @Override public void strokePath() { flush(false, true); }
    @Override public void fillPath(int windingRule) { flush(true, false); }
    @Override public void fillAndStrokePath(int windingRule) { flush(true, true); }
    @Override public void shadingFill(COSName shadingName) { }
}
