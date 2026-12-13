"""GridTensor desktop interface."""

import json
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import data
from .widgets import (
    BLUE,
    MINT,
    MUTED,
    NAVY,
    SKY,
    STYLES,
    Chart,
    Choice,
    button,
    card,
    date_field,
    icon,
    label,
    metric,
    number,
    percent,
    row,
    table,
)

PAGES = [
    ("overview", "Обзор", "Обзор потребления"),
    ("import", "Импорт данных", "Импорт измерений"),
    ("model", "Модели", "Обучение модели"),
    ("forecast", "Прогноз", "Прогноз на сутки"),
    ("history", "История", "История прогнозов"),
    ("log", "Журнал", "Журнал операций"),
    ("help", "Справка", "Как работать с GridTensor"),
]
STATES = {
    "candidate": "Готова к выбору",
    "baseline": "Сезонный точнее или равен",
    "published": "Активна",
    "archived": "Архив",
}
ACTIONS = {
    "login": "Запуск",
    "import.accepted": "Импорт принят",
    "import.rejected": "Импорт отклонён",
    "forecast": "Прогноз",
    "train": "Обучение",
    "evaluate": "Оценка",
    "publish": "Выбор метода",
    "export.csv": "Экспорт CSV",
    "export.xlsx": "Экспорт XLSX",
    "meter.add": "Новая точка",
    "model.unavailable": "Модель недоступна",
    "forecast.failed": "Ошибка прогноза",
}
D = timedelta(days=1)


def fmt(d):
    return d.strftime("%d.%m.%Y")


def timestamp(t):
    return data.local(t).strftime("%d.%m.%Y  %H:%M")


def method(m):
    return "Градиентный бустинг" if m == "hgb-v1" else "Сезонный"


class Events(QObject):
    done = Signal(object, str)


class Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = Events()

    def run(self):
        try:
            result = self.fn()
        except Exception as e:
            self.signals.done.emit(None, str(e) or type(e).__name__)
        else:
            self.signals.done.emit(result, "")


