
import sys
import serial.tools.list_ports
from dc_tab import DCTestTab
from sweep_tab import FrequencySweepTab
from ac_tab import ACWaveformTab

from datetime import datetime

from PySide6.QtCore import Qt

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QComboBox,
    QTabWidget,
    QTextEdit,
    QMessageBox
)

from instrument_control import STM32Instrument


class AutomatedTestStation(QMainWindow):


    def set_test_busy(self, busy):

        self.test_running = busy

        connected = self.instrument is not None

        self.disconnect_button.setEnabled(
            connected and not busy
        )

        self.status_button.setEnabled(
            connected and not busy
        )

        self.output_on_button.setEnabled(
            connected and not busy
        )

        self.output_off_button.setEnabled(
            connected and not busy
        )

        active_index = self.tabs.currentIndex()

        for index in range(self.tabs.count()):

            self.tabs.setTabEnabled(
                index,
                not busy or index == active_index
            )

        if busy:

            self.output_label.setText(
                "TEST ACTIVE"
            )

            self.statusBar().showMessage(
                "Measurement running"
            )

        else:

            self.refresh_status()

            self.statusBar().showMessage(
                "Ready"
            )






    def __init__(self):

        super().__init__()

        self.instrument = None
        self.test_running = False

        self.setWindowTitle(
            "STM32 Automated Test Station"
        )

        self.resize(1250, 850)

        self.create_interface()
        self.apply_styles()
        self.refresh_ports()
        self.update_connection_controls(False)

        self.log("Application started")

    
    def create_interface(self):

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)

        main_layout.setContentsMargins(18, 18, 18, 18)
        main_layout.setSpacing(12)

        # ==========================
        # APPLICATION HEADER
        # ==========================

        title = QLabel("AUTOMATED TEST STATION")
        title.setObjectName("AppTitle")

        subtitle = QLabel(
            "STM32G474RE | Electrical Measurement Platform"
        )

        subtitle.setObjectName("Subtitle")

        main_layout.addWidget(title)
        main_layout.addWidget(subtitle)

        # ==========================
        # CONNECTION PANEL
        # ==========================

        connection_group = QGroupBox(
            "Instrument Connection"
        )

        connection_layout = QHBoxLayout(
            connection_group
        )

        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(300)

        self.refresh_button = QPushButton(
            "Refresh Ports"
        )

        self.connect_button = QPushButton(
            "Connect"
        )

        self.disconnect_button = QPushButton(
            "Disconnect"
        )

        self.connection_label = QLabel(
            "DISCONNECTED"
        )

        connection_layout.addWidget(QLabel("COM Port:"))
        connection_layout.addWidget(self.port_combo)
        connection_layout.addWidget(self.refresh_button)
        connection_layout.addWidget(self.connect_button)
        connection_layout.addWidget(self.disconnect_button)
        connection_layout.addStretch()
        connection_layout.addWidget(self.connection_label)

        main_layout.addWidget(connection_group)

        # ==========================
        # INSTRUMENT INFORMATION
        # ==========================

        info_group = QGroupBox(
            "Instrument Information"
        )

        info_layout = QGridLayout(info_group)

        self.id_label = QLabel("--")
        self.mode_label = QLabel("--")
        self.output_label = QLabel("--")
        self.status_label = QLabel("--")

        self.status_label.setWordWrap(True)

        self.status_button = QPushButton(
            "Refresh Status"
        )

        self.output_on_button = QPushButton(
            "Output ON"
        )

        self.output_off_button = QPushButton(
            "Output OFF"
        )

        self.output_off_button.setObjectName(
            "OutputOffButton"
        )

        info_layout.addWidget(
            QLabel("Identification:"), 0, 0
        )

        info_layout.addWidget(
            self.id_label, 0, 1, 1, 3
        )

        info_layout.addWidget(
            QLabel("Operating Mode:"), 1, 0
        )

        info_layout.addWidget(
            self.mode_label, 1, 1
        )

        info_layout.addWidget(
            QLabel("Output State:"), 1, 2
        )

        info_layout.addWidget(
            self.output_label, 1, 3
        )

        info_layout.addWidget(
            QLabel("Configuration:"), 2, 0
        )

        info_layout.addWidget(
            self.status_label, 2, 1, 1, 3
        )

        info_layout.addWidget(
            self.status_button, 3, 1
        )

        info_layout.addWidget(
            self.output_on_button, 3, 2
        )

        info_layout.addWidget(
            self.output_off_button, 3, 3
        )

        main_layout.addWidget(info_group)

        # ==========================
        # MEASUREMENT TABS
        # ==========================

        self.tabs = QTabWidget()

        self.dc_tab = DCTestTab(
            lambda: self.instrument
        )

        self.dc_tab.log_message.connect(
            self.log
        )

        self.dc_tab.busy_changed.connect(
            self.set_test_busy
        )

        self.tabs.addTab(
            self.dc_tab,
            "DC Test"
        )

        self.ac_tab = ACWaveformTab(
            lambda: self.instrument
        )

        self.ac_tab.log_message.connect(
            self.log
        )

        self.ac_tab.busy_changed.connect(
            self.set_test_busy
        )

        self.tabs.addTab(
            self.ac_tab,
            "AC Waveform"
        )

        self.sweep_tab = FrequencySweepTab(
            lambda: self.instrument
        )

        self.sweep_tab.log_message.connect(
            self.log
        )

        self.sweep_tab.busy_changed.connect(
            self.set_test_busy
        )

        self.tabs.addTab(
            self.sweep_tab,
            "Frequency Sweep"
        )



        main_layout.addWidget(self.tabs, 1)

        # ==========================
        # COMMUNICATION LOG
        # ==========================

        log_group = QGroupBox(
            "Communication Log"
        )

        log_layout = QVBoxLayout(log_group)

        self.log_window = QTextEdit()

        self.log_window.setReadOnly(True)
        self.log_window.setMaximumHeight(150)

        log_layout.addWidget(self.log_window)

        self.clear_log_button = QPushButton(
            "Clear Log"
        )

        log_layout.addWidget(
            self.clear_log_button,
            alignment=Qt.AlignmentFlag.AlignRight
        )

        main_layout.addWidget(log_group)

        self.statusBar().showMessage("Ready")

        # ==========================
        # BUTTON SIGNALS
        # ==========================

        self.refresh_button.clicked.connect(
            self.refresh_ports
        )

        self.connect_button.clicked.connect(
            self.connect_instrument
        )

        self.disconnect_button.clicked.connect(
            self.disconnect_instrument
        )

        self.status_button.clicked.connect(
            self.refresh_status
        )

        self.output_on_button.clicked.connect(
            self.enable_output
        )

        self.output_off_button.clicked.connect(
            self.disable_output
        )

        self.clear_log_button.clicked.connect(
            self.log_window.clear
        )

    
    def create_placeholder(self, title):

        widget = QWidget()

        layout = QVBoxLayout(widget)

        label = QLabel(title)

        label.setObjectName("PlaceholderTitle")

        label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        description = QLabel(
            "Measurement interface under development"
        )

        description.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )

        layout.addStretch()
        layout.addWidget(label)
        layout.addWidget(description)
        layout.addStretch()

        return widget


    def log(self, message):

        timestamp = datetime.now().strftime(
            "%H:%M:%S"
        )

        self.log_window.append(
            f"[{timestamp}] {message}"
        )

    
    def refresh_ports(self):

        previous_port = self.port_combo.currentData()

        self.port_combo.clear()

        ports = list(
            serial.tools.list_ports.comports()
        )

        for port in ports:

            display_name = (
                f"{port.device} - {port.description}"
            )

            self.port_combo.addItem(
                display_name,
                port.device
            )

        if previous_port:

            index = self.port_combo.findData(
                previous_port
            )

            if index >= 0:
                self.port_combo.setCurrentIndex(index)

        if not ports:

            self.log("No serial ports detected")

        else:

            self.log(
                f"Detected {len(ports)} serial port(s)"
            )

        self.connect_button.setEnabled(
            bool(ports) and self.instrument is None
        )

    
    def connect_instrument(self):

        if self.instrument is not None:
            return

        port = self.port_combo.currentData()

        if not port:

            QMessageBox.warning(
                self,
                "Connection Error",
                "Please select a COM port."
            )

            return

        candidate = None

        try:

            self.log(f"Connecting to {port}...")

            candidate = STM32Instrument(port)

            candidate.ping()

            identification = candidate.identify()

            if not identification.startswith(
                "STM32,Automated Test Station,"
            ):
                raise RuntimeError(
                    "Unexpected instrument identification"
                )

            candidate.output_off()

            self.instrument = candidate

            self.id_label.setText(identification)

            self.update_connection_controls(True)

            self.refresh_status()

            self.log(
                "Instrument connected successfully"
            )

            self.log("Instrument output disabled")

            self.statusBar().showMessage(
                f"Connected to {port}"
            )

        except Exception as error:

            if candidate is not None:

                try:
                    candidate.close()
                except Exception:
                    pass

            self.instrument = None

            self.update_connection_controls(False)

            self.id_label.setText("--")

            self.log(f"Connection error: {error}")

            QMessageBox.critical(
                self,
                "Connection Error",
                str(error)
            )


    def disconnect_instrument(self):

        if self.instrument is None:
            return

        try:

            self.instrument.output_off()

            self.log("Instrument output disabled")

        except Exception as error:

            self.log(
                f"WARNING: Output shutdown failed: {error}"
            )

        finally:

            try:
                self.instrument.close()

            except Exception as error:
                self.log(f"Close error: {error}")

            self.instrument = None

        self.update_connection_controls(False)

        self.id_label.setText("--")
        self.mode_label.setText("--")
        self.output_label.setText("--")
        self.status_label.setText("--")

        self.log("Instrument disconnected")

        self.statusBar().showMessage("Disconnected")


    def update_connection_controls(self, connected):

        self.connect_button.setEnabled(
            not connected and self.port_combo.count() > 0
        )

        self.disconnect_button.setEnabled(connected)

        self.port_combo.setEnabled(not connected)
        self.refresh_button.setEnabled(not connected)

        self.status_button.setEnabled(connected)

        self.output_on_button.setEnabled(connected)
        self.output_off_button.setEnabled(connected)

        if connected:

            self.connection_label.setText(
                "CONNECTED"
            )

            self.connection_label.setStyleSheet(
                "color: #4ade80; font-weight: bold;"
            )

        else:

            self.connection_label.setText(
                "DISCONNECTED"
            )

            self.connection_label.setStyleSheet(
                "color: #f87171; font-weight: bold;"
            )
        self.dc_tab.set_connected(connected)
        self.ac_tab.set_connected(connected)
        self.sweep_tab.set_connected(connected)

    
    def refresh_status(self):

        if self.instrument is None:
            return

        try:

            mode = self.instrument.get_mode()

            output = self.instrument.get_output_state()

            status = self.instrument.get_status()

            self.mode_label.setText(mode)

            self.output_label.setText(output)

            self.status_label.setText(status)

            if output == "ON":

                self.output_label.setStyleSheet(
                    "color: #4ade80; font-weight: bold;"
                )

            else:

                self.output_label.setStyleSheet(
                    "color: #f87171; font-weight: bold;"
                )

            self.log(f"Status: {status}")

        except Exception as error:

            self.mode_label.setText("UNKNOWN")
            self.output_label.setText("UNKNOWN")
            self.status_label.setText("Unavailable")

            self.log(f"Status error: {error}")


    def enable_output(self):

        if self.instrument is None:
            return

        try:

            self.instrument.output_on()

            self.log("Output enabled")

            self.refresh_status()

        except Exception as error:

            self.output_label.setText("UNKNOWN")

            self.log(f"Output error: {error}")


    def disable_output(self):

        if self.instrument is None:
            return

        try:

            self.instrument.output_off()

            self.log("Output disabled")

            self.refresh_status()

        except Exception as error:

            self.output_label.setText("UNKNOWN")

            self.log(f"Output error: {error}")



    def closeEvent(self, event):

        if self.test_running:

            QMessageBox.warning(
                self,
                "Test Running",
                "Stop the active test and wait "
                "for it to finish before closing."
            )

            event.ignore()

            return

        self.disconnect_instrument()

        event.accept()


    
    
    def apply_styles(self):

        self.setStyleSheet("""

            QMainWindow, QWidget {
                background-color: #ffffff;
                color: #1e293b;
                font-family: Segoe UI;
                font-size: 13px;
            }
                           
            QLabel {
                background-color: transparent;
            }

            QTableWidget {
                background-color: #ffffff;
                alternate-background-color: #f8fafc;
                gridline-color: #e2e8f0;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                color: #1e293b;
            }

            QHeaderView::section {
                background-color: #f1f5f9;
                color: #334155;
                padding: 6px;
                border: none;
                border-bottom: 1px solid #cbd5e1;
                font-weight: bold;
            }

            QLabel#AppTitle {
                font-size: 26px;
                font-weight: bold;
                color: #0f172a;
            }

            QLabel#Subtitle {
                color: #64748b;
                font-size: 13px;
            }

            QLabel#PlaceholderTitle {
                font-size: 24px;
                font-weight: bold;
                color: #2563eb;
            }

            QGroupBox {
                background-color: #f8fafc;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                margin-top: 14px;
                padding: 12px;
                font-weight: bold;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 5px;
            }

            QPushButton {
                background-color: #2563eb;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 9px 16px;
                font-weight: bold;
            }

            QPushButton:hover {
                background-color: #1d4ed8;
            }

            QPushButton:pressed {
                background-color: #1e40af;
            }

            QPushButton:disabled {
                background-color: #e2e8f0;
                color: #94a3b8;
            }

            QPushButton#OutputOffButton {
                background-color: #dc2626;
            }

            QPushButton#OutputOffButton:hover {
                background-color: #b91c1c;
            }

            QPushButton#OutputOffButton:disabled {
                background-color: #e2e8f0;
                color: #94a3b8;
            }

            QComboBox, QDoubleSpinBox, QSpinBox, QLineEdit {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                padding: 7px;
                color: #1e293b;
            }

            QComboBox {
                min-width: 100px;
            }

            QComboBox QAbstractItemView {
                background-color: #ffffff;
                selection-background-color: #dbeafe;
                color: #1e293b;
            }

            QTabWidget::pane {
                border: 1px solid #cbd5e1;
                border-radius: 5px;
            }

            QTabBar::tab {
                background-color: #f1f5f9;
                color: #475569;
                padding: 12px 20px;
                margin-right: 3px;
            }

            QTabBar::tab:selected {
                background-color: #2563eb;
                color: white;
            }

            QTabBar::tab:!selected:hover {
                background-color: #dbeafe;
            }

            QTextEdit {
                background-color: #f8fafc;
                color: #334155;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                font-family: Consolas;
                font-size: 12px;
            }

            QProgressBar {
                background-color: #e2e8f0;
                border: none;
                border-radius: 5px;
                text-align: center;
                min-height: 20px;
            }

            QProgressBar::chunk {
                background-color: #60a5fa;
                border-radius: 5px;
            }

            QStatusBar {
                background-color: #f1f5f9;
                color: #475569;
            }

        """)







