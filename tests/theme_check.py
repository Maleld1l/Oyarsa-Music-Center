# Copyright (C) 2026 Roger Barthares
# SPDX-License-Identifier: GPL-3.0-only
"""Theme, Preferences and shortcut checks for the seven templates.

Run:  QT_QPA_PLATFORM=offscreen python3 tests/theme_check.py
It builds a throw-away home, so it never reads or writes a real config.

Why its own file: these checks need only a window and a stylesheet, while
headless_check.py builds a whole demo library first and its sync tests no longer
match today's profile defaults, so that suite stops before its theme section.
"""
import atexit
import os
import shutil
import sys
import tempfile

HOME = tempfile.mkdtemp(prefix="oyarsa-theme-")
os.environ["HOME"] = HOME
os.environ["OYARSA_DATA"] = os.path.join(HOME, "Oyarsa")
os.environ["OYARSA_CACHE"] = os.path.join(HOME, ".cache", "Oyarsa")
# never take the real desktop's media-player name during a test run
os.environ["OYARSA_NO_MPRIS"] = "1"
atexit.register(shutil.rmtree, HOME, True)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import oyarsa  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QApplication,  # noqa: E402
                               QListWidget, QTableWidget, QTreeWidget,
                               QTreeWidgetItem)

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("  PASS  " if ok else "  FAIL  ") + name
          + ("" if ok else f"   <- {detail}"))


def section(name):
    print("\n== " + name)


app = QApplication([])
oyarsa.install_app_style(app)

section("theme: seven templates, System Default first")
check("the seven names are exact",
      [label for _key, label in oyarsa.THEME_LABELS]
      == ["System Default", "Light", "Dark", "Black", "Spectra", "Nebula", "Oyarsa"],
      [label for _key, label in oyarsa.THEME_LABELS])
check("the six explicit templates are different palettes",
      len({tuple(sorted(t.items())) for t in oyarsa.THEME_TEMPLATES.values()}) == 6)
check("no edition gates a template",
      not hasattr(oyarsa, "DONATION_EDITION")
      and not hasattr(oyarsa, "DONATION_THEME_KEYS")
      and not hasattr(oyarsa, "theme_available")
      and not hasattr(oyarsa, "theme_labels"))
check("a config with no theme opens System Default",
      oyarsa.theme_settings({})["template"] == "system")
system_base = oyarsa.system_color_scheme()
check("System Default follows the desktop's light or dark setting",
      system_base in ("light", "dark")
      and oyarsa.theme_settings({})["base"] == system_base, system_base)
for name in ("light", "dark", "black", "spectra", "nebula", "oyarsa"):
    themed = oyarsa.theme_settings({"theme": {"template": name, "base": name,
                                               "colors": {}}})
    check(f"{name}: template and palette", themed["template"] == name
          and themed["base"] == name and themed["palette"] == oyarsa.THEME_TEMPLATES[name])
    check(f"{name}: the three stops only where the template has a gradient",
          (len(themed["iridescent"]) == 3) == (name in ("spectra", "nebula", "oyarsa")),
          themed["iridescent"])

section("theme: System Default follows the desktop live")
oyarsa.save_config({"theme": {"template": "dark", "base": "dark", "colors": {},
                               "button_border": {"width": 1, "color": ""}}})
fixed_accent = oyarsa.ACCENT
oyarsa.repaint_system_theme(app)
check("the desktop switch leaves a fixed theme alone", oyarsa.ACCENT == fixed_accent,
      (fixed_accent, oyarsa.ACCENT))
oyarsa.save_config({"theme": {"template": "system", "base": system_base, "colors": {},
                               "button_border": {"width": 1, "color": ""}}})
oyarsa.repaint_system_theme(app)
check("the desktop switch repaints System Default",
      oyarsa.ACCENT == oyarsa.THEME_TEMPLATES[oyarsa.system_color_scheme()]["accent"],
      oyarsa.ACCENT)

# the live hook itself: Qt's colour-scheme change reaches the repaint
repaints = []
real_repaint = oyarsa.repaint_system_theme
oyarsa.repaint_system_theme = lambda _app: repaints.append(True)
try:
    app.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
    app.processEvents()
finally:
    oyarsa.repaint_system_theme = real_repaint
check("Qt's colour scheme change repaints System Default", repaints == [True], repaints)

section("theme: the keyboard focus outline goes round the whole row")
# the row must be the active window for Qt to mark it focused, so this runs
# before the main window exists (the grab then draws the outline it draws live)
real_frame = oyarsa.BranchArrowStyle._focus_frame


def _selected_ink():
    """The ink the style picks for a selected row's outline in this theme."""
    if oyarsa.IRIDESCENT_STOPS:
        return oyarsa.BranchArrowStyle._ink_on(oyarsa.IRIDESCENT_STOPS[0],
                                                oyarsa.IRIDESCENT_INK,
                                                oyarsa.BG, oyarsa.TEXT)
    return oyarsa.BranchArrowStyle._ink_on(oyarsa.ACCENT, oyarsa.ON_ACCENT,
                                            oyarsa.TEXT, oyarsa.BG)


for name in ("light", "dark", "black", "spectra", "nebula", "oyarsa", "system"):
    state = ({"template": "system", "base": "system", "colors": {}}
             if name == "system" else {"template": name, "base": name, "colors": {}})
    oyarsa.apply_theme(app, {"theme": state})
    row_list = QListWidget()
    row_list.addItem("Theme")
    row_list.addItem("Library")
    row_list.resize(180, 90)
    row_list.show()
    row_list.setCurrentRow(0)
    row_list.setFocus()
    app.processEvents()
    row_rect = row_list.visualRect(row_list.currentIndex())
    # Qt hands the style the text rectangle; the style draws round the row instead
    text_rect = row_rect.adjusted(4, 5, -4, -5)
    seen = []
    oyarsa.BranchArrowStyle._focus_frame = staticmethod(
        lambda painter, row, selected=False, enabled=True, radius=0.0:
        seen.append(QRectF(row)) or real_frame(painter, row, selected, enabled, radius))
    try:
        # the row rects are in viewport coordinates; the widget's own grab
        # carries the frame, the viewport's grab matches visualRect
        image = row_list.viewport().grab().toImage()
    finally:
        oyarsa.BranchArrowStyle._focus_frame = staticmethod(real_frame)
    # the line along the row's top edge is the ink the style picked for a
    # selected row; the row below keeps the background
    ink = _selected_ink()
    line = image.pixelColor(row_rect.center().x(), row_rect.top())
    below = image.pixelColor(row_rect.center().x(), row_rect.bottom() + 5)
    check(f"{name}: the focus line runs along the row, not around its text",
          len(seen) == 1 and seen[0].toRect() == row_rect
          and line == QColor(ink)
          and below == QColor(oyarsa.BG),
          (seen[0].toRect() if seen else None, row_rect, text_rect,
           line.name(), QColor(ink).name(), below.name()))
    # a list item's fill is rounded, so its outline is rounded with it: the
    # row's corner stays a background/arc blend instead of the line cutting
    # across it (a square outline would ink the corner)
    corner = image.pixelColor(row_rect.left(), row_rect.top())
    check(f"{name}: a rounded list row's corner is left to the arc",
          corner != QColor(ink),
          (corner.name(), QColor(ink).name(), QColor(oyarsa.BG).name()))
    # half a pixel tighter: where the fill's own arc starts, the stroke's outer
    # edge is the ink; the old full-radius path left the fill showing there
    edge = image.pixelColor(row_rect.left() + int(oyarsa.LIST_ITEM_RADIUS),
                             row_rect.top())
    check(f"{name}: the rounded line meets the fill's own arc",
          edge == QColor(ink), (edge.name(), QColor(ink).name()))
    row_list.close()

