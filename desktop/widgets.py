"""Small reusable Qt components for the offline UI."""

from math import ceil, floor, log10

from PySide6.QtCore import QDate, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

NAVY = "#0F172A"
SKY = "#38BDF8"
BLUE = "#0478b9"
MINT = "#008779"
MUTED = "#63738a"
STYLES = """
QWidget {color:#0F172A; font-size:14px;}
QMainWindow, #body, #scroll, #scroll > QWidget > QWidget { background:#f3f6fa; border:0; }
QLabel {background:transparent;}
#side {background:#0F172A;}
#card {background:white; border:1px solid #e0e7f0; border-radius:14px;}
#empty {background:#e5f4fe; border-radius:10px;}
#ok {background:#def6ee; color:#086551; border-radius:9px; padding:10px 14px;}
#hint {background:#e1f3ff; color:#14547c; border-radius:9px; padding:10px 14px;}
#error {background:#fee8e6; color:#9a3029; border-radius:9px; padding:10px 14px;}
QPushButton, QComboBox, QDateEdit, QLineEdit {
 background:#fff; border:1px solid #d5deea; border-radius:8px; padding:7px 12px; min-height:21px;}
QPushButton {font-weight:600; padding:8px 15px;}
QPushButton:hover, QComboBox:hover, QDateEdit:hover, QLineEdit:focus {border-color:#38BDF8;background:#f3fbff;}
QPushButton:pressed {background:#dbedfc;}
QPushButton:disabled {background:#e6ecf4;color:#77859b;border-color:#e6ecf4;}
QPushButton#primary {background:#38BDF8; color:#082438; border-color:#38BDF8;}
QPushButton#primary:hover {background:#67d2fc; border-color:#67d2fc;}
QPushButton#primary:pressed {background:#0ea5e9;}
QPushButton#primary:disabled {background:#d6e5f0;color:#6b819a;border-color:#d6e5f0;}
QPushButton#nav {padding:12px 14px; color:#b6c4d9;background:transparent;text-align:left;border:none;font-weight:500;}
QPushButton#nav:hover {color:white;background:#1a2a43;}
QPushButton#nav:checked {color:#66d0ff;background:#183650;font-weight:600;}
QPushButton#switch {color:#e4efff;background:#1b2b44;border:1px solid #30445e;text-align:left;padding:9px 10px;}
QPushButton#switch:hover {background:#233b58;}
QPushButton#text {background:transparent;border:0;color:#0675ac;padding:5px 6px;}
QPushButton#text:hover {background:#e7f6ff;}
QPushButton#tab {background:transparent;color:#60728a;border:none; padding:5px 12px; font-size:13px;}
QPushButton#tab:checked {color:#006da4;background:#e4f4ff;}
QComboBox, QDateEdit {padding-right:10px;}
QComboBox::drop-down, QDateEdit::drop-down {width:23px;border:0;background:transparent;}
QComboBox QAbstractItemView {background:#fff; selection-background-color:#ddf0ff; selection-color:#075985;}
QTableWidget {background:#ffffff;alternate-background-color:#f8fafc; border:0;gridline-color:#eef2f6;
 selection-background-color:#e0f3ff;selection-color:#0f5178;outline:0;}
QTableWidget::item {padding:0px 7px; border-bottom:1px solid #edf1f7;}
QHeaderView::section {background:#edf3f9;color:#52637b; font-size:12px; font-weight:600; padding:9px 6px; border:0;}
QScrollBar:vertical {width:9px;background:transparent;}
QScrollBar::handle:vertical {min-height:32px;background:#ccd6e3;border-radius:4px;}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0;}
QToolTip {color:white;background:#0f172a;padding:6px;border:0;}
QCalendarWidget QToolButton {color:white;}
"""
PATHS = {
    "overview": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "import": "M12 16V3 M6 9l6-6 6 6 M3 15v5h18v-5",
    "model": "M5 8l7-4 7 4v8l-7 4-7-4z M5 8l7 4 7-4 M12 12v8",
    "forecast": "M3 20V4 M3 20h18 M6 15l5-6 4 3 6-8 M16 4h5v5",
    "history": "M3 12a9 9 0 1 1 2.6 6.4 M3 6v6h6 M12 7v5l3 2",
    "log": "M6 3h12v18H6z M9 8h6 M9 12h6 M9 16h4",
    "download": "M12 3v12 M6 10l6 6 6-6 M3 16v5h18v-5",
    "energy": "M14 2L4 14h7l-1 8 10-13h-7z",
    "mean": "M2 12h4l3-8 5 16 3-8h5",
    "peak": "M3 19L10 6l4 7 3-5 5 11z",
    "check": "M5 12l5 5 9-10 M21 12a9 9 0 1 1-3-7",
    "arrow": "M4 12h16 M14 6l6 6-6 6",
    "help": "M3 12a9 9 0 1 1 18 0 9 9 0 0 1-18 0 M9 9a3 3 0 1 1 4 3q-1 .4-1 2 M12 17v.2",
    "swap": "M4 8h16l-4-4 M20 16H4l4 4",
    "add": "M5 12h14 M12 5v14",
}


def icon(key, color=NAVY):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[key]}" fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pic = QPixmap(56, 56)
    pic.fill(Qt.transparent)
    p = QPainter(pic)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    return QIcon(pic)


def label(text, size=14, color=NAVY, weight=400, wrap=False):
    item = QLabel(str(text))
    item.setTextFormat(Qt.PlainText)
    item.setStyleSheet(f"font-size:{size}px;font-weight:{weight};color:{color};")
    item.setWordWrap(wrap)
    return item


def button(text, fn, style="", symbol=None):
    item = QPushButton(text)
    item.setObjectName(style)
    item.setCursor(Qt.PointingHandCursor)
    item.clicked.connect(lambda _: fn())
    if symbol:
        item.setIcon(icon(symbol))
        item.setIconSize(QSize(18, 18))
    return item


def row(*items, gap=10):
    layout = QHBoxLayout()
    layout.setSpacing(gap)
    for it in items:
        if it is None:
            layout.addStretch(1)
        elif isinstance(it, (QHBoxLayout, QVBoxLayout)):
            layout.addLayout(it)
        else:
            layout.addWidget(it)
    return layout


def card(padding=20, gap=13):
    f = QFrame()
    f.setObjectName("card")
    box = QVBoxLayout(f)
    box.setContentsMargins(padding, padding, padding, padding)
    box.setSpacing(gap)
    return f, box


def number(value, digits=2):
    if value is None:
        return "—"
    return f"{value:,.{digits}f}".replace(",", "\u202f").replace(".", ",")


def percent(value, digits=2):
    return "—" if value is None else number(value, digits) + " %"


def metric(title, value, note, key, color=BLUE):
    f, box = card(16, 6)
    marker = QLabel()
    marker.setPixmap(icon(key, color).pixmap(19, 19))
    box.addLayout(row(label(title, 13, MUTED, 500), None, marker, gap=5))
    val = label(value, 24, NAVY, 650)
    val.setToolTip(str(value))
    val.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    box.addWidget(val)
    caption = label(note, 12, MUTED)
    caption.setToolTip(note)
    caption.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
    box.addWidget(caption)
    return f


def chevron(field):
    p = QPainter(field)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(MUTED), 1.6, Qt.SolidLine, Qt.RoundCap))
    x, y = field.width() - 15, field.height() / 2
    p.drawLine(QPointF(x - 4, y - 2), QPointF(x, y + 2))
    p.drawLine(QPointF(x, y + 2), QPointF(x + 4, y - 2))


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        chevron(self)


class DateField(QDateEdit):
    def paintEvent(self, event):
        super().paintEvent(event)
        chevron(self)


def date_field(d):
    w = DateField(QDate(d.year, d.month, d.day))
    w.setDisplayFormat("dd.MM.yyyy")
    w.setCalendarPopup(True)
    w.setMinimumWidth(132)
    w.setMaximumWidth(154)
    w.setKeyboardTracking(False)
    return w


def table(head, rows, align_at=None, height=235):
    t = QTableWidget(len(rows), len(head))
    t.verticalHeader().hide()
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.verticalHeader().setDefaultSectionSize(35)
    t.setHorizontalHeaderLabels(head)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setMinimumHeight(height)
    t.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    for i, rec in enumerate(rows):
        for j, s in enumerate(rec):
            cell = QTableWidgetItem(str(s))
            cell.setToolTip(str(s))
            cell.setTextAlignment(
                Qt.AlignVCenter
                | (Qt.AlignRight if align_at is not None and j >= align_at else Qt.AlignLeft)
            )
            t.setItem(i, j, cell)
    return t


