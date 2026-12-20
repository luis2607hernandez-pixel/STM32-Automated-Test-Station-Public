
import numpy as np

from PySide6.QtCore import Signal

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QDoubleSpinBox,
    QSpinBox,
    QProgressBar,
    QMessageBox
)

from matplotlib.figure import Figure

from matplotlib.backends.backend_qtagg import (
    FigureCanvasQTAgg as FigureCanvas,
    NavigationToolbar2QT as NavigationToolbar
)

import dc_sweep

from test_worker import DCTestWorker


class DCTestTab(QWidget):

    busy_changed = Signal(bool)

    log_message = Signal(str)


    def __init__(self, instrument_provider):

        super().__init__()

        self.instrument_provider = instrument_provider

        self.worker = None

        self.connected = False

        self.create_interface()

        self.run_button.setEnabled(False)

        self.stop_button.setEnabled(False)

    
    def create_double_input(
        self,
        minimum,
        maximum,
        default,
        step,
        decimals=3,
        suffix=""
    ):

        field = QDoubleSpinBox()

        field.setDecimals(decimals)

        field.setRange(minimum, maximum)

        field.setSingleStep(step)

        field.setValue(default)

        field.setSuffix(suffix)

        return field


    def create_integer_input(
        self,
        minimum,
        maximum,
        default
    ):

        field = QSpinBox()

        field.setRange(minimum, maximum)

        field.setValue(default)

        return field
    

    def create_interface(self):

        main_layout = QVBoxLayout(self)

        content_layout = QHBoxLayout()

        # ==========================
        # CONFIGURATION PANEL
        # ==========================

        self.config_group = QGroupBox(
            "DC Test Configuration"
        )

        self.config_group.setFixedWidth(300)

        config_layout = QVBoxLayout(
            self.config_group
        )

        form = QFormLayout()

        self.start_voltage = self.create_double_input(
            0, 3, 0, 0.1, 3, " V"
        )

        self.stop_voltage = self.create_double_input(
            0, 3, 3, 0.1, 3, " V"
        )

        self.voltage_step = self.create_double_input(
            0.01, 1, 0.25, 0.05, 3, " V"
        )

        self.r1_input = self.create_double_input(
            100, 1000000, 1000, 100, 2, " Ω"
        )

        self.r2_input = self.create_double_input(
            100, 1000000, 1000, 100, 2, " Ω"
        )

        self.average_input = self.create_integer_input(
            1, 20, 5
        )

        self.settling_input = self.create_double_input(
            0.1, 10, 0.2, 0.1, 2, " s"
        )

        form.addRow(
            "Start voltage:", self.start_voltage
        )

        form.addRow(
            "Stop voltage:", self.stop_voltage
        )

        form.addRow(
            "Voltage step:", self.voltage_step
        )

        form.addRow(
            "R1:", self.r1_input
        )

        form.addRow(
            "R2:", self.r2_input
        )

        form.addRow(
            "Averages:", self.average_input
        )

        form.addRow(
            "Settling time:", self.settling_input
        )

        config_layout.addLayout(form)

        # ==========================
        # ACCEPTANCE LIMITS
        # ==========================

        limits_group = QGroupBox(
            "Acceptance Limits"
        )

        limits_layout = QFormLayout(
            limits_group
        )

        self.vin_limit = self.create_double_input(
            1, 500, 50, 1, 2, " mV"
        )

        self.vout_limit = self.create_double_input(
            1, 500, 25, 1, 2, " mV"
        )

        self.current_limit = self.create_double_input(
            1, 1000, 50, 1, 2, " µA"
        )

        self.resistance_limit = self.create_double_input(
            0.1, 100, 5, 0.1, 2, " %"
        )

        limits_layout.addRow(
            "VIN error:", self.vin_limit
        )

        limits_layout.addRow(
            "VOUT error:", self.vout_limit
        )

        limits_layout.addRow(
            "Current error:", self.current_limit
        )

        limits_layout.addRow(
            "Resistance:", self.resistance_limit
        )

        config_layout.addWidget(limits_group)

        config_layout.addStretch()

        # ==========================
        # TEST BUTTONS
        # ==========================

        self.run_button = QPushButton(
            "Run DC Test"
        )

        self.stop_button = QPushButton(
            "Stop Test"
        )

        self.stop_button.setObjectName(
            "OutputOffButton"
        )

        config_layout.addWidget(self.run_button)

        config_layout.addWidget(self.stop_button)

        content_layout.addWidget(self.config_group)

        # ==========================
        # MEASUREMENT DISPLAY
        # ==========================

        results_layout = QVBoxLayout()

        measurement_group = QGroupBox(
            "Measurement Results"
        )

        measurement_layout = QGridLayout(
            measurement_group
        )

        self.result_labels = {}

        result_names = [
            ("VIN", "Input Voltage"),
            ("VOUT", "Output Voltage"),
            ("CURRENT", "Current"),
            ("POWER", "Input Power"),
            ("RESISTANCE", "DUT Resistance"),
            ("RESULT", "Overall Result")
        ]

        for index, (key, name) in enumerate(result_names):

            row = index // 3
            column = index % 3

            title = QLabel(name)

            title.setStyleSheet(
                "color: #64748b;"
                "font-size: 12px;"
            )

            value = QLabel("--")

            value.setStyleSheet(
                "font-size: 20px;"
                "font-weight: bold;"
                "color: #0f172a;"
            )

            self.result_labels[key] = value

            measurement_layout.addWidget(
                title, row * 2, column
            )

            measurement_layout.addWidget(
                value, row * 2 + 1, column
            )

        results_layout.addWidget(measurement_group)

        # ==========================
        # MATPLOTLIB CANVAS
        # ==========================

        self.figure = Figure(
            figsize=(10, 6),
            facecolor="white"
        )

        self.canvas = FigureCanvas(
            self.figure
        )

        self.toolbar = NavigationToolbar(
            self.canvas,
            self
        )

        results_layout.addWidget(self.toolbar)

        results_layout.addWidget(self.canvas, 1)

        self.initialize_graphs()

        content_layout.addLayout(results_layout, 1)

        main_layout.addLayout(content_layout, 1)

        # ==========================
        # PROGRESS DISPLAY
        # ==========================

        self.progress_bar = QProgressBar()

        self.progress_bar.setRange(0, 100)

        self.progress_bar.setValue(0)

        self.test_status = QLabel(
            "Ready"
        )

        self.test_status.setWordWrap(True)

        main_layout.addWidget(self.progress_bar)

        main_layout.addWidget(self.test_status)

        # ==========================
        # SIGNAL CONNECTIONS
        # ==========================

        self.run_button.clicked.connect(
            self.start_test
        )

        self.stop_button.clicked.connect(
            self.stop_test
        )

    
    def initialize_graphs(self):

        self.figure.clear()

        axes = self.figure.subplots(2, 2)

        graph_settings = [
            ("I-V Characteristic", "Current (mA)"),
            ("DC Voltage Transfer", "Output Voltage (V)"),
            ("DC Input Power", "Power (mW)"),
            ("Current Error", "Error (µA)")
        ]

        for ax, (title, ylabel) in zip(
            axes.flat,
            graph_settings
        ):

            ax.set_title(title)

            ax.set_xlabel("Input Voltage (V)")

            ax.set_ylabel(ylabel)

            ax.grid(True, alpha=0.3)

        self.figure.tight_layout()

        self.canvas.draw_idle()

    
    def get_configuration(self):

        config = {
            "START_VOLTAGE":
                self.start_voltage.value(),

            "STOP_VOLTAGE":
                self.stop_voltage.value(),

            "VOLTAGE_STEP":
                self.voltage_step.value(),

            "R1":
                self.r1_input.value(),

            "R2":
                self.r2_input.value(),

            "MEASUREMENT_COUNT":
                self.average_input.value(),

            "SETTLING_TIME":
                self.settling_input.value(),

            "VIN_TOLERANCE_V":
                self.vin_limit.value() / 1000,

            "VOUT_TOLERANCE_V":
                self.vout_limit.value() / 1000,

            "CURRENT_TOLERANCE_MA":
                self.current_limit.value() / 1000,

            "RESISTANCE_TOLERANCE_PERCENT":
                self.resistance_limit.value()
        }

        start = config["START_VOLTAGE"]

        stop = config["STOP_VOLTAGE"]

        step = config["VOLTAGE_STEP"]

        if stop <= start:

            raise ValueError(
                "Stop voltage must exceed start voltage"
            )

        intervals = (stop - start) / step

        if not np.isclose(
            intervals,
            round(intervals),
            atol=1e-8,
            rtol=0
        ):

            raise ValueError(
                "Voltage step must divide the sweep "
                "range evenly"
            )

        if stop < 0.25:

            raise ValueError(
                "Sweep must include at least two "
                "voltage points at or above 0.25 V"
            )

        voltages = np.linspace(
            start,
            stop,
            int(round(intervals)) + 1
        )

        if np.sum(voltages >= 0.25 - 1e-9) < 2:

            raise ValueError(
                "Insufficient voltage points for "
                "resistance estimation"
            )

        total_resistance = (
            config["R1"]
            + config["R2"]
            + dc_sweep.SHUNT_R
        )

        expected_current_ma = (
            stop / total_resistance * 1000
        )

        if expected_current_ma > 5:

            raise ValueError(
                "Expected current exceeds the "
                "5 mA prototype development limit"
            )

        return config
    
    def set_connected(self, connected):

        self.connected = connected

        if self.worker is None:

            self.run_button.setEnabled(connected)


    def start_test(self):

        if self.worker is not None:
            return

        instrument = self.instrument_provider()

        if instrument is None:

            QMessageBox.warning(
                self,
                "Instrument Error",
                "Connect the STM32 first."
            )

            return

        try:

            self.active_config = self.get_configuration()

        except ValueError as error:

            QMessageBox.warning(
                self,
                "Configuration Error",
                str(error)
            )

            return

        self.progress_bar.setValue(0)

        self.test_status.setText(
            "Running DC characterization..."
        )

        for label in self.result_labels.values():

            label.setText("--")

        self.initialize_graphs()

        self.worker = DCTestWorker(
            instrument,
            self.active_config
        )

        self.worker.progress.connect(
            self.update_progress
        )

        self.worker.completed.connect(
            self.test_completed
        )

        self.worker.failed.connect(
            self.test_failed
        )

        self.worker.cancelled.connect(
            self.test_cancelled
        )

        self.worker.log_message.connect(
            self.log_message.emit
        )

        self.worker.finished.connect(
            self.worker_finished
        )

        self.run_button.setEnabled(False)

        self.stop_button.setEnabled(True)

        self.busy_changed.emit(True)

        self.worker.start()


    def stop_test(self):

        if self.worker is not None:

            self.worker.requestInterruption()

            self.stop_button.setEnabled(False)

            self.test_status.setText(
                "Stopping test..."
            )

    
    def update_progress(
        self,
        completed,
        total,
        measurement
    ):

        percentage = int(
            completed / total * 100
        )

        self.progress_bar.setValue(
            percentage
        )

        self.test_status.setText(
            f"Measuring point {completed}/{total}"
        )

        self.result_labels["VIN"].setText(
            f'{measurement["VIN (V)"]:.4f} V'
        )

        self.result_labels["VOUT"].setText(
            f'{measurement["VOUT (V)"]:.4f} V'
        )

        self.result_labels["CURRENT"].setText(
            f'{measurement["Current (mA)"]:.4f} mA'
        )

        self.result_labels["POWER"].setText(
            f'{measurement["Input Power (mW)"]:.4f} mW'
        )

        resistance = measurement[
            "DUT Resistance (Ohm)"
        ]

        if np.isfinite(resistance):

            self.result_labels["RESISTANCE"].setText(
                f"{resistance:.2f} Ω"
            )

        else:

            self.result_labels["RESISTANCE"].setText(
                "--"
            )

        self.result_labels["RESULT"].setText(
            "RUNNING"
        )
    
    def test_completed(
        self,
        measurements,
        summary,
        report_paths
    ):

        resistance = summary[
            "Estimated DUT Resistance (Ohm)"
        ]

        result = summary["Overall Result"]

        self.result_labels["RESISTANCE"].setText(
            f"{resistance:.2f} Ω"
        )

        self.result_labels["RESULT"].setText(
            result
        )

        color = (
            "#15803d"
            if result == "PASS"
            else "#dc2626"
        )

        self.result_labels["RESULT"].setStyleSheet(
            f"color: {color};"
            "font-size: 20px;"
            "font-weight: bold;"
        )

        # Apply test configuration while plotting
        original_config = {}

        try:

            for key, value in self.active_config.items():

                original_config[key] = getattr(
                    dc_sweep, key
                )

                setattr(dc_sweep, key, value)

            original_config["R_TOTAL"] = dc_sweep.R_TOTAL

            dc_sweep.R_TOTAL = (
                dc_sweep.R1
                + dc_sweep.R2
                + dc_sweep.SHUNT_R
            )

            dc_sweep.plot_dc_results(
                measurements,
                summary,
                figure=self.figure
            )

            self.canvas.draw_idle()

        finally:

            for key, value in original_config.items():

                setattr(dc_sweep, key, value)

        self.progress_bar.setValue(100)

        self.test_status.setText(
            f"Test completed | "
            f"{summary['Passed Points']}/"
            f"{summary['Total Test Points']} points passed | "
            f"R² = {summary['R Squared']:.6f}"
        )

        csv_path, excel_path = report_paths

        self.log_message.emit(
            f"DC test result: {result}"
        )

        self.log_message.emit(
            f"CSV saved: {csv_path}"
        )

        self.log_message.emit(
            f"Excel saved: {excel_path}"
        )


    def test_failed(self, message):

        self.test_status.setText(
            f"Test failed: {message}"
        )

        self.result_labels["RESULT"].setText(
            "ERROR"
        )

        self.log_message.emit(
            f"DC test error: {message}"
        )

        QMessageBox.critical(
            self,
            "DC Test Error",
            message
        )


    def test_cancelled(self, message):

        self.test_status.setText(message)

        self.result_labels["RESULT"].setText(
            "CANCELLED"
        )

        self.log_message.emit(message)


    def worker_finished(self):

        worker = self.worker

        self.worker = None

        self.stop_button.setEnabled(False)

        self.run_button.setEnabled(
            self.connected
        )

        self.busy_changed.emit(False)

        if worker is not None:

            worker.deleteLater()







