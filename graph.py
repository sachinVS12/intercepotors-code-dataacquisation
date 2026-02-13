import sys
import struct
import numpy as np
import pyqtgraph as pg
from PyQt5.QtWidgets import QApplication, QScrollArea, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QSpinBox, QCheckBox
from PyQt5.QtCore import QTimer, QMutex, Qt
import paho.mqtt.client as mqtt

# ---------------- CONFIG ----------------
BROKER = "192.168.1.231"
TOPIC = "sarayu/d1/topic1"

SAMPLE_RATE = 4096
SAMPLES = 4096
HEADER_LEN = 100
TOTAL_LEN = 49252

class MQTTScope:
    def __init__(self):
        self.app = QApplication(sys.argv)
        pg.setConfigOption("background", "w")
        pg.setConfigOption("foreground", "k")
        pg.setConfigOptions(antialias=True)

        # Main window
        self.scroll_area = QScrollArea()
        self.scroll_area.setWindowTitle("MQTT 10CH + Tacho Scope")
        self.scroll_area.resize(1600, 900)

        self.central_widget = QWidget()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(self.central_widget)

        self.main_layout = QVBoxLayout()
        self.central_widget.setLayout(self.main_layout)

        # Control panel
        self.control_panel = QWidget()
        control_layout = QHBoxLayout(self.control_panel)
        
        self.auto_scale_check = QCheckBox("Auto Scale Y-Axis")
        self.auto_scale_check.setChecked(True)
        control_layout.addWidget(self.auto_scale_check)
        
        self.y_range_label = QLabel("Y-Range (±):")
        control_layout.addWidget(self.y_range_label)
        
        self.y_range_spin = QSpinBox()
        self.y_range_spin.setRange(1000, 50000)
        self.y_range_spin.setValue(10000)
        control_layout.addWidget(self.y_range_spin)
        
        self.update_btn = QLabel("Last Update: Never")
        control_layout.addWidget(self.update_btn)
        
        control_layout.addStretch()
        self.main_layout.addWidget(self.control_panel)

        # Plot area
        self.plot_widget = QWidget()
        self.vlayout = QVBoxLayout(self.plot_widget)
        self.main_layout.addWidget(self.plot_widget)

        self.plots = []
        self.curves = []
        self.data_min = []
        self.data_max = []

        # 10 analog channels
        for ch in range(10):
            p = pg.PlotWidget()
            p.setLabel("left", f"CH {ch+1}")
            p.showGrid(x=True, y=True, alpha=0.3)
            p.setMinimumHeight(250)
            if ch == 9:  # Last channel
                p.setLabel("bottom", "Time (s)")
            curve = p.plot(pen=pg.mkPen((0, 0, 200), width=2))
            self.vlayout.addWidget(p)
            self.plots.append(p)
            self.curves.append(curve)
            self.data_min.append(0)
            self.data_max.append(65535)

        # Tacho frequency plot
        tacho_freq_plot = pg.PlotWidget()
        tacho_freq_plot.setLabel("left", "Tacho Freq (Hz)")
        tacho_freq_plot.showGrid(x=True, y=True, alpha=0.3)
        tacho_freq_plot.setMinimumHeight(150)
        tacho_freq_curve = tacho_freq_plot.plot(pen=pg.mkPen((200, 0, 0), width=2))
        self.vlayout.addWidget(tacho_freq_plot)
        self.plots.append(tacho_freq_plot)
        self.curves.append(tacho_freq_curve)
        self.data_min.append(0)
        self.data_max.append(50)

        # Tacho trigger plot
        tacho_trig_plot = pg.PlotWidget()
        tacho_trig_plot.setLabel("left", "Tacho Trigger")
        tacho_trig_plot.setLabel("bottom", "Time (s)")
        tacho_trig_plot.showGrid(x=True, y=True, alpha=0.3)
        tacho_trig_plot.setYRange(-0.2, 1.2)
        tacho_trig_plot.setMinimumHeight(150)
        tacho_trig_curve = tacho_trig_plot.plot(pen=pg.mkPen((0, 150, 0), width=2))
        self.vlayout.addWidget(tacho_trig_plot)
        self.plots.append(tacho_trig_plot)
        self.curves.append(tacho_trig_curve)
        self.data_min.append(-0.2)
        self.data_max.append(1.2)

        self.t_axis = np.arange(SAMPLES) / SAMPLE_RATE

        self.latest = None
        self.mutex = QMutex()
        self.update_count = 0

        # MQTT
        self.client = mqtt.Client()
        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message
        self.client.connect(BROKER)
        self.client.loop_start()

        # Update timer
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_plot)
        self.timer.start(30)  # ~33 FPS

        self.scroll_area.show()
        sys.exit(self.app.exec_())

    # MQTT callbacks
    def on_connect(self, client, userdata, flags, rc):
        print(f"MQTT connected with result code {rc}")
        client.subscribe(TOPIC)
        print(f"Subscribed to topic: {TOPIC}")

    def on_message(self, client, userdata, msg):
        if len(msg.payload) != TOTAL_LEN * 2:  # 2 bytes per uint16
            print(f"Invalid payload length: {len(msg.payload)} != {TOTAL_LEN * 2}")
            return

        try:
            # Unpack all data as uint16
            raw = struct.unpack(f"<{TOTAL_LEN}H", msg.payload)
            payload = np.array(raw, dtype=np.uint16)
            
            # Parse header (first 100 values)
            header = payload[:HEADER_LEN]
            print(f"Header: {header[:10]}...")  # Print first 10 header values
            
            idx = HEADER_LEN

            # 6 channels (interleaved)
            six_ch_raw = payload[idx:idx + 6 * SAMPLES]
            six_ch = six_ch_raw.reshape(SAMPLES, 6).astype(np.float32)
            idx += 6 * SAMPLES

            # 4 channels (interleaved)
            four_ch_raw = payload[idx:idx + 4 * SAMPLES]
            four_ch = four_ch_raw.reshape(SAMPLES, 4).astype(np.float32)
            idx += 4 * SAMPLES

            # Tacho frequency (already in Hz, just convert to float)
            tacho_freq = payload[idx:idx + SAMPLES].astype(np.float32)
            idx += SAMPLES

            # Tacho trigger - FIXED: Use uint16 values directly
            tacho_trig_raw = payload[idx:idx + SAMPLES]
            # Convert uint16 (0 or 1) directly to float32 (0.0 or 1.0)
            tacho_trig = tacho_trig_raw.astype(np.float32)

            # Combine analog channels (10 channels total)
            analog = np.zeros((SAMPLES, 10), dtype=np.float32)
            analog[:, :6] = six_ch
            analog[:, 6:] = four_ch

            self.mutex.lock()
            self.latest = (analog, tacho_freq, tacho_trig)
            self.mutex.unlock()
            
            # Print debug info
            print(f"Received: 6ch shape={six_ch.shape}, 4ch shape={four_ch.shape}, "
                  f"tacho_freq shape={tacho_freq.shape}, trigger shape={tacho_trig.shape}")
            print(f"Trigger values: min={tacho_trig.min()}, max={tacho_trig.max()}, "
                  f"sum={tacho_trig.sum()}, unique={np.unique(tacho_trig)}")
            
        except Exception as e:
            print(f"Error processing message: {e}")
            import traceback
            traceback.print_exc()

    def update_plot(self):
        self.mutex.lock()
        data = self.latest
        self.mutex.unlock()
        
        if data is None:
            return

        analog, tacho_freq, tacho_trig = data
        self.update_count += 1
        
        # Update timestamp
        self.update_btn.setText(f"Last Update: {self.update_count}")
        
        # Update analog channels (0-9)
        for ch in range(10):
            channel_data = analog[:, ch]
            self.curves[ch].setData(self.t_axis, channel_data)
            
            # Auto-scale if enabled
            if self.auto_scale_check.isChecked():
                min_val = channel_data.min()
                max_val = channel_data.max()
                margin = (max_val - min_val) * 0.1
                if margin == 0:
                    margin = 1000
                self.plots[ch].setYRange(min_val - margin, max_val + margin)
            else:
                y_range = self.y_range_spin.value()
                center = 32768  # ADC midpoint
                self.plots[ch].setYRange(center - y_range, center + y_range)
        
        # Update tacho frequency (curve 10)
        self.curves[10].setData(self.t_axis, tacho_freq)
        if self.auto_scale_check.isChecked():
            min_freq = tacho_freq.min()
            max_freq = tacho_freq.max()
            margin = (max_freq - min_freq) * 0.1
            if margin == 0:
                margin = 1
            self.plots[10].setYRange(max(0, min_freq - margin), max_freq + margin)
        
        # Update tacho trigger (curve 11) - FIXED
        self.curves[11].setData(self.t_axis, tacho_trig)
        # Keep fixed range for trigger plot
        self.plots[11].setYRange(-0.2, 1.2)
        
        # Debug trigger data
        if self.update_count % 10 == 0:  # Print every 10 updates
            trigger_points = np.where(tacho_trig > 0.5)[0]
            if len(trigger_points) > 0:
                print(f"Trigger points at samples: {trigger_points[:10]}...")  # First 10
                print(f"Trigger times: {trigger_points[:10] / SAMPLE_RATE:.3f}s...")
                print(f"Total triggers: {len(trigger_points)}")

if __name__ == "__main__":
    scope = MQTTScope()