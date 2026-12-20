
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
    QComboBox,
    QProgressBar,
    QMessageBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView,
    QScrollArea
)

from PySide6.QtGui import QColor

from matplotlib.figure import Figure

from matplotlib.backends.backend_qtagg import (
    FigureCanvasQTAgg as FigureCanvas,
    NavigationToolbar2QT as NavigationToolbar
)

import frequency_sweep as fs

from test_worker import FrequencySweepWorker

from test_evaluation import DEFAULT_LIMITS


class FrequencySweepTab(QWidget):

    busy_changed = Signal(bool)

    log_message = Signal(str)


    def __init__(self, instrument_provider):

        super().__init__()

        self.instrument_provider = instrument_provider

        self.worker = None

        self.connected = False

        self.active_config = None

        self.create_interface()

        self.run_button.setEnabled(False)

        self.stop_button.setEnabled(False)


    def double_input(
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
    

    def create_interface(self):

        main_layout = QVBoxLayout(self)

        content_layout = QHBoxLayout()

        # ==========================
        # CONFIGURATION PANEL
        # ==========================

        left_layout = QVBoxLayout()

        scroll = QScrollArea()

        scroll.setWidgetResizable(True)

        scroll.setFixedWidth(310)

        self.config_widget = QWidget()

        config_layout = QVBoxLayout(
            self.config_widget
        )

        sweep_group = QGroupBox(
            "Sweep Configuration"
        )

        form = QFormLayout(sweep_group)

        self.start_frequency = self.double_input(
            10, 1000, 10, 10, 2, " Hz"
        )

        self.stop_frequency = self.double_input(
            10, 1000, 1000, 10, 2, " Hz"
        )

        self.points_input = QSpinBox()

        self.points_input.setRange(3, 100)

        self.points_input.setValue(15)

        self.spacing_input = QComboBox()

        self.spacing_input.addItems([
            "Standard RC Sweep",
            "Logarithmic",
            "Linear"
        ])

        self.spacing_input.setMinimumWidth(100)

        self.amplitude_input = self.double_input(
            0.01, 1.55, 0.5, 0.05, 3, " Vpk"
        )

        self.offset_input = self.double_input(
            0.11, 3.19, 1.5, 0.05, 3, " V"
        )

        form.addRow(
            "Start frequency:", self.start_frequency
        )

        form.addRow(
            "Stop frequency:", self.stop_frequency
        )

        form.addRow(
            "Test points:", self.points_input
        )

        form.addRow(
            "Spacing:", self.spacing_input
        )

        form.addRow(
            "Amplitude:", self.amplitude_input
        )

        form.addRow(
            "DC offset:", self.offset_input
        )

        config_layout.addWidget(sweep_group)

        # ==========================
        # DUT CONFIGURATION
        # ==========================

        dut_group = QGroupBox(
            "RC Circuit Configuration"
        )

        dut_form = QFormLayout(dut_group)

        self.resistance_input = self.double_input(
            100, 1000000, 1000, 100, 2, " Ω"
        )

        self.capacitance_input = self.double_input(
            0.001, 1000, 1, 0.1, 3, " µF"
        )

        self.theoretical_cutoff_label = QLabel("--")

        dut_form.addRow(
            "Resistance:", self.resistance_input
        )

        dut_form.addRow(
            "Capacitance:", self.capacitance_input
        )

        dut_form.addRow(
            "Expected cutoff:",
            self.theoretical_cutoff_label
        )

        config_layout.addWidget(dut_group)

        # ==========================
        # ACCEPTANCE LIMITS
        # ==========================

        limits_group = QGroupBox(
            "Acceptance Limits"
        )

        limits_form = QFormLayout(limits_group)

        self.limit_inputs = {}

        limit_settings = [
            ("gain_error_db", "Gain error", " dB"),
            ("phase_error_deg", "Phase error", "°"),
            ("impedance_error_pct", "Impedance", " %"),
            (
                "impedance_phase_error_deg",
                "Z phase error",
                "°"
            ),
            ("resistance_error_pct", "Resistance", " %"),
            ("reactance_error_pct", "Reactance", " %"),
            ("cutoff_error_pct", "Cutoff error", " %")
        ]

        for key, name, suffix in limit_settings:

            field = self.double_input(
                0.01,
                1000,
                DEFAULT_LIMITS[key],
                0.5,
                2,
                suffix
            )

            self.limit_inputs[key] = field

            limits_form.addRow(
                name + ":", field
            )

        config_layout.addWidget(limits_group)

        config_layout.addStretch()

        scroll.setWidget(self.config_widget)

        left_layout.addWidget(scroll, 1)

        # ==========================
        # TEST CONTROLS
        # ==========================

        self.run_button = QPushButton(
            "Run Frequency Sweep"
        )

        self.stop_button = QPushButton(
            "Stop Sweep"
        )

        self.stop_button.setObjectName(
            "OutputOffButton"
        )

        left_layout.addWidget(self.run_button)

        left_layout.addWidget(self.stop_button)

        content_layout.addLayout(left_layout)

        # ==========================
        # NUMERICAL RESULTS
        # ==========================

        results_layout = QVBoxLayout()

        summary_group = QGroupBox(
            "Frequency Sweep Results"
        )

        summary_layout = QGridLayout(
            summary_group
        )

        self.result_labels = {}

        results = [
            ("FREQ", "Current Frequency"),
            ("GAIN", "Gain"),
            ("PHASE", "Phase"),
            ("Z", "Impedance"),
            ("FC_THEORY", "Theoretical Cutoff"),
            ("FC_MEAS", "Measured Cutoff"),
            ("CAP", "Estimated Capacitance"),
            ("RESULT", "Overall Result")
        ]

        for index, (key, title) in enumerate(results):

            row = index // 4

            column = index % 4

            name = QLabel(title)

            name.setStyleSheet(
                "color: #64748b;"
                "font-size: 12px;"
            )

            value = QLabel("--")

            value.setStyleSheet(
                "font-size: 18px;"
                "font-weight: bold;"
                "color: #0f172a;"
            )

            self.result_labels[key] = value

            summary_layout.addWidget(
                name, row * 2, column
            )

            summary_layout.addWidget(
                value, row * 2 + 1, column
            )

        results_layout.addWidget(summary_group)

        # ==========================
        # RESULT TABS
        # ==========================

        self.result_tabs = QTabWidget()

        # Bode plots

        bode_widget = QWidget()

        bode_layout = QVBoxLayout(bode_widget)

        self.bode_figure = Figure(
            figsize=(10, 6),
            facecolor="white"
        )

        self.bode_canvas = FigureCanvas(
            self.bode_figure
        )

        self.bode_toolbar = NavigationToolbar(
            self.bode_canvas, self
        )

        bode_layout.addWidget(self.bode_toolbar)

        bode_layout.addWidget(self.bode_canvas, 1)

        self.result_tabs.addTab(
            bode_widget, "Bode Plots"
        )

        # Impedance plots

        impedance_widget = QWidget()

        impedance_layout = QVBoxLayout(
            impedance_widget
        )

        self.impedance_figure = Figure(
            figsize=(10, 6),
            facecolor="white"
        )

        self.impedance_canvas = FigureCanvas(
            self.impedance_figure
        )

        self.impedance_toolbar = NavigationToolbar(
            self.impedance_canvas, self
        )

        impedance_layout.addWidget(
            self.impedance_toolbar
        )

        impedance_layout.addWidget(
            self.impedance_canvas, 1
        )

        self.result_tabs.addTab(
            impedance_widget,
            "Impedance"
        )

        # Measurement results table

        self.results_table = QTableWidget(0, 8)

        self.results_table.setHorizontalHeaderLabels([
            "Frequency (Hz)",
            "Gain (dB)",
            "Expected (dB)",
            "Phase (°)",
            "Expected (°)",
            "|Z| (Ω)",
            "Z Error (%)",
            "Result"
        ])

        self.results_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.results_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )

        self.result_tabs.addTab(
            self.results_table,
            "Test Results"
        )

        results_layout.addWidget(
            self.result_tabs, 1
        )

        content_layout.addLayout(
            results_layout, 1
        )

        main_layout.addLayout(
            content_layout, 1
        )

        # ==========================
        # PROGRESS BAR
        # ==========================

        self.progress_bar = QProgressBar()

        self.progress_bar.setRange(0, 100)

        self.progress_bar.setValue(0)

        self.test_status = QLabel("Ready")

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

        self.resistance_input.valueChanged.connect(
            self.update_cutoff_preview
        )

        self.capacitance_input.valueChanged.connect(
            self.update_cutoff_preview
        )

        self.spacing_input.currentTextChanged.connect(
            self.update_spacing_controls
        )

        self.initialize_graphs()

        self.update_cutoff_preview()

        self.update_spacing_controls()

    
    def update_spacing_controls(self, *_):

        standard = (
            self.spacing_input.currentText()
            == "Standard RC Sweep"
        )

        self.start_frequency.setEnabled(
            not standard
        )

        self.stop_frequency.setEnabled(
            not standard
        )

        self.points_input.setEnabled(
            not standard
        )

        if standard:

            self.start_frequency.setValue(10)

            self.stop_frequency.setValue(1000)

            self.points_input.setValue(15)


    def update_cutoff_preview(self, *_):

        resistance = self.resistance_input.value()

        capacitance = (
            self.capacitance_input.value() * 1e-6
        )

        cutoff = 1 / (
            2 * np.pi
            * (resistance + fs.SHUNT_R)
            * capacitance
        )

        self.theoretical_cutoff_label.setText(
            f"{cutoff:.2f} Hz"
        )


    def get_configuration(self):

        start = self.start_frequency.value()

        stop = self.stop_frequency.value()

        points = self.points_input.value()

        amplitude = self.amplitude_input.value()

        offset = self.offset_input.value()

        resistance = self.resistance_input.value()

        capacitance = (
            self.capacitance_input.value() * 1e-6
        )

        spacing = self.spacing_input.currentText()

        if stop <= start:

            raise ValueError(
                "Stop frequency must exceed "
                "start frequency"
            )

        if offset - amplitude < 0.1 - 1e-9:

            raise ValueError(
                "Minimum stimulus voltage "
                "must be at least 0.1 V"
            )

        if offset + amplitude > 3.2 + 1e-9:

            raise ValueError(
                "Maximum stimulus voltage "
                "must not exceed 3.2 V"
            )

        if spacing == "Standard RC Sweep":

            frequencies = [
                10, 20, 30, 50, 75,
                100, 125, 159, 200, 250,
                350, 500, 650, 800, 1000
            ]

        elif spacing == "Logarithmic":

            frequencies = np.geomspace(
                start, stop, points
            ).tolist()

        else:

            frequencies = np.linspace(
                start, stop, points
            ).tolist()

        # Conservative prototype current limit

        maximum_current_ma = (
            (offset + amplitude)
            / (resistance + fs.SHUNT_R)
            * 1000
        )

        if maximum_current_ma > 5:

            raise ValueError(
                "Configuration exceeds the "
                "5 mA prototype current limit"
            )

        config = {
            "RESISTANCE": resistance,
            "CAPACITANCE": capacitance,
            "AMPLITUDE": amplitude,
            "OFFSET": offset,
            "FREQUENCIES": frequencies
        }

        limits = {
            key: field.value()
            for key, field in self.limit_inputs.items()
        }

        return config, limits


    def initialize_graphs(self):

        # Bode plots

        self.bode_figure.clear()

        axes = self.bode_figure.subplots(
            2, 1, sharex=True
        )

        axes[0].set_title(
            "Magnitude Response"
        )

        axes[0].set_ylabel("Gain (dB)")

        axes[1].set_title(
            "Phase Response"
        )

        axes[1].set_ylabel("Phase (°)")

        axes[1].set_xlabel("Frequency (Hz)")

        for ax in axes:

            ax.set_xscale("log")

            ax.set_xlim(10, 1000)

            ax.grid(True, which="both", alpha=0.3)

        self.bode_figure.tight_layout()

        self.bode_canvas.draw_idle()

        # Impedance plots

        self.impedance_figure.clear()

        axes = self.impedance_figure.subplots(2, 2)

        settings = [
            ("Impedance Magnitude", "|Z| (Ω)"),
            ("Impedance Phase", "Phase (°)"),
            ("Resistance", "Resistance (Ω)"),
            ("Reactance", "Reactance (Ω)")
        ]

        for ax, (title, ylabel) in zip(
            axes.flat, settings
        ):

            ax.set_title(title)

            ax.set_ylabel(ylabel)

            ax.set_xlabel("Frequency (Hz)")

            ax.set_xscale("log")

            ax.set_xlim(10, 1000)

            ax.grid(True, which="both", alpha=0.3)

        self.impedance_figure.tight_layout()

        self.impedance_canvas.draw_idle()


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

            config, limits = self.get_configuration()

        except ValueError as error:

            QMessageBox.warning(
                self,
                "Configuration Error",
                str(error)
            )

            return

        self.active_config = config.copy()

        self.progress_bar.setValue(0)

        self.results_table.setRowCount(0)

        self.initialize_graphs()

        for label in self.result_labels.values():

            label.setText("--")

            label.setStyleSheet(
                "font-size: 18px;"
                "font-weight: bold;"
                "color: #0f172a;"
            )

        theoretical_cutoff = 1 / (
            2 * np.pi
            * (config["RESISTANCE"] + fs.SHUNT_R)
            * config["CAPACITANCE"]
        )

        self.result_labels["FC_THEORY"].setText(
            f"{theoretical_cutoff:.2f} Hz"
        )

        self.result_labels["RESULT"].setText(
            "RUNNING"
        )

        self.test_status.setText(
            "Starting frequency sweep..."
        )

        self.worker = FrequencySweepWorker(
            instrument,
            config,
            limits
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

        self.config_widget.setEnabled(False)

        self.run_button.setEnabled(False)

        self.stop_button.setEnabled(True)

        self.busy_changed.emit(True)

        self.worker.start()


    def stop_test(self):

        if self.worker is not None:

            self.worker.requestInterruption()

            self.stop_button.setEnabled(False)

            self.test_status.setText(
                "Stopping frequency sweep..."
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

        frequency = measurement["frequency"]

        gain = measurement["gain_db"]

        phase = measurement["phase"]

        impedance = measurement["impedance"]

        self.result_labels["FREQ"].setText(
            f"{frequency:.2f} Hz"
        )

        self.result_labels["GAIN"].setText(
            f"{gain:.3f} dB"
        )

        self.result_labels["PHASE"].setText(
            f"{phase:.3f}°"
        )

        self.result_labels["Z"].setText(
            f"{abs(impedance):.2f} Ω"
        )

        self.test_status.setText(
            f"Measuring {frequency:.2f} Hz | "
            f"Point {completed}/{total}"
        )

        self.log_message.emit(
            f"Point {completed}/{total}: "
            f"{frequency:.2f} Hz, "
            f"Gain = {gain:.3f} dB, "
            f"Phase = {phase:.3f}°"
        )

    def test_completed(
        self,
        measurements,
        report,
        report_paths
    ):

        # ==========================
        # CUTOFF RESULTS
        # ==========================

        theoretical_cutoff = report[
            "theoretical_cutoff"
        ]

        measured_cutoff = report[
            "measured_cutoff"
        ]

        estimated_capacitance = report[
            "estimated_capacitance"
        ]

        self.result_labels["FC_THEORY"].setText(
            f"{theoretical_cutoff:.2f} Hz"
        )

        if (
            measured_cutoff is not None
            and np.isfinite(measured_cutoff)
        ):

            self.result_labels["FC_MEAS"].setText(
                f"{measured_cutoff:.2f} Hz"
            )

        else:

            self.result_labels["FC_MEAS"].setText(
                "Not detected"
            )

        if (
            estimated_capacitance is not None
            and np.isfinite(estimated_capacitance)
        ):

            self.result_labels["CAP"].setText(
                f"{estimated_capacitance * 1e6:.4f} µF"
            )

        else:

            self.result_labels["CAP"].setText(
                "Unavailable"
            )

        # ==========================
        # PASS / FAIL RESULT
        # ==========================

        result = report["overall_result"]

        colors = {
            "PASS": "#15803d",
            "FAIL": "#dc2626",
            "INVALID": "#d97706"
        }

        color = colors.get(
            result, "#64748b"
        )

        self.result_labels["RESULT"].setText(
            result
        )

        self.result_labels["RESULT"].setStyleSheet(
            f"color: {color};"
            "font-size: 18px;"
            "font-weight: bold;"
        )

        # ==========================
        # GENERATE EMBEDDED GRAPHS
        # ==========================

        original_config = {}

        try:

            for key, value in self.active_config.items():

                original_config[key] = getattr(
                    fs, key
                )

                setattr(fs, key, value)

            fs.plot_bode(
                measurements,
                figure=self.bode_figure
            )

            fs.plot_impedance(
                measurements,
                figure=self.impedance_figure
            )

            self.bode_canvas.draw_idle()

            self.impedance_canvas.draw_idle()

        finally:

            for key, value in original_config.items():

                setattr(fs, key, value)

        # ==========================
        # MEASUREMENT TABLE
        # ==========================

        self.populate_results_table(
            report["measurements"]
        )

        self.progress_bar.setValue(100)

        self.test_status.setText(
            f"Sweep completed | "
            f"{report['passed_points']}/"
            f"{report['total_points']} points passed | "
            f"Overall result: {result}"
        )

        self.log_message.emit(
            f"Frequency sweep result: {result}"
        )

        self.log_message.emit(
            f"Measured cutoff: {measured_cutoff}"
        )

        if report_paths is not None:

            csv_path, excel_path = report_paths

            self.log_message.emit(
                f"CSV saved: {csv_path}"
            )

            self.log_message.emit(
                f"Excel saved: {excel_path}"
            )

    def populate_results_table(self, measurements):

        self.results_table.setRowCount(
            len(measurements)
        )

        for row, measurement in enumerate(measurements):

            values = [
                f'{measurement["frequency"]:.2f}',
                f'{measurement["gain_db"]:.3f}',
                f'{measurement["expected_gain_db"]:.3f}',
                f'{measurement["phase"]:.3f}',
                f'{measurement["expected_phase"]:.3f}',
                f'{measurement["measured_z_mag"]:.2f}',
                f'{measurement["impedance_error_pct"]:.3f}',
                measurement["result"]
            ]

            for column, value in enumerate(values):

                item = QTableWidgetItem(
                    str(value)
                )

                if column == 7:

                    if value == "PASS":

                        item.setBackground(
                            QColor("#dcfce7")
                        )

                        item.setForeground(
                            QColor("#166534")
                        )

                    elif value == "FAIL":

                        item.setBackground(
                            QColor("#fee2e2")
                        )

                        item.setForeground(
                            QColor("#991b1b")
                        )

                    else:

                        item.setBackground(
                            QColor("#fef3c7")
                        )

                        item.setForeground(
                            QColor("#92400e")
                        )

                self.results_table.setItem(
                    row, column, item
                )

    def test_failed(self, message):

        self.test_status.setText(
            f"Sweep failed: {message}"
        )

        self.result_labels["RESULT"].setText(
            "ERROR"
        )

        self.log_message.emit(
            f"Frequency sweep error: {message}"
        )

        QMessageBox.critical(
            self,
            "Frequency Sweep Error",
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

        self.config_widget.setEnabled(True)

        self.update_spacing_controls()

        self.stop_button.setEnabled(False)

        self.run_button.setEnabled(
            self.connected
        )

        self.busy_changed.emit(False)

        if worker is not None:

            worker.deleteLater()
