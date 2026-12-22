import unittest
import math
import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QPointF, QSize, Qt
from PyQt6.QtGui import QColor, QPainterPath, QPixmap

import main
import autocorrect

# Ensure single QApplication instance for Qt unit testing
app = QApplication.instance() or QApplication(sys.argv)


class TestGeometricRecognition(unittest.TestCase):
    def test_resample_points(self):
        pts = [QPointF(0, 0), QPointF(100, 0)]
        res = autocorrect.resample_points(pts, 64)
        self.assertEqual(len(res), 64)
        self.assertAlmostEqual(res[0].x(), 0.0)
        self.assertAlmostEqual(res[-1].x(), 100.0)

    def test_straight_line(self):
        line = [QPointF(i * 10, i * 10) for i in range(25)]
        path = autocorrect.recognize(line)
        self.assertIsNotNone(path)
        self.assertEqual(path.elementCount(), 2)

    def test_circle_recognition(self):
        circle = [
            QPointF(200 + 60 * math.cos(t), 200 + 60 * math.sin(t))
            for t in [i * 2 * math.pi / 50 for i in range(51)]
        ]
        path = autocorrect.recognize(circle)
        self.assertIsNotNone(path)
        # Ellipse painter path contains Bezier curve control points (> 5 elements)
        self.assertGreater(path.elementCount(), 4)

    def test_triangle_recognition(self):
        tri = []
        for i in range(15): tri.append(QPointF(100 + i * 5, 100 + i * 5))
        for i in range(15): tri.append(QPointF(175 - i * 5, 175 + i * 5))
        for i in range(15): tri.append(QPointF(100, 250 - i * 10))
        tri.append(tri[0])
        path = autocorrect.recognize(tri)
        self.assertIsNotNone(path)
        # Triangle has 3 lines + closeSubpath
        self.assertGreaterEqual(path.elementCount(), 3)

    def test_rectangle_recognition(self):
        rect = []
        for i in range(20): rect.append(QPointF(50 + i * 5, 50))
        for i in range(20): rect.append(QPointF(150, 50 + i * 5))
        for i in range(20): rect.append(QPointF(150 - i * 5, 150))
        for i in range(20): rect.append(QPointF(50, 150 - i * 5))
        rect.append(rect[0])
        path = autocorrect.recognize(rect)
        self.assertIsNotNone(path)


class TestDocumentStateAndUndo(unittest.TestCase):
    def setUp(self):
        self.doc = main.Document()

    def test_add_undo_redo(self):
        p1 = QPointF(10, 10)
        p2 = QPointF(50, 50)
        path = QPainterPath()
        path.moveTo(p1)
        path.lineTo(p2)
        stroke = main.StrokeItem(path=path, style=main.Style(), points=[p1, p2])

        self.doc.add_item(stroke)
        self.assertEqual(len(self.doc.items), 1)
        self.assertTrue(self.doc.undo_stack.canUndo())

        # Undo
        self.doc.undo_stack.undo()
        self.assertEqual(len(self.doc.items), 0)
        self.assertTrue(self.doc.undo_stack.canRedo())

        # Redo
        self.doc.undo_stack.redo()
        self.assertEqual(len(self.doc.items), 1)

    def test_autocorrect_command(self):
        p1 = QPointF(0, 0)
        p2 = QPointF(100, 100)
        raw_path = QPainterPath()
        raw_path.moveTo(p1)
        raw_path.lineTo(p2)
        stroke = main.StrokeItem(path=raw_path, style=main.Style(), points=[p1, p2], raw_path=raw_path)
        self.doc.add_item(stroke)

        corrected_path = QPainterPath()
        corrected_path.addRect(0, 0, 100, 100)
        self.doc.autocorrect_stroke(stroke, corrected_path)
        self.assertEqual(stroke.path, corrected_path)

        # Undo restores original raw path
        self.doc.undo_stack.undo()
        self.assertEqual(stroke.path, raw_path)

    def test_clear_is_undoable(self):
        stroke = main.StrokeItem(path=QPainterPath(), style=main.Style())
        self.doc.add_item(stroke)
        self.assertEqual(len(self.doc.items), 1)

        self.doc.clear()
        self.assertEqual(len(self.doc.items), 0)

        # Undo restores cleared items
        self.doc.undo_stack.undo()
        self.assertEqual(len(self.doc.items), 1)


class TestCanvasFeatures(unittest.TestCase):
    def setUp(self):
        self.canvas = main.DrawingCanvas()

    def test_semantic_ink_resolution(self):
        # Default ink
        self.canvas.dark_mode = False
        self.assertEqual(self.canvas.get_display_color(main.Ink.DEFAULT), QColor("#000000"))
        self.canvas.dark_mode = True
        self.assertEqual(self.canvas.get_display_color(main.Ink.DEFAULT), QColor("#FFFFFF"))

        # Explicit color never inverts
        red = QColor(Qt.GlobalColor.red)
        self.assertEqual(self.canvas.get_display_color(red), red)

    def test_clear_canvas_and_undo(self):
        p1, p2 = QPointF(0, 0), QPointF(10, 10)
        path = QPainterPath()
        path.moveTo(p1)
        path.lineTo(p2)
        stroke = main.StrokeItem(path=path, style=main.Style(), points=[p1, p2])
        self.canvas.doc.add_item(stroke)
        self.assertEqual(len(self.canvas.doc.items), 1)

        self.canvas.clear_canvas()
        self.assertEqual(len(self.canvas.doc.items), 0)

        # Undo restores canvas
        self.canvas.undo_stroke()
        self.assertEqual(len(self.canvas.doc.items), 1)

    def test_lasso_move_is_applied_once_and_undoable(self):
        image = main.ImageItem(QPixmap(10, 10), QPointF(10, 20), QSize(30, 40))
        self.canvas.doc.add_item(image)

        lasso = self.canvas.tools["lasso"]
        lasso.selected_items = [image]
        lasso.mode = "move"
        lasso.press_pt = QPointF(0, 0)
        lasso.move(self.canvas, QPointF(12, 7), None)
        lasso.move(self.canvas, QPointF(20, 4), None)
        lasso.release(self.canvas, QPointF(20, 4), None)

        self.assertEqual(image.pos, QPointF(30, 24))
        self.assertEqual(image.size, QSize(30, 40))
        self.canvas.undo_stroke()
        self.assertEqual(image.pos, QPointF(10, 20))
        self.canvas.redo_stroke()
        self.assertEqual(image.pos, QPointF(30, 24))

    def test_pasting_does_not_mutate_clipboard_originals(self):
        QApplication.clipboard().clear()
        original = main.ImageItem(QPixmap(10, 10), QPointF(10, 20), QSize(30, 40))
        self.canvas.clipboard_items = [original]

        self.canvas.paste_selection()
        self.canvas.paste_selection()

        self.assertEqual(original.pos, QPointF(10, 20))
        pasted = self.canvas.doc.items
        self.assertEqual(len(pasted), 2)
        self.assertEqual(pasted[0].pos, QPointF(40, 50))
        self.assertEqual(pasted[1].pos, QPointF(40, 50))

    def test_window_title_and_clear_button(self):
        window = main.MainWindow()
        self.assertEqual(window.windowTitle(), "Minimalist Drawing")
        self.assertIsNotNone(window.palette.btn_clear)
        self.assertEqual(window.palette.btn_clear.text().strip(), "Clear")


if __name__ == "__main__":
    unittest.main()