# a two-column table row: the whole row is outlined, not only its first cell.
# Light keeps the background apart from the outline, so a corner that fell back
# to the bare row cannot pass as the line.
oyarsa.apply_theme(app, {"theme": {"template": "light", "base": "light", "colors": {}}})
table = QTableWidget(2, 2)
table.setHorizontalHeaderLabels(["Title", "Length"])
table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
table.resize(260, 90)
table.show()
table.setCurrentCell(0, 0)
table.setFocus()
app.processEvents()
first_cell = table.visualRect(table.model().index(0, 0))
seen = []
oyarsa.BranchArrowStyle._focus_frame = staticmethod(
    lambda painter, row, selected=False, enabled=True, radius=0.0:
    seen.append(QRectF(row)) or real_frame(painter, row, selected, enabled, radius))
try:
    image = table.viewport().grab().toImage()
finally:
    oyarsa.BranchArrowStyle._focus_frame = staticmethod(real_frame)
second_cell = table.visualRect(table.model().index(0, 1))
line = image.pixelColor(second_cell.center().x(), second_cell.top())
fill = image.pixelColor(second_cell.center().x(), second_cell.center().y())
check("the outline runs round a whole two-column row, not just its first cell",
      bool(seen) and seen[0].toRect().width() > first_cell.width()
      and line != fill and second_cell.width() > 0,
      (seen[0].toRect() if seen else None, first_cell, second_cell,
       line.name(), fill.name()))

# a table's fill is square, so the outline's corners are square too: a fixed
# round outline cut a wedge of the fill out of every corner of the row
ink = _selected_ink()
corner = image.pixelColor(first_cell.left(), first_cell.top())
bottom = image.pixelColor(first_cell.left(), first_cell.bottom())
inside = image.pixelColor(first_cell.left() + 1, first_cell.top() + 1)
check("a table row's outline has square corners on its square fill",
      corner == QColor(ink) and bottom == QColor(ink)
      and inside == QColor(oyarsa.ACCENT),
      (corner.name(), bottom.name(), QColor(ink).name(), inside.name(),
       QColor(oyarsa.ACCENT).name()))
table.close()

# a nested tree row: the outline starts at the viewport's left edge, over the
# branch strip, and runs through the second column as well
tree = QTreeWidget()
tree.setHeaderLabels(["Title", "Length"])
artist = QTreeWidgetItem(["Artist", ""])
tree.addTopLevelItem(artist)
album = QTreeWidgetItem(["Album", "4:02"])
artist.addChild(album)
tree.expandAll()
tree.resize(320, 120)
tree.show()
tree.setCurrentItem(album)
tree.setFocus()
app.processEvents()
item_rect = tree.visualRect(tree.indexFromItem(album))
image = tree.viewport().grab().toImage()
left = image.pixelColor(0, item_rect.center().y())
fill = image.pixelColor(10, item_rect.center().y())
right = image.pixelColor(item_rect.right() + 40, item_rect.top())
check("the outline starts over the branch strip and runs through the row",
      left != fill and right != fill and fill == QColor(oyarsa.ACCENT),
      (item_rect, left.name(), fill.name(), right.name()))
# a tree's fill is square too, so its outline's corners are square as well
ink = _selected_ink()
corner = image.pixelColor(0, item_rect.top())
inside = image.pixelColor(1, item_rect.top() + 1)
check("a tree row's outline has square corners on its square fill",
      corner == QColor(ink) and inside == QColor(oyarsa.ACCENT),
      (corner.name(), QColor(ink).name(), inside.name(),
       QColor(oyarsa.ACCENT).name()))
# HiDPI: two device pixels per logical pixel would show a bevelled corner as
# one unpainted device pixel, letting the fill through at every square corner
scaled = QImage(120, 30, QImage.Format.Format_RGB32)
scaled.fill(QColor(oyarsa.ACCENT))
painter = QPainter(scaled)
painter.scale(2.0, 2.0)
oyarsa.BranchArrowStyle._focus_frame(painter, QRect(0, 0, 60, 15), True, True, 0.0)
painter.end()
check("the outline's square corners hold at 2x (a HiDPI screen)",
      scaled.pixelColor(0, 0) == QColor(ink)
      and scaled.pixelColor(2, 2) == QColor(oyarsa.ACCENT),
      (scaled.pixelColor(0, 0).name(), QColor(ink).name(),
       scaled.pixelColor(2, 2).name(), QColor(oyarsa.ACCENT).name()))
# a list's fill is rounded by the stylesheet, so its outline keeps rounding
lyrics_list = QListWidget()
lyrics_list.setObjectName("LyricsList")
style_txt = oyarsa.build_style()
# the stylesheet's own item rules, so a radius deleted from either rule fails
# even though the other border-radius lines in the stylesheet still match
style_lines = style_txt.splitlines()
list_rule = next((line for line in style_lines
                  if line.startswith("QListWidget::item {")), "")
lyrics_rule = next((line for line in style_lines
                    if line.startswith("QListWidget#LyricsList::item {")), "")
check("the outline's corners follow each view's own fill",
      oyarsa.BranchArrowStyle._corner_radius(tree) == 0
      and oyarsa.BranchArrowStyle._corner_radius(table) == 0
      and oyarsa.BranchArrowStyle._corner_radius(row_list) == oyarsa.LIST_ITEM_RADIUS
      and oyarsa.BranchArrowStyle._corner_radius(lyrics_list)
      == oyarsa.LYRICS_ITEM_RADIUS
      # one value feeds both the stylesheet's fill and the outline's corners
      and f"border-radius: {oyarsa.LIST_ITEM_RADIUS:g}px" in list_rule
      and f"border-radius: {oyarsa.LYRICS_ITEM_RADIUS:g}px" in lyrics_rule,
      (oyarsa.BranchArrowStyle._corner_radius(tree),
       oyarsa.BranchArrowStyle._corner_radius(row_list),
       oyarsa.BranchArrowStyle._corner_radius(lyrics_list),
       list_rule, lyrics_rule))
# the lyrics list's wider arc is met at its own radius, not the list's 3
lyrics_list.addItem("Line one")
lyrics_list.addItem("Line two")
lyrics_list.resize(220, 80)
lyrics_list.show()
lyrics_list.setCurrentRow(0)
lyrics_list.setFocus()
app.processEvents()
lyrics_image = lyrics_list.viewport().grab().toImage()
lyrics_rect = lyrics_list.visualRect(lyrics_list.currentIndex())
lyrics_edge = lyrics_image.pixelColor(
    lyrics_rect.left() + int(oyarsa.LYRICS_ITEM_RADIUS), lyrics_rect.top())
check("the lyrics list's wider rounded line is met as well",
      lyrics_edge == QColor(ink),
      (lyrics_edge.name(), QColor(ink).name(), lyrics_rect))
# a tree with several columns: the row's selection is one bar across the
# columns. The stylesheet paints an item per cell, so the fill restarted in
# every column - a pale wedge at each column's left - and looked choppy.
oyarsa.apply_theme(app, {"theme": {"template": "oyarsa", "base": "oyarsa",
                                   "colors": {}}})
row_tree = oyarsa.RowGradientTree()
row_tree.setHeaderLabels(["Title", "Artist"])
row_tree.setColumnWidth(0, 150)
row_tree.setColumnWidth(1, 90)
row_item = QTreeWidgetItem(["Title one", "Artist one"])
row_tree.addTopLevelItem(row_item)
row_other = QTreeWidgetItem(["Title two", "Artist two"])
row_tree.addTopLevelItem(row_other)
row_tree.resize(300, 70)
row_tree.show()
row_tree.setCurrentItem(row_item)
row_item.setSelected(True)
app.processEvents()


