import sys
import numpy as np
import pyqtgraph as pg
import zmq

from PyQt5.QtWidgets import (
    QApplication, QScrollArea, QWidget,
    QVBoxLayout, QHBoxLayout, QLabel,
    QSpinBox, QCheckBox
)
from PyQt5.QtCore import QTimer, QMutex

# ---------------- CONFIG ----------------
ZMQ_ADDRESS = "tcp://127.0.0.1:5555"

SAMPLE_RATE = 4096
SAMPLES = 4096
HEADER_LEN = 100
TOTAL_LEN = 49252


class ZMQScope:
    def __init__(self):
        self.app = QApplication(sys.argv)

        pg.setConfigOption("background", "w")
        pg.setConfigOption("foreground", "k")
        pg.setConfigOptions(antialias=True)

        # ---------------- ZMQ ----------------
        self.context = zmq.Context()
        self.socket = self.context.socket(zmq.SUB)
        self.socket.connect(ZMQ_ADDRESS)
        self.socket.setsockopt_string(zmq.SUBSCRIBE, "")
        print("Connected to ZMQ:", ZMQ_ADDRESS)

        # ---------------- UI ----------------
        self.scroll_area = QScrollArea()
        self.scroll_area.setWindowTitle("ZMQ 10CH + Tacho Scope")
        self.scroll_area.resize(1600, 900)

        self.central_widget = QWidget()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(self.central_widget)

        self.main_layout = QVBoxLayout()
        self.central_widget.setLayout(self.main_layout)

        # -------- Control Panel --------
        self.control_panel = QWidget()
        control_layout = QHBoxLayout(self.control_panel)

        self.auto_scale_check = QCheckBox("Auto Scale Y-Axis")
        self.auto_scale_check.setChecked(True)
        control_layout.addWidget(self.auto_scale_check)

        control_layout.addWidget(QLabel("Y-Range (±):"))

        self.y_range_spin = QSpinBox()
        self.y_range_spin.setRange(1000, 50000)
        self.y_range_spin.setValue(10000)
        control_layout.addWidget(self.y_range_spin)

        self.update_label = QLabel("Last Update: 0")
        control_layout.addWidget(self.update_label)

        control_layout.addStretch()
        self.main_layout.addWidget(self.control_panel)

        # -------- Plots --------
        self.plot_widget = QWidget()
        self.vlayout = QVBoxLayout(self.plot_widget)
        self.main_layout.addWidget(self.plot_widget)

        self.plots = []
        self.curves = []

        # 10 Analog Channels
        for ch in range(10):
            p = pg.PlotWidget()
            p.setLabel("left", f"CH {ch+1}")
            p.showGrid(x=True, y=True, alpha=0.3)
            p.setMinimumHeight(200)
            if ch == 9:
                p.setLabel("bottom", "Time (s)")

            curve = p.plot(pen=pg.mkPen((0, 0, 200), width=2))
            self.vlayout.addWidget(p)

            self.plots.append(p)
            self.curves.append(curve)

        # Tacho Frequency
        tf_plot = pg.PlotWidget()
        tf_plot.setLabel("left", "Tacho Freq (Hz)")
        tf_plot.setMinimumHeight(150)
        tf_curve = tf_plot.plot(pen=pg.mkPen((200, 0, 0), width=2))
        self.vlayout.addWidget(tf_plot)

        self.plots.append(tf_plot)
        self.curves.append(tf_curve)

        # Tacho Trigger
        tt_plot = pg.PlotWidget()
        tt_plot.setLabel("left", "Tacho Trigger")
        tt_plot.setLabel("bottom", "Time (s)")
        tt_plot.setYRange(-0.2, 1.2)
        tt_plot.setMinimumHeight(150)
        tt_curve = tt_plot.plot(pen=pg.mkPen((0, 150, 0), width=2))
        self.vlayout.addWidget(tt_plot)

        self.plots.append(tt_plot)
        self.curves.append(tt_curve)

        self.t_axis = np.arange(SAMPLES) / SAMPLE_RATE

        self.latest = None
        self.mutex = QMutex()
        self.update_count = 0

        # Timers
        self.recv_timer = QTimer()
        self.recv_timer.timeout.connect(self.poll_zmq)
        self.recv_timer.start(5)

        self.plot_timer = QTimer()
        self.plot_timer.timeout.connect(self.update_plot)
        self.plot_timer.start(30)

        self.scroll_area.show()
        sys.exit(self.app.exec_())

    # ---------------- RECEIVE ----------------
    def poll_zmq(self):
        try:
            msg = self.socket.recv(flags=zmq.NOBLOCK)
        except zmq.Again:
            return

        raw = np.frombuffer(msg, dtype=np.uint16)

        if len(raw) != TOTAL_LEN:
            print("Invalid frame size:", len(raw))
            return

        idx = HEADER_LEN

        six_ch = raw[idx:idx + 6*SAMPLES].reshape(SAMPLES, 6).astype(np.float32)
        idx += 6*SAMPLES

        four_ch = raw[idx:idx + 4*SAMPLES].reshape(SAMPLES, 4).astype(np.float32)
        idx += 4*SAMPLES

        tacho_freq = raw[idx:idx + SAMPLES].astype(np.float32)
        idx += SAMPLES

        tacho_trig = raw[idx:idx + SAMPLES].astype(np.float32)

        analog = np.zeros((SAMPLES, 10), dtype=np.float32)
        analog[:, :6] = six_ch
        analog[:, 6:] = four_ch

        self.mutex.lock()
        self.latest = (analog, tacho_freq, tacho_trig)
        self.mutex.unlock()

    # ---------------- PLOT UPDATE ----------------
    def update_plot(self):
        self.mutex.lock()
        data = self.latest
        self.mutex.unlock()

        if data is None:
            return

        analog, tacho_freq, tacho_trig = data
        self.update_count += 1
        self.update_label.setText(f"Last Update: {self.update_count}")

        # Analog channels
        for ch in range(10):
            ch_data = analog[:, ch]
            self.curves[ch].setData(self.t_axis, ch_data)

            if self.auto_scale_check.isChecked():
                min_val = ch_data.min()
                max_val = ch_data.max()
                margin = max(1000, (max_val - min_val) * 0.1)
                self.plots[ch].setYRange(min_val - margin, max_val + margin)
            else:
                y_range = self.y_range_spin.value()
                center = 32768
                self.plots[ch].setYRange(center - y_range, center + y_range)

        # Tacho frequency
        self.curves[10].setData(self.t_axis, tacho_freq)

        # Tacho trigger
        self.curves[11].setData(self.t_axis, tacho_trig)
        self.plots[11].setYRange(-0.2, 1.2)


if __name__ == "__main__":
    ZMQScope()