class Chart(QWidget):
    """Plot observations on a real numeric scale. Gaps remain missing."""

    def __init__(self, ticks, series):
        super().__init__()
        self.ticks = ticks
        self.series = series
        self.hover = None
        self.setMouseTracking(True)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        f = QFont(self.font())
        f.setPixelSize(12)
        p.setFont(f)
        points = [v for _, _, values in self.series for v in values if v is not None]
        if not points:
            p.setPen(QColor(MUTED))
            p.drawText(self.rect(), Qt.AlignCenter, "За выбранный период измерений нет")
            return
        high, low = max(points), min(points)
        delta = (high - low) or max(abs(high) * 0.1, 1)
        unit = 10 ** floor(log10(delta / 4))
        step = next(m * unit for m in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if m * unit >= delta / 4)
        lo = max(0, floor((low - 0.1 * delta) / step) * step)
        hi = ceil((high + 0.1 * delta) / step) * step
        n = round((hi - lo) / step)
        digits = next((k for k in range(7) if abs(round(step, k) - step) < 1e-10), 6)
        left = p.fontMetrics().horizontalAdvance(number(hi, digits)) + 15
        top = 15
        w = self.width() - left - 27
        h = self.height() - top - 32
        self.span = left, w
        count = len(self.ticks)

        def x(i):
            return left + (i / (count - 1) if count > 1 else 0.5) * w

        def y(v):
            return top + h - h * (v - lo) / (hi - lo)

        for k in range(n + 1):
            value = lo + step * k
            y0 = y(value)
            p.setPen(QPen(QColor("#e6edf5"), 1))
            p.drawLine(QPointF(left, y0), QPointF(left + w, y0))
            p.setPen(QColor(MUTED))
            p.drawText(
                QRectF(0, y0 - 10, left - 12, 20), Qt.AlignRight | Qt.AlignVCenter, number(value, digits)
            )
        stride = max(1, ceil(count / max(1, w // 60)))
        for i in range(0, count, stride):
            p.drawText(QRectF(x(i) - 27, top + h + 7, 54, 22), Qt.AlignCenter, self.ticks[i])
        for pos, (_, color, values) in reversed(list(enumerate(self.series))):
            pen = QPen(
                QColor(color),
                2.6 if pos == 0 else 2,
                Qt.DashLine if pos == 2 else Qt.SolidLine,
                Qt.RoundCap,
                Qt.RoundJoin,
            )
            path = QPainterPath()
            first = None
            for i, v in enumerate(list(values) + [None]):
                if v is None:
                    if first is None:
                        continue
                    if pos == 0:
                        fill = QPainterPath(path)
                        fill.lineTo(x(i - 1), top + h)
                        fill.lineTo(x(first), top + h)
                        fill.closeSubpath()
                        g = QLinearGradient(0, top, 0, top + h)
                        c = QColor(color)
                        c.setAlpha(63)
                        g.setColorAt(0, c)
                        c.setAlpha(3)
                        g.setColorAt(1, c)
                        p.fillPath(fill, g)
                    p.setPen(pen)
                    p.drawPath(path)
                    if i == first + 1:
                        p.setBrush(QColor(color))
                        p.drawEllipse(QPointF(x(first), y(values[first])), 2.5, 2.5)
                        p.setBrush(Qt.NoBrush)
                    path = QPainterPath()
                    first = None
                elif first is None:
                    first = i
                    path.moveTo(x(i), y(v))
                else:
                    path.lineTo(x(i), y(v))
        # Show measured points even where the forecast line almost coincides.
        for name, color, values in self.series:
            if name == "Факт":
                p.setPen(QPen(QColor("#ffffff"), 1.2))
                p.setBrush(QColor(color))
                for i, v in enumerate(values):
                    if v is not None:
                        p.drawEllipse(QPointF(x(i), y(v)), 3.2, 3.2)
        if self.hover is not None:
            i = self.hover
            p.setPen(QPen(QColor("#a1b3c9"), 1, Qt.DashLine))
            p.drawLine(QPointF(x(i), top), QPointF(x(i), top + h))
            for _, color, values in self.series:
                if values[i] is not None:
                    p.setBrush(QColor(color))
                    p.setPen(QPen(QColor("white"), 2))
                    p.drawEllipse(QPointF(x(i), y(values[i])), 5, 5)

    def mouseMoveEvent(self, event):
        if not hasattr(self, "span"):
            return
        left, w = self.span
        self.hover = max(
            0,
            min(
                len(self.ticks) - 1,
                round((event.position().x() - left) / max(1, w) * (len(self.ticks) - 1)),
            ),
        )
        i = self.hover
        s = [self.ticks[i]] + [
            f"{name}   {number(values[i], 3)} кВт·ч" for name, _, values in self.series
        ]
        QToolTip.showText(event.globalPosition().toPoint(), "\n".join(s), self)
        self.update()

    def leaveEvent(self, event):
        self.hover = None
        QToolTip.hideText()
        self.update()