def _hover(point):
    """Move the view's hover to a viewport point, without a window manager."""
    event = QMouseEvent(QEvent.Type.MouseMove, QPointF(point),
                        row_tree.viewport().mapToGlobal(QPointF(point)),
                        Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(row_tree.viewport(), event)
    app.processEvents()

bar = row_tree.viewport().grab().toImage()
row_index = row_tree.indexFromItem(row_item)
cell0 = row_tree.visualRect(row_index)
cell1 = row_tree.visualRect(row_index.siblingAtColumn(1))
bar_y = cell0.top() + 2
bar_left = bar.pixelColor(cell0.right() - 2, bar_y)
bar_right = bar.pixelColor(cell1.left() + 2, bar_y)
jump = max(abs(bar_left.red() - bar_right.red()),
           abs(bar_left.green() - bar_right.green()),
           abs(bar_left.blue() - bar_right.blue()))
check("a tree row's bar runs across the column edge as one gradient",
      cell0.right() + 1 == cell1.left() and jump <= 10,
      (cell0.right(), cell1.left(), bar_left.name(), bar_right.name(), jump))
# the branch strip is the bar's own first stop: the expander draws on it, so
# the strip and the first column's fill are one colour, not a gap or a block
strip = bar.pixelColor(2, bar_y)
start = bar.pixelColor(cell0.left() + 2, bar_y)
strip_gap = max(abs(strip.red() - start.red()),
                abs(strip.green() - start.green()),
                abs(strip.blue() - start.blue()))
check("the row's bar starts at the branch strip, under the expander",
      strip == QColor(oyarsa.IRIDESCENT_STOPS[0])
      and start not in (QColor(oyarsa.BG), QColor(oyarsa.PANEL_ALT)),
      (strip.name(), start.name(), oyarsa.IRIDESCENT_STOPS[0], strip_gap))
# the bar runs to the viewport's right edge, past the last column
end = QColor(oyarsa.IRIDESCENT_STOPS[2])
last = bar.pixelColor(row_tree.viewport().width() - 2, bar_y)
end_gap = max(abs(last.red() - end.red()), abs(last.green() - end.green()),
              abs(last.blue() - end.blue()))
check("the row's bar runs to the right edge of the viewport",
      last != QColor(oyarsa.BG) and end_gap <= 10,
      (last.name(), end.name(), end_gap, QColor(oyarsa.BG).name()))
# the columns can end before the viewport's right edge (the library's details
# view does); the bar still reaches the edge, past the last column
edge_tree = oyarsa.RowGradientTree()
edge_tree.setHeaderLabels(["Title", "Artist"])
edge_tree.header().setStretchLastSection(False)
edge_tree.setColumnWidth(0, 80)
edge_tree.setColumnWidth(1, 60)
edge_row = QTreeWidgetItem(["Title", "Artist"])
edge_tree.addTopLevelItem(edge_row)
edge_tree.resize(260, 60)
edge_tree.show()
edge_row.setSelected(True)
edge_tree.setCurrentItem(edge_row)
app.processEvents()
edge_image = edge_tree.viewport().grab().toImage()
edge_rect = edge_tree.visualRect(edge_tree.indexFromItem(edge_row))
edge_end = edge_image.pixelColor(edge_tree.viewport().width() - 2,
                                 edge_rect.top() + 2)
check("the row's bar reaches the edge past the last column",
      edge_tree.header().length() < edge_tree.viewport().width()
      and edge_end not in (QColor(oyarsa.BG), QColor(oyarsa.PANEL_ALT)),
      (edge_tree.header().length(), edge_tree.viewport().width(),
       edge_end.name(), QColor(oyarsa.BG).name()))
edge_tree.close()
# only the selected row gets the bar: the row below keeps its own panel (a
# row background is not transparent everywhere, so an unchecked fill leaked
# onto neighbouring rows in every other row)
other_rect = row_tree.visualRect(row_tree.indexFromItem(row_other))
neighbour = bar.pixelColor(cell0.left() + 60, other_rect.top() + 2)
check("only the selected row gets the bar; the row below keeps its panel",
      neighbour in (QColor(oyarsa.PANEL_ALT), QColor(oyarsa.BG)),
      (neighbour.name(), QColor(oyarsa.PANEL_ALT).name(),
       QColor(oyarsa.BG).name()))
# a selected alternate row (the row below) gets the bar as well: the row's
# alternate background used to paint over anything drawn under the cells
row_item.setSelected(False)
row_other.setSelected(True)
row_tree.setCurrentItem(row_other)
app.processEvents()
alt = row_tree.viewport().grab().toImage()
alt_index = row_tree.indexFromItem(row_other)
alt_cell0 = row_tree.visualRect(alt_index)
alt_cell1 = row_tree.visualRect(alt_index.siblingAtColumn(1))
alt_left = alt.pixelColor(alt_cell0.right() - 2, alt_cell0.top() + 2)
alt_right = alt.pixelColor(alt_cell1.left() + 2, alt_cell0.top() + 2)
alt_jump = max(abs(alt_left.red() - alt_right.red()),
               abs(alt_left.green() - alt_right.green()),
               abs(alt_left.blue() - alt_right.blue()))
check("a selected alternate row is one bar as well",
      alt_jump <= 10 and alt_left != QColor(oyarsa.PANEL_ALT),
      (alt_left.name(), alt_right.name(), alt_jump,
       QColor(oyarsa.PANEL_ALT).name()))
# the tree scrolls to keep the clicked row in view, so the first row can sit
# above the viewport; scroll back up before hovering it
row_tree.scrollToTop()
app.processEvents()
alt_cell0 = row_tree.visualRect(alt_index)
alt_cell1 = row_tree.visualRect(alt_index.siblingAtColumn(1))
# the hover fill used to replace the bar under the pointer: an unselected row
# still shows the hover colour, which proves the pointer reaches the view
plain_rect = row_tree.visualRect(row_tree.indexFromItem(row_item))
_hover(QPoint(plain_rect.center().x(), plain_rect.center().y()))
hover = row_tree.viewport().grab().toImage()
hover_px = hover.pixelColor(plain_rect.left() + 60, plain_rect.top() + 2)
check("hovering an unselected row still shows the hover colour",
      hover_px == QColor(oyarsa.HOVER_ALT),
      (hover_px.name(), QColor(oyarsa.HOVER_ALT).name()))
_hover(QPoint(alt_cell0.center().x(), alt_cell0.center().y()))
hover_sel = row_tree.viewport().grab().toImage()
sel_px = hover_sel.pixelColor(alt_cell0.left() + 60, alt_cell0.top() + 2)
check("hovering the selected row keeps its bar",
      sel_px != QColor(oyarsa.HOVER_ALT),
      (sel_px.name(), QColor(oyarsa.HOVER_ALT).name()))
# Spectra's accent is its own blue, not the gradient's first stop: the branch
# strip is a separate block there (as the delegate says), while the bar itself
# still runs unbroken across the columns
oyarsa.apply_theme(app, {"theme": {"template": "spectra", "base": "spectra",
                                   "colors": {}}})
_hover(QPoint(10, row_tree.viewport().height() - 3))
spectra = row_tree.viewport().grab().toImage()
spectra_left = spectra.pixelColor(alt_cell0.right() - 2, alt_cell0.top() + 2)
spectra_right = spectra.pixelColor(alt_cell1.left() + 2, alt_cell0.top() + 2)
spectra_jump = max(abs(spectra_left.red() - spectra_right.red()),
                   abs(spectra_left.green() - spectra_right.green()),
                   abs(spectra_left.blue() - spectra_right.blue()))
spectra_strip = spectra.pixelColor(2, alt_cell0.top() + 2)
check("Spectra's selected row is one bar across its columns too",
      spectra_jump <= 10 and spectra_strip == QColor(oyarsa.ACCENT),
      (spectra_left.name(), spectra_right.name(), spectra_jump,
       spectra_strip.name(), QColor(oyarsa.ACCENT).name()))
# a theme without a gradient fills the row flat, so the bar must not leak in
oyarsa.apply_theme(app, {"theme": {"template": "light", "base": "light",
                                   "colors": {}}})
app.processEvents()
flat = row_tree.viewport().grab().toImage()
flat_left = flat.pixelColor(alt_cell0.center().x(), alt_cell0.top() + 2)
flat_right = flat.pixelColor(alt_cell1.center().x(), alt_cell0.top() + 2)
check("a theme without a gradient keeps its flat selected row",
      flat_left == QColor(oyarsa.ACCENT)
      and flat_right == QColor(oyarsa.ACCENT),
      (flat_left.name(), flat_right.name(), QColor(oyarsa.ACCENT).name()))
# the stylesheet must leave the cells' fill to the bar the delegate paints
rule = "QTreeWidget#RowGradientTree::item:selected { background: transparent; }"
check("the gradient stylesheet leaves the tree's cells to the row's bar",
      rule in oyarsa.iridescent_style(("#ff8fbf", "#f0f6ff", "#6fa8ff"),
                                       "#08080a"),
      oyarsa.iridescent_style(("#ff8fbf", "#f0f6ff", "#6fa8ff"), "#08080a"))
row_tree.close()
tree.close()
lyrics_list.close()


# the outline's colour reads against the row it surrounds, enabled or not
def _luminance(colour):
    def channel(value):
        value /= 255.0
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    return (0.2126 * channel(colour.red()) + 0.7152 * channel(colour.green())
            + 0.0722 * channel(colour.blue()))


def _contrast(one, two):
    lighter, darker = sorted((_luminance(one), _luminance(two)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _outline_contrast(fill, enabled=True):
    image = QImage(160, 30, QImage.Format.Format_RGB32)
    image.fill(QColor(fill))
    painter = QPainter(image)
    oyarsa.BranchArrowStyle._focus_frame(painter, QRect(0, 0, 160, 30), True, enabled)
    painter.end()
    return max(_contrast(image.pixelColor(x, y), QColor(fill))
               for y in range(0, 4) for x in range(2, 158))


for name in ("light", "dark", "black", "spectra", "nebula", "oyarsa"):
    oyarsa.apply_theme(app, {"theme": {"template": name, "base": name, "colors": {}}})
    check(f"{name}: the outline reads against the selected row",
          _outline_contrast(oyarsa.ACCENT) >= 3, _outline_contrast(oyarsa.ACCENT))
    check(f"{name}: the outline reads against a disabled selected row",
          _outline_contrast(oyarsa.ACCENT_DIM, enabled=False) >= 3,
          _outline_contrast(oyarsa.ACCENT_DIM, enabled=False))

section("theme: the Preferences page")
# a music folder in the throw-away home, so the first-run folder chooser (a modal
# dialog on a 400 ms timer) never opens and never blocks the checks
music = os.path.join(HOME, "Music")
os.makedirs(music, exist_ok=True)
cfg = oyarsa.load_config()
cfg["library_folders"] = [music]
oyarsa.save_config(cfg)
w = oyarsa.MainWindow()
w.resize(1100, 700)
w.show()
app.processEvents()
prefs = oyarsa.PreferencesDialog(w.library_tab, w)
check("the Preferences sidebar takes the list's own radius",
      oyarsa.BranchArrowStyle._corner_radius(prefs.sidebar) == oyarsa.LIST_ITEM_RADIUS,
      oyarsa.BranchArrowStyle._corner_radius(prefs.sidebar))
check("the library tree and the tag table take the square radius",
      oyarsa.BranchArrowStyle._corner_radius(w.library_tab.tree) == 0
      and oyarsa.BranchArrowStyle._corner_radius(w.tagger_tab.table) == 0,
      (oyarsa.BranchArrowStyle._corner_radius(w.library_tab.tree),
       oyarsa.BranchArrowStyle._corner_radius(w.tagger_tab.table)))
# every browsing tree in the app paints its selection across the row; a plain
# QTreeWidget would put the stylesheet's fill back one cell at a time
row_trees = (w.library_tab.tree, w.audiobooks_tab.tree, w.audiobooks_tab.chapter_list,
             w.podcasts_tab.tree, w.devices_tab.tree, w.devices_tab.books)
check("every browsing tree paints its selection as one bar across the row",
      all(isinstance(tree, oyarsa.RowGradientTree) for tree in row_trees),
      [type(tree).__name__ for tree in row_trees])
check("the template list is the seven themes plus Custom",
      [prefs.theme_combo.itemData(i) for i in range(prefs.theme_combo.count())]
      == ["system", "light", "dark", "black", "spectra", "nebula", "oyarsa", "custom"],
      [prefs.theme_combo.itemData(i) for i in range(prefs.theme_combo.count())])
prefs.theme_combo.setCurrentIndex(prefs.theme_combo.findData("light"))
check("choosing Light fills the palette and the swatches",
      prefs._theme_palette()["bg"] == oyarsa.THEME_TEMPLATES["light"]["bg"]
      and prefs.swatches["bg"][1].text() == oyarsa.THEME_TEMPLATES["light"]["bg"],
      str(prefs.theme_state))
prefs._theme_reset()
prefs.theme_combo.setCurrentIndex(prefs.theme_combo.findData("system"))
prefs._theme_reset()
check("Reset on System Default stays on System Default",
      prefs.theme_state["template"] == "system" and prefs.theme_state["colors"] == {},
      str(prefs.theme_state))
prefs.close()

section("preferences: Ctrl+P opens from every tab")
real_exec = oyarsa.PreferencesDialog.exec
opened = []
oyarsa.PreferencesDialog.exec = lambda self: opened.append(self.sidebar.count()) or 0
try:
    for tab, what in ((w.library_tab, "Music"), (w.audiobooks_tab, "Audiobooks"),
                      (w.podcasts_tab, "Podcasts"), (w.tagger_tab, "Tags"),
                      (w.devices_tab, "Devices"), (w.sync_tab, "Syncing")):
        w.tabs.setCurrentWidget(tab)
        w.activateWindow()
        app.processEvents()
        opened.clear()
        QTest.keyClick(w, Qt.Key.Key_P, Qt.KeyboardModifier.ControlModifier)
        app.processEvents()
        check(f"Ctrl+P opens Preferences from {what}", opened == [13], opened)
finally:
    oyarsa.PreferencesDialog.exec = real_exec
prefs_action = next(a for a in w.actions() if a.text() == "Preferences…")
check("Ctrl+P stays on the window and in the Tools menu",
      prefs_action.shortcut().toString() == "Ctrl+P"
      and any(prefs_action in menu.actions() for menu in w._menu_sets["library"]),
      prefs_action.shortcut().toString())

section("preferences: the per-tab menu shortcuts still swap")
w.tabs.setCurrentWidget(w.library_tab)
app.processEvents()
library_live = [a for a, _seq in w._menu_shortcuts["library"] if not a.shortcut().isEmpty()]
w.tabs.setCurrentWidget(w.tagger_tab)
app.processEvents()
tags_cleared = all(a.shortcut().isEmpty() for a, _seq in w._menu_shortcuts["library"])
w.tabs.setCurrentWidget(w.library_tab)
app.processEvents()
check("the player menu shortcuts come back on the player tabs and go on Tags",
      bool(library_live) and tags_cleared
      and all(not a.shortcut().isEmpty() for a, _seq in w._menu_shortcuts["library"]),
      (len(library_live), tags_cleared))
check("Preferences is not part of the swap", not any(
      a is prefs_action for a, _seq in w._menu_shortcuts["library"]
      + w._menu_shortcuts["tags"]))
w.close()

print("\n== summary\n")
failed = [name for name, ok in RESULTS if not ok]
print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
sys.stdout.flush()
# the window's watcher threads are torn down by Qt at exit and a thread still
# polling a drive aborts the interpreter; the checks above have already run
shutil.rmtree(HOME, True)
os._exit(1 if failed else 0)