class Window(QMainWindow):
    def __init__(self, root):
        super().__init__()
        self.root = Path(root)
        self.settings = self.root / "window.json"
        self.job = None
        self.page = 0
        self.notice = None
        self.setWindowTitle("GridTensor")
        self.setMinimumSize(920, 595)
        display = self.screen().availableGeometry()
        self.resize(min(1260, display.width() - 36), min(800, display.height() - 55))
        self.setStyleSheet(STYLES)
        outer = QWidget()
        self.setCentralWidget(outer)
        shell = QHBoxLayout(outer)
        shell.setContentsMargins(0, 0, 0, 0)
        shell.setSpacing(0)
        self.left = QFrame()
        self.left.setObjectName("side")
        self.left.setFixedWidth(211)
        menu = QVBoxLayout(self.left)
        menu.setContentsMargins(15, 22, 15, 18)
        menu.setSpacing(5)
        logo = QLabel()
        logo.setPixmap(
            QPixmap(str(Path(__file__).with_name("grid.png"))).scaled(
                46, 46, Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
        )
        menu.addLayout(row(logo, label("GridTensor", 21, "#ffffff", 650), None, gap=5))
        menu.addSpacing(25)
        menu.addWidget(label("   АНАЛИТИКА", 11, "#8093b0", 600))
        menu.addSpacing(4)
        self.nav = []
        for i, (key, name, _) in enumerate(PAGES):
            if i == 5:
                menu.addSpacing(16)
                menu.addWidget(label("   СИСТЕМА", 11, "#8093b0", 600))
                menu.addSpacing(4)
            btn = button("  " + name, lambda i=i: self.show_page(i), "nav")
            btn.setIconSize(QSize(19, 19))
            btn.setCheckable(True)
            self.nav.append(btn)
            menu.addWidget(btn)
        menu.addStretch()
        self.workspace = label("", 13, "#dbeafe", 600)
        menu.addWidget(self.workspace)
        self.switch = button("", self.switch_mode, "switch")
        self.switch.setIcon(icon("swap", SKY))
        menu.addWidget(self.switch)
        shell.addWidget(self.left)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("scroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        shell.addWidget(self.scroll, 1)
        try:
            current = json.loads(self.settings.read_text(encoding="utf-8"))
            self.demo = bool(current["demo"])
            self.meter = current["meter"]
        except (ValueError, KeyError, OSError, TypeError):
            self.demo = True
            self.meter = "M01"
        self.load_workspace()

    def load_workspace(self):
        data.open_workspace(self.root, self.demo)
        self.workspace.setText("   ●  " + ("Учебный пример" if self.demo else "Мои данные"))
        self.switch.setText("  " + ("Мои данные" if self.demo else "Учебный пример"))
        self.set_meter(self.meter)

    def switch_mode(self):
        self.demo = not self.demo
        self.meter = "M01"
        self.load_workspace()

    def set_meter(self, meter):
        self.meters = data.meters()
        self.meter = meter if meter in [m["id"] for m in self.meters] else "M01"
        self.settings.write_text(json.dumps({"demo": self.demo, "meter": self.meter}), encoding="utf-8")
        self.run_id = None
        self.last = data.latest(self.meter)
        self.end = self.start = self.last or datetime.now(data.ZONE).date()
        self.day = self.end + D
        self.show_page(0)

    def message(self, s, style="hint"):
        self.notice.setMargin(8)
        self.notice.setObjectName(style)
        self.notice.setText(s)
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        self.notice.show()

    def work(self, description, fn, after):
        if self.job is not None:
            return
        self.message(description)
        self.progress.show()
        self.left.setEnabled(False)
        self.scroll.setEnabled(False)
        self.after = after
        self.job = Job(fn)
        self.job.signals.done.connect(self.completed, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(self.job)

    @Slot(object, str)
    def completed(self, result, error):
        self.left.setEnabled(True)
        self.scroll.setEnabled(True)
        self.progress.hide()
        self.job = None
        if error:
            if self.page == 1:
                self.show_page(1)
            self.message(error, "error")
        else:
            self.after(result)

    def closeEvent(self, event):
        if self.job is not None:
            event.ignore()
            self.message("Дождитесь окончания операции, затем закройте окно.")
        else:
            event.accept()

    def show_page(self, idx):
        if self.job is not None:
            return
        self.page = idx
        for i, btn in enumerate(self.nav):
            btn.setChecked(idx == i)
            btn.setIcon(icon(PAGES[i][0], SKY if i == idx else "#afc0da"))
        for key in (
            "chart",
            "charttabs",
            "viewtable",
            "publish_btn",
            "score_btn",
            "train_btn",
            "forecast_btn",
            "fact_btn",
            "history_table",
        ):
            setattr(self, key, None)
        self.body = QWidget()
        self.body.setObjectName("body")
        self.body.setMinimumWidth(686)
        self.box = QVBoxLayout(self.body)
        self.box.setContentsMargins(27, 24, 27, 24)
        self.box.setSpacing(16)
        title = label(PAGES[idx][2], 25, NAVY, 650)
        self.choose = Choice()
        self.choose.setFixedWidth(231)
        for m in self.meters:
            self.choose.addItem(m["id"] + "  ·  " + m["name"], m["id"])
        self.choose.setCurrentIndex(self.choose.findData(self.meter))
        self.choose.currentIndexChanged.connect(lambda _: self.set_meter(self.choose.currentData()))
        top = row(title, None)
        if idx < 5:
            top.addWidget(self.choose)
            if not self.demo:
                add = button("", self.new_meter, "", "add")
                add.setFixedWidth(42)
                add.setToolTip("Добавить точку учёта")
                top.addWidget(add)
        self.box.addLayout(top)
        self.notice = QLabel()
        self.notice.setTextFormat(Qt.PlainText)
        self.notice.setWordWrap(True)
        self.notice.hide()
        self.box.addWidget(self.notice)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(4)
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.box.addWidget(self.progress)
        (self.overview, self.imports, self.models, self.forecast, self.history, self.log, self.help)[
            idx
        ]()
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        self.scroll.setWidget(self.body)
        self.scroll.verticalScrollBar().setValue(0)

    def new_meter(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Новая точка учёта")
        form = QFormLayout(dialog)
        code, name = QLineEdit(), QLineEdit()
        code.setPlaceholderText("Например, M02")
        name.setPlaceholderText("Например, Цех № 1")
        form.addRow("Код в файле", code)
        form.addRow("Название", name)
        form.addRow(label("Новосибирск  ·  UTC+7", 13, MUTED))
        form.addRow(row(button("Отмена", dialog.reject), button("Добавить", dialog.accept, "primary")))
        if dialog.exec():
            try:
                data.add_meter(code.text().strip(), name.text().strip())
                self.set_meter(code.text().strip())
            except ValueError as e:
                self.message(str(e), "error")

    def empty(self, title, desc, action, target):
        f, b = card(32, 16)
        b.addStretch()
        b.addWidget(label(title, 21, NAVY, 600), 0, Qt.AlignCenter)
        info = label(desc, 14, MUTED, 400, True)
        info.setAlignment(Qt.AlignCenter)
        b.addWidget(info)
        b.addWidget(button(action, lambda: self.show_page(target), "primary"), 0, Qt.AlignCenter)
        b.addStretch()
        self.box.addWidget(f, 1)

    def metrics(self, *items):
        line = row(gap=12)
        for args in items:
            line.addWidget(metric(*args), 1)
        self.box.addLayout(line)

    def plot(self, title, ticks, series, head, rows):
        f, b = card(19, 12)
        self.charttabs = QStackedWidget()
        self.chart = Chart(ticks, series)
        self.viewtable = table(head, rows, 1, 205)
        self.charttabs.addWidget(self.chart)
        self.charttabs.addWidget(self.viewtable)
        top = row(label(title, 17, NAVY, 600), None, gap=3)
        self.tabs = QButtonGroup(f)
        for i, text in enumerate(["График", "Таблица"]):
            t = button(text, lambda i=i: self.charttabs.setCurrentIndex(i), "tab")
            t.setCheckable(True)
            t.setChecked(i == 0)
            self.tabs.addButton(t, i)
            top.addWidget(t)
        b.addLayout(top)
        line = row(label("кВт·ч", 12, MUTED), None)
        for name, color, _ in series:
            line.addWidget(label("●", 14, color, 600))
            line.addWidget(label(name, 12, MUTED))
        b.addLayout(line)
        b.addWidget(self.charttabs, 1)
        self.box.addWidget(f, 1)

    def overview(self):
        if not self.last:
            self.empty(
                "Пока нет измерений",
                f"Загрузите файл CSV или XLSX для точки {self.meter}. Для другой точки нажмите «+» рядом с её названием.",
                "Выбрать данные",
                1,
            )
            return
        self.from_field = date_field(self.start)
        self.to_field = date_field(self.end)
        self.apply_btn = button("Показать", self.change_period)
        self.box.addLayout(
            row(
                label("С", 13, MUTED),
                self.from_field,
                label("по", 13, MUTED),
                self.to_field,
                self.apply_btn,
                None,
                button("Суточный прогноз", lambda: self.show_page(3), "primary", "forecast"),
            )
        )
        p = data.profile(self.meter, self.start, self.end)
        real = [r for r in p["hours"] if r["kwh"] is not None]
        total = sum(r["kwh"] for r in real)
        peak = max(real, key=lambda r: r["kwh"]) if real else None
        self.metrics(
            ("Потребление", number(total if real else None), "кВт·ч за период", "energy"),
            ("В среднем", number(total / len(real) if real else None), "кВт·ч за час", "mean", MINT),
            (
                "Пиковый час",
                number(peak["kwh"] if peak else None),
                datetime.fromisoformat(peak["ts"]).strftime("%d.%m  ·  %H:%M") if peak else "—",
                "peak",
                "#8561d2",
            ),
            (
                "Полнота",
                percent(100 * p["coverage"], 1 if 0 < p["coverage"] < 1 else 0),
                f"{len(real)} из {len(p['hours'])} ч",
                "check",
                MINT,
            ),
        )
        if self.start == self.end:
            ticks = [v["ts"][11:16] for v in p["hours"]]
            values = [v["kwh"] for v in p["hours"]]
            prev = [v["kwh"] for v in data.profile(self.meter, self.start - D, self.end - D)["hours"]]
            series = [("Выбранные сутки", "#079ee9", values)]
            if any(v is not None for v in prev):
                series.append(("Предыдущие сутки", "#9cabbe", prev))
            self.plot(
                "Почасовой расход",
                ticks,
                series,
                ["Час", "Расход, кВт·ч", "Сутками ранее, кВт·ч"],
                [[t, number(v, 3), number(old, 3)] for t, v, old in zip(ticks, values, prev)],
            )
        else:
            ticks = [date.fromisoformat(day).strftime("%d.%m") for day in p["days"]]
            days = list(p["days"].values())
            self.plot(
                "Расход по дням",
                ticks,
                [("По имеющимся измерениям", "#079ee9", [d["known_kwh"] for d in days])],
                ["Дата", "Расход, кВт·ч", "Часов с данными", "Ожидалось"],
                [
                    [fmt(date.fromisoformat(k)), number(v["known_kwh"], 3), v["observed"], v["expected"]]
                    for k, v in p["days"].items()
                ],
            )
        text = "Новосибирск  ·  UTC+7     /     Последние данные за " + fmt(self.last)
        self.box.addLayout(
            row(
                label(text, 13, MUTED),
                None,
                button("Загрузить данные", lambda: self.show_page(1), "text"),
            )
        )

    def change_period(self):
        a, b = self.from_field.date().toPython(), self.to_field.date().toPython()
        if not 0 <= (b - a).days <= 365:
            self.message("Начало должно быть не позже конца. Период — до 366 дней.", "error")
            return
        self.start, self.end = a, b
        self.show_page(0)

    def imports(self):
        f, b = card()
        b.addLayout(
            row(
                label("Файл измерений", 17, NAVY, 600),
                None,
                button("Скачать образец", self.save_sample, "text"),
            )
        )
        b.addWidget(
            label(
                "CSV в UTF-8 или первый лист XLSX, до 10 МБ. Укажите дату и время с часовым поясом, например 2026-04-04T00:00:00+07:00. В Excel используйте текстовый формат времени.",
                13,
                MUTED,
                400,
                True,
            )
        )
        self.fields = {}
        fields = row()
        for key, name in [
            ("meter_id", "Код точки"),
            ("timestamp", "Начало интервала"),
            ("consumption_kwh", "Расход, кВт·ч"),
        ]:
            box = QVBoxLayout()
            field = QLineEdit()
            field.setPlaceholderText(key)
            self.fields[key] = field
            box.addWidget(label(name, 13, MUTED))
            box.addWidget(field)
            fields.addLayout(box, 1)
        b.addLayout(fields)
        b.addWidget(
            label(
                "Если заголовки совпадают с подсказками, оставьте поля пустыми. Код в файле должен совпадать с кодом зарегистрированной точки.",
                12,
                MUTED,
                400,
                True,
            )
        )
        self.step = Choice()
        self.step.addItem("60 минут", 60)
        self.step.addItem("30 минут", 30)
        b.addLayout(
            row(
                label("Интервал", 13, MUTED),
                self.step,
                None,
                button("Выбрать и загрузить", self.pick_file, "primary", "import"),
            )
        )
        self.box.addWidget(f)
        if self.demo:
            self.fact_btn = button("Загрузить факт за 05.04.2026", self.load_fact)
            self.box.addLayout(row(label("Учебные данные  ·  M01", 14, BLUE, 600), None, self.fact_btn))
        f, b = card()
        b.addWidget(label("Последние загрузки", 17, NAVY, 600))
        lines = []
        for rec in data.imports():
            ok = rec["status"] == "accepted"
            if ok:
                report = json.loads(rec["note"])
                detail = f"+{report['added']} ч  ·  Повторов {report['repeated']}  ·  Пропусков {report['missing']}"
            else:
                detail = rec["note"]
            lines.append(
                [timestamp(rec["created_at"]), rec["filename"], "Принят" if ok else "Отклонён", detail]
            )
        if lines:
            t = table(["Время", "Файл", "Статус", "Результат"], lines, height=126)
            for i in [0, 2]:
                t.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents)
            b.addWidget(t, 1)
        else:
            b.addWidget(label("Протокол появится после первой загрузки.", 14, MUTED))
        self.box.addWidget(f, 1)

    def save_sample(self):
        raw = f"meter_id,timestamp,consumption_kwh\r\n{self.meter},2026-04-04T00:00:00+07:00,54.2\r\n"
        self.save("sample.csv", "CSV (*.csv)", lambda: raw.encode("utf-8-sig"))

    def pick_file(self):
        file, _ = QFileDialog.getOpenFileName(self, "Файл измерений", "", "Измерения (*.csv *.xlsx)")
        if file:
            names = {key: x.text().strip() or key for key, x in self.fields.items()}
            self.import_path(file, self.step.currentData(), names)

    def load_fact(self):
        self.import_path(data.ROOT / "examples/fact.csv", 60, {})

    def import_path(self, path, step, names):
        def accepted(r):
            new_last = data.latest(self.meter)
            if new_last and self.last != new_last:
                self.start = self.end = self.last = new_last
                if not self.run_id:
                    self.day = self.last + D
            self.show_page(1)
            self.message(
                f"Принято часов {r['added']}  ·  Повторов {r['repeated']}  ·  Пропусков {r['missing']}  ·  Полнота {percent(r['coverage'] * 100, 2)}",
                "ok",
            )

        self.work(
            "Проверка интервалов и сохранение измерений…",
            lambda: data.import_file(path, step, names),
            accepted,
        )

    def models(self):
        if not self.last:
            self.empty(
                "Нет истории для обучения",
                "Требуется не менее 90 суток измерений для выбранной точки.",
                "Перейти к импорту",
                1,
            )
            return
        f, b = card()
        self.cutoff = date_field(self.day)
        self.train_btn = button("Обучить модель", self.train, "primary", "model")
        b.addLayout(row(label("Прогноз с даты", 14, MUTED), self.cutoff, None, self.train_btn))
        b.addWidget(
            label(
                "Модель обучается на 90 сутках до указанной даты. Требуется минимум 2 052 часа из 2 160. Для проверки последние три дня прогнозируются по очереди.",
                13,
                MUTED,
                400,
                True,
            )
        )
        self.box.addWidget(f)
        models = data.models(self.meter)
        if not models:
            self.empty(
                "Активен сезонный метод",
                "Он использует расход в тот же час неделю назад. После обучения можно сравнить его с градиентным бустингом.",
                "Перейти к прогнозу",
                3,
            )
            return
        recent = models[0]
        self.metrics(
            ("Бустинг · WAPE", percent(recent["ml"]["wape"], 3), "Ошибка на проверке", "model"),
            (
                "Сезонный · WAPE",
                percent(recent["baseline"]["wape"], 3),
                "Ошибка на тех же часах",
                "forecast",
                MINT,
            ),
            ("Часов проверки", str(recent["ml"]["n"]), "из 72 возможных", "check", MINT),
        )
        state = recent["state"]
        if state in ("candidate", "baseline"):
            better = state == "candidate"
            txt = (
                "Бустинг точнее на проверке. Применить модель для новых прогнозов?"
                if better
                else "Бустинг не улучшил WAPE. Можно выбрать сезонный метод."
            )
            self.publish_btn = button(
                "Применить модель" if better else "Выбрать сезонный",
                lambda: self.activate(recent["id"]),
                "primary",
            )
            self.box.addLayout(row(label(txt, 14, NAVY, 500, True), None, self.publish_btn))
        f, b = card()
        b.addLayout(
            row(
                label("Версии модели", 17, NAVY, 600),
                None,
                button("К прогнозу", lambda: self.show_page(3), "text"),
            )
        )
        lines = [
            [
                r["id"][:8],
                timestamp(r["created_at"]),
                fmt(data.local(r["cutoff"])),
                percent(r["ml"]["wape"], 3),
                STATES[r["state"]],
            ]
            for r in models
        ]
        b.addWidget(table(["Версия", "Обучена", "С даты", "WAPE", "Статус"], lines, height=135))
        self.box.addWidget(f, 1)

    def train(self):
        self.day = self.cutoff.date().toPython()
        self.work(
            "Обучение и проверка модели…",
            lambda: data.train(self.meter, self.day),
            lambda _: self.show_page(2),
        )

    def activate(self, version):
        def done(r):
            self.show_page(2)
            self.run_id = None
            self.message("Для новых прогнозов выбран метод «" + method(r["method"]) + "».", "ok")

        self.work("Сохранение выбора…", lambda: data.publish(version), done)

    def forecast(self):
        if not self.last:
            self.empty(
                "Пока нет данных для прогноза",
                "Для первого расчёта нужны все 24 измерения за тот же день предыдущей недели.",
                "Перейти к импорту",
                1,
            )
            return
        self.day_field = date_field(self.day)
        self.forecast_btn = button("Рассчитать", self.calculate, "primary", "forecast")
        self.box.addLayout(
            row(
                label("Дата прогноза", 14, MUTED),
                self.day_field,
                self.forecast_btn,
                None,
                button("История", lambda: self.show_page(4), "text"),
            )
        )
        if not self.run_id:
            active = next((m for m in data.models(self.meter) if m["state"] == "published"), None)
            if active:
                title = "Градиентный бустинг"
                info = (
                    "Версия "
                    + active["id"][:8]
                    + " доступна с "
                    + fmt(data.local(active["cutoff"]))
                    + ". Для более ранних дат используется сезонный метод."
                )
            else:
                title = "Сезонный метод"
                info = "Прогноз повторит 24 часовых значения за тот же день прошлой недели. Для сравнения методов можно обучить модель."
            self.empty(title, info, "Открыть модели", 2)
            return
        r = data.report(self.run_id)
        rows = r["hours"]
        head = r["forecast"]
        score = next((s for s in r["scores"] if s["method"] == "all"), None)
        n = sum(v["actual"] is not None for v in rows)
        valid = score and score["n"] == n
        self.metrics(
            (
                "Прогноз, кВт·ч",
                number(sum(v["prediction"] for v in rows)),
                method(head["method"]),
                "energy",
            ),
            (
                "Факт, кВт·ч",
                number(sum(v["actual"] or 0 for v in rows)) if n else "—",
                f"Получено {n} из 24 ч",
                "check",
                MINT,
            ),
            (
                "Ошибка WAPE",
                percent(score["wape"], 3) if valid else "—",
                "По совпавшим часам" if valid else "Ожидает оценки",
                "mean",
            ),
        )
        ticks = [v["ts"][11:16] for v in rows]
        lines = [
            [t] + [number(v[k], 3) for k in ("prediction", "baseline", "actual", "error")]
            for t, v in zip(ticks, rows)
        ]
        series = [("Прогноз", "#079ee9", [v["prediction"] for v in rows])]
        if n:
            series.append(("Факт", MINT, [v["actual"] for v in rows]))
        if head["method"] == "hgb-v1":
            series.append(("Неделю назад", "#97a6be", [v["baseline"] for v in rows]))
        self.plot(
            "Сутки  ·  " + fmt(date.fromisoformat(head["target_day"])),
            ticks,
            series,
            ["Час", "Прогноз", "Неделю назад", "Факт", "Факт − прогноз"],
            lines,
        )
        if valid:
            note = f"MAE  {number(score['mae'], 4)} кВт·ч     RMSE  {number(score['rmse'], 4)} кВт·ч"
            base = next((s for s in r["scores"] if s["method"] == "seasonal_common"), None)
            paired = next((s for s in r["scores"] if s["method"] == "model_common"), None)
            if base and paired and head["method"] == "hgb-v1":
                note += f"     WAPE на {base['n']} ч  {percent(paired['wape'], 3)} против {percent(base['wape'], 3)}"
            self.box.addWidget(label(note, 13, MUTED, 500, True))
        self.score_btn = button("Оценить точность", self.score, "primary", "check")
        self.box.addLayout(
            row(
                self.score_btn,
                button("Загрузить факт", lambda: self.show_page(1), "text"),
                None,
                button("CSV", lambda: self.save_report("csv"), "", "download"),
                button("XLSX", lambda: self.save_report("xlsx"), "", "download"),
            )
        )

    def calculate(self):
        self.day = self.day_field.date().toPython()
        self.work(
            "Расчёт на 24 часа…",
            lambda: data.predict(self.meter, self.day),
            lambda r: self.open_run(r["id"]),
        )

    def open_run(self, run):
        self.run_id = run
        self.day = date.fromisoformat(data.report(run)["forecast"]["target_day"])
        self.show_page(3)

    def score(self):
        def scored(r):
            self.show_page(3)
            if r.get("status") == "waiting":
                self.message(
                    "Пока нет измерений за сутки прогноза. Загрузите фактический расход и повторите оценку."
                )
            elif r["all"]["wape"] is None:
                self.message("Суммарный фактический расход равен нулю. WAPE не определена.")

        self.work("Сравнение с фактическим расходом…", lambda: data.evaluate(self.run_id), scored)

    def save(self, name, pattern, content):
        dest, _ = QFileDialog.getSaveFileName(self, "Сохранить файл", name, pattern)
        if not dest:
            return
        try:
            path = Path(dest)
            if path.suffix.lower() != Path(name).suffix:
                path = Path(str(path) + Path(name).suffix)
                if (
                    path.exists()
                    and QMessageBox.question(self, "GridTensor", "Заменить существующий файл?")
                    != QMessageBox.Yes
                ):
                    return
            path.write_bytes(content())
            self.message("Файл сохранён. " + str(path), "ok")
        except Exception as e:
            self.message(str(e), "error")

    def save_report(self, kind):
        r = data.report(self.run_id)["forecast"]
        self.save(
            f"GridTensor_{self.meter}_{r['target_day']}_{self.run_id[:8]}.{kind}",
            f"{kind.upper()} (*.{kind})",
            lambda: data.export(self.run_id, kind),
        )

    def history(self):
        runs = data.history(self.meter)
        if not runs:
            self.empty(
                "Сохранённых прогнозов нет",
                "После расчёта здесь появятся дата, метод и оценка точности для каждого запуска.",
                "Перейти к прогнозу",
                3,
            )
            return
        f, b = card()
        b.addLayout(
            row(
                label("Сохранённые расчёты", 17, NAVY, 600), None, label(f"Всего  {len(runs)}", 13, MUTED)
            )
        )
        rows = [
            [
                fmt(date.fromisoformat(r["target_day"])),
                timestamp(r["created_at"]),
                method(r["method"]),
                number(r["total"]),
                percent(r["wape"], 3),
                str(r["n"] or 0) + "/24",
            ]
            for r in runs
        ]
        self.history_table = t = table(["Дата", "Создан", "Метод", "кВт·ч", "WAPE", "Оценено"], rows, 3)
        for i in [1, 2]:
            t.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents)
        for i, r in enumerate(runs):
            t.item(i, 2).setToolTip("Версия " + (r["model_id"] or "seasonal-v1"))
        t.selectRow(0)
        t.cellDoubleClicked.connect(lambda i, _: self.open_run(runs[i]["id"]))
        b.addWidget(t, 1)
        self.open_btn = button(
            "Открыть прогноз",
            lambda: self.open_run(runs[max(0, t.currentRow())]["id"]),
            "primary",
            "arrow",
        )
        b.addLayout(
            row(
                label("Выберите расчёт для просмотра, оценки и выгрузки.", 13, MUTED), None, self.open_btn
            )
        )
        self.box.addWidget(f, 1)

    def log(self):
        f, b = card()
        b.addWidget(label("Последние 200 операций в текущей базе  ·  UTC+7", 13, MUTED))
        t = table(
            ["Время", "Пользователь", "Действие", "Подробности"],
            [
                [timestamp(r["at_time"]), r["actor"], ACTIONS.get(r["action"], r["action"]), r["detail"]]
                for r in data.audit()
            ],
        )
        for i in [0, 1, 2]:
            t.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents)
        b.addWidget(t, 1)
        self.box.addWidget(f, 1)

    def help(self):
        for title, desc in [
            (
                "Учебный пример",
                "В примере уже загружены 94 дня измерений M01. В разделе «Прогноз» рассчитайте 5 апреля 2026 года. Затем в «Моделях» обучите модель на дату 05.04.2026, примените её и повторите расчёт.",
            ),
            (
                "Проверка прогноза",
                "В «Импорте данных» нажмите «Загрузить факт за 05.04.2026». В «Истории» откройте нужный прогноз и нажмите «Оценить точность». Результат можно выгрузить в CSV или XLSX.",
            ),
            (
                "Свои измерения",
                "Переключитесь на «Мои данные» слева внизу. Выберите M01 или создайте точку кнопкой «+». Скачайте образец в разделе импорта и заполните таблицу. Все даты отображаются по времени Новосибирска. Пропущенные часы не считаются нулями.",
            ),
            (
                "Показатели точности",
                "MAE — средний модуль ошибки, RMSE — корень из средней квадратичной ошибки. Оба показателя даны в кВт·ч. WAPE — сумма абсолютных ошибок в процентах от суммарного расхода. Чем ниже показатель, тем точнее прогноз.",
            ),
            (
                "Хранение данных",
                "Версия 1.0.0 для одного пользователя. База SQLite и модели хранятся на этом компьютере отдельно для каждого режима. Папка данных — "
                + str(self.root),
            ),
        ]:
            f, b = card(17, 7)
            b.addWidget(label(title, 16, NAVY, 600))
            b.addWidget(label(desc, 14, MUTED, 400, True))
            self.box.addWidget(f)
        notices = data.ROOT / "desktop/ThirdPartyNotices.txt"
        if notices.exists():
            self.box.addWidget(
                button(
                    "Сохранить сведения о компонентах",
                    lambda: self.save(notices.name, "TXT (*.txt)", notices.read_bytes),
                    "text",
                ),
                0,
                Qt.AlignLeft,
            )
        self.box.addStretch()
