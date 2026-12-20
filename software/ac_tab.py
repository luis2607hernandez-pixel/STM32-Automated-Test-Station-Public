
import numpy as np
import pandas as pd

from datetime import datetime
from pathlib import Path
from uuid import uuid4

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
    QProgressBar,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QAbstractItemView
)

from matplotlib.figure import Figure

from matplotlib.backends.backend_qtagg import (
    FigureCanvasQTAgg as FigureCanvas,
    NavigationToolbar2QT as NavigationToolbar
)

from test_worker import ACCaptureWorker


class ACWaveformTab(QWidget):

    busy_changed = Signal(bool)

    log_message = Signal(str)


    def __init__(self, instrument_provider):

        super().__init__()

        self.instrument_provider = instrument_provider

        self.worker = None

        self.connected = False

        self.capture_data = None

        self.capture_results = None

        self.capture_config = None

        self.create_interface()

        self.capture_button.setEnabled(False)

        self.stop_button.setEnabled(False)

        self.export_button.setEnabled(False)
    
    def create_double_input(
        self,
        minimum,
        maximum,
        default,
        step,
        decimals,
        suffix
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
        # STIMULUS CONFIGURATION
        # ==========================

        self.config_group = QGroupBox(
            "AC Stimulus Configuration"
        )

        self.config_group.setFixedWidth(300)

        config_layout = QVBoxLayout(
            self.config_group
        )

        form = QFormLayout()

        self.frequency_input = self.create_double_input(
            10, 1000, 500, 10, 2, " Hz"
        )

        self.amplitude_input = self.create_double_input(
            0.01, 1.55, 0.5, 0.05, 3, " Vpk"
        )

        self.offset_input = self.create_double_input(
            0.11, 3.19, 1.5, 0.05, 3, " V"
        )

        self.sample_rate_label = QLabel(
            "50.000 kS/s"
        )

        self.voltage_range_label = QLabel(
            "1.000 V to 2.000 V"
        )

        form.addRow(
            "Frequency:", self.frequency_input
        )

        form.addRow(
            "Amplitude:", self.amplitude_input
        )

        form.addRow(
            "DC offset:", self.offset_input
        )

        form.addRow(
            "Sample rate:", self.sample_rate_label
        )

        form.addRow(
            "Voltage range:", self.voltage_range_label
        )

        form.addRow(
            "Capture cycles:", QLabel("10")
        )

        form.addRow(
            "Samples/channel:", QLabel("1000")
        )

        config_layout.addLayout(form)

        # ==========================
        # TRANSFER FUNCTION
        # ==========================

        transfer_group = QGroupBox(
            "Transfer Function"
        )

        transfer_layout = QFormLayout(
            transfer_group
        )

        self.gain_label = QLabel("--")

        self.gain_db_label = QLabel("--")

        self.phase_label = QLabel("--")

        transfer_layout.addRow(
            "Gain (V/V):", self.gain_label
        )

        transfer_layout.addRow(
            "Gain (dB):", self.gain_db_label
        )

        transfer_layout.addRow(
            "Phase:", self.phase_label
        )

        config_layout.addWidget(transfer_group)

        # ==========================
        # IMPEDANCE MEASUREMENTS
        # ==========================

        impedance_group = QGroupBox(
            "Input Impedance"
        )

        impedance_layout = QFormLayout(
            impedance_group
        )

        self.impedance_label = QLabel("--")

        self.resistance_label = QLabel("--")

        self.reactance_label = QLabel("--")

        self.impedance_phase_label = QLabel("--")

        self.power_factor_label = QLabel("--")

        impedance_layout.addRow(
            "Magnitude:", self.impedance_label
        )

        impedance_layout.addRow(
            "Resistance:", self.resistance_label
        )

        impedance_layout.addRow(
            "Reactance:", self.reactance_label
        )

        impedance_layout.addRow(
            "Phase:", self.impedance_phase_label
        )

        impedance_layout.addRow(
            "Displacement PF:", self.power_factor_label
        )

        config_layout.addWidget(impedance_group)

        config_layout.addStretch()

        # ==========================
        # CAPTURE CONTROLS
        # ==========================

        self.capture_button = QPushButton(
            "Capture Waveform"
        )

        self.stop_button = QPushButton(
            "Cancel Capture"
        )

        self.stop_button.setObjectName(
            "OutputOffButton"
        )

        self.export_button = QPushButton(
            "Export Capture"
        )

        config_layout.addWidget(self.capture_button)

        config_layout.addWidget(self.stop_button)

        config_layout.addWidget(self.export_button)

        content_layout.addWidget(self.config_group)

        # ==========================
        # MEASUREMENT TABLE
        # ==========================

        results_layout = QVBoxLayout()

        measurement_group = QGroupBox(
            "Waveform Measurements"
        )

        measurement_layout = QVBoxLayout(
            measurement_group
        )

        self.measured_frequency_label = QLabel(
            "Measured frequency: --"
        )

        measurement_layout.addWidget(
            self.measured_frequency_label
        )

        self.measurement_table = QTableWidget(3, 5)

        self.measurement_table.setHorizontalHeaderLabels(
            [
                "Channel",
                "DC Offset",
                "Peak-to-Peak",
                "AC RMS",
                "Total RMS"
            ]
        )

        self.measurement_table.verticalHeader().setVisible(
            False
        )

        self.measurement_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )

        self.measurement_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )

        self.measurement_table.setMaximumHeight(145)

        for row, channel in enumerate(
            ["VIN (V)", "VOUT (V)", "Current (mA)"]
        ):

            self.measurement_table.setItem(
                row, 0, QTableWidgetItem(channel)
            )

            for column in range(1, 5):

                self.measurement_table.setItem(
                    row, column, QTableWidgetItem("--")
                )

        measurement_layout.addWidget(
            self.measurement_table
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
            self.canvas, self
        )

        results_layout.addWidget(self.toolbar)

        results_layout.addWidget(self.canvas, 1)

        self.initialize_graphs()

        content_layout.addLayout(
            results_layout, 1
        )

        main_layout.addLayout(content_layout, 1)

        # ==========================
        # CAPTURE STATUS
        # ==========================

        self.progress_bar = QProgressBar()

        self.progress_bar.setRange(0, 100)

        self.progress_bar.setValue(0)

        self.capture_status = QLabel("Ready")

        self.capture_status.setWordWrap(True)

        main_layout.addWidget(self.progress_bar)

        main_layout.addWidget(self.capture_status)

        # ==========================
        # SIGNAL CONNECTIONS
        # ==========================

        self.capture_button.clicked.connect(
            self.start_capture
        )

        self.stop_button.clicked.connect(
            self.stop_capture
        )

        self.export_button.clicked.connect(
            self.export_capture
        )

        self.frequency_input.valueChanged.connect(
            self.update_stimulus_preview
        )

        self.amplitude_input.valueChanged.connect(
            self.update_stimulus_preview
        )

        self.offset_input.valueChanged.connect(
            self.update_stimulus_preview
        )

        self.update_stimulus_preview()

    def update_stimulus_preview(self):

        frequency = self.frequency_input.value()

        amplitude = self.amplitude_input.value()

        offset = self.offset_input.value()

        minimum = offset - amplitude

        maximum = offset + amplitude

        self.sample_rate_label.setText(
            f"{frequency * 100 / 1000:.3f} kS/s"
        )

        self.voltage_range_label.setText(
            f"{minimum:.3f} V to {maximum:.3f} V"
        )

        valid = (
            minimum >= 0.1 - 1e-9
            and maximum <= 3.2 + 1e-9
        )

        color = (
            "#15803d"
            if valid
            else "#dc2626"
        )

        self.voltage_range_label.setStyleSheet(
            f"color: {color};"
        )


    def get_configuration(self):

        frequency = self.frequency_input.value()

        amplitude = self.amplitude_input.value()

        offset = self.offset_input.value()

        minimum = offset - amplitude

        maximum = offset + amplitude

        if minimum < 0.1 - 1e-9:

            raise ValueError(
                "Minimum waveform voltage "
                "must be at least 0.1 V"
            )

        if maximum > 3.2 + 1e-9:

            raise ValueError(
                "Maximum waveform voltage "
                "must not exceed 3.2 V"
            )

        return {
            "frequency": frequency,
            "amplitude": amplitude,
            "offset": offset
        }


    def initialize_graphs(self):

        self.figure.clear()

        axes = self.figure.subplots(
            3, 1, sharex=True
        )

        settings = [
            ("Voltage Waveforms", "Voltage (V)"),
            ("Current Sense Amplifier", "VSENSE (V)"),
            ("Current Waveform", "Current (mA)")
        ]

        for ax, (title, ylabel) in zip(
            axes, settings
        ):

            ax.set_title(title)

            ax.set_ylabel(ylabel)

            ax.grid(True, alpha=0.3)

        axes[-1].set_xlabel("Time (ms)")

        self.figure.tight_layout()

        self.canvas.draw_idle()


    def plot_waveforms(self, data):

        time_ms = data[:, 0] / 1000

        vin = data[:, 1]

        vout = data[:, 2]

        vsense = data[:, 3]

        current_ma = data[:, 4]

        self.figure.clear()

        axes = self.figure.subplots(
            3, 1, sharex=True
        )

        # Input and output voltages

        axes[0].plot(
            time_ms, vin,
            label="VIN",
            color="#2563eb"
        )

        axes[0].plot(
            time_ms, vout,
            label="VOUT",
            color="#ea580c"
        )

        axes[0].set_title(
            "Voltage Waveforms"
        )

        axes[0].set_ylabel("Voltage (V)")

        axes[0].legend(loc="upper right")

        # Current amplifier output

        axes[1].plot(
            time_ms, vsense,
            color="#7c3aed",
            label="VSENSE"
        )

        axes[1].set_title(
            "Current Sense Amplifier"
        )

        axes[1].set_ylabel("VSENSE (V)")

        axes[1].legend(loc="upper right")

        # Calculated current

        axes[2].plot(
            time_ms, current_ma,
            color="#15803d",
            label="Current"
        )

        axes[2].set_title(
            "Current Waveform"
        )

        axes[2].set_ylabel("Current (mA)")

        axes[2].set_xlabel("Time (ms)")

        axes[2].legend(loc="upper right")

        for ax in axes:

            ax.grid(True, alpha=0.3)

            ax.set_xlim(
                time_ms[0],
                time_ms[-1]
            )

        self.figure.tight_layout()

        self.canvas.draw_idle()

    def set_connected(self, connected):

        self.connected = connected

        if self.worker is None:

            self.capture_button.setEnabled(
                connected
            )


    def start_capture(self):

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

            config = self.get_configuration()

        except ValueError as error:

            QMessageBox.warning(
                self,
                "Configuration Error",
                str(error)
            )

            return

        self.capture_config = config.copy()

        self.capture_data = None

        self.capture_results = None

        self.export_button.setEnabled(False)

        self.config_group.setEnabled(True)

        self.frequency_input.setEnabled(False)

        self.amplitude_input.setEnabled(False)

        self.offset_input.setEnabled(False)

        self.clear_results()

        self.initialize_graphs()

        self.progress_bar.setRange(0, 0)

        self.capture_status.setText(
            "Acquiring waveform..."
        )

        self.worker = ACCaptureWorker(
            instrument,
            config
        )

        self.worker.completed.connect(
            self.capture_completed
        )

        self.worker.failed.connect(
            self.capture_failed
        )

        self.worker.cancelled.connect(
            self.capture_cancelled
        )

        self.worker.log_message.connect(
            self.log_message.emit
        )

        self.worker.finished.connect(
            self.worker_finished
        )

        self.capture_button.setEnabled(False)

        self.stop_button.setEnabled(True)

        self.busy_changed.emit(True)

        self.worker.start()


    def stop_capture(self):

        if self.worker is not None:

            self.worker.requestInterruption()

            self.stop_button.setEnabled(False)

            self.capture_status.setText(
                "Cancelling capture..."
            )

    def clear_results(self):

        self.measured_frequency_label.setText(
            "Measured frequency: --"
        )

        for row in range(3):

            for column in range(1, 5):

                self.measurement_table.setItem(
                    row,
                    column,
                    QTableWidgetItem("--")
                )

        labels = [
            self.gain_label,
            self.gain_db_label,
            self.phase_label,
            self.impedance_label,
            self.resistance_label,
            self.reactance_label,
            self.impedance_phase_label,
            self.power_factor_label
        ]

        for label in labels:

            label.setText("--")

    def capture_completed(self, data, results):

        self.capture_data = data

        self.capture_results = results

        frequency = results["frequency"]

        self.measured_frequency_label.setText(
            f"Measured frequency: {frequency:.3f} Hz"
        )

        # ==========================
        # WAVEFORM PARAMETERS
        # ==========================

        channels = [
            (results["vin"], 1),
            (results["vout"], 1),
            (results["current"], 1000)
        ]

        parameters = [
            "dc_offset",
            "peak_to_peak",
            "rms_ac",
            "rms_total"
        ]

        for row, (channel, scale) in enumerate(
            channels
        ):

            for column, parameter in enumerate(
                parameters, start=1
            ):

                value = channel[parameter] * scale

                self.measurement_table.setItem(
                    row,
                    column,
                    QTableWidgetItem(
                        f"{value:.4f}"
                    )
                )

        # ==========================
        # TRANSFER FUNCTION
        # ==========================

        self.gain_label.setText(
            f'{results["gain"]:.5f}'
        )

        self.gain_db_label.setText(
            f'{results["gain_db"]:.3f} dB'
        )

        self.phase_label.setText(
            f'{results["phase"]:.3f}°'
        )

        # ==========================
        # IMPEDANCE
        # ==========================

        impedance = results["impedance"]

        if np.isfinite(impedance):

            self.impedance_label.setText(
                f"{abs(impedance):.2f} Ω"
            )

            self.resistance_label.setText(
                f"{impedance.real:.2f} Ω"
            )

            self.reactance_label.setText(
                f"{impedance.imag:+.2f} Ω"
            )

            self.impedance_phase_label.setText(
                f"{np.angle(impedance, deg=True):.3f}°"
            )

            self.power_factor_label.setText(
                f'{results["power_factor"]:.5f}'
            )

        else:

            self.impedance_label.setText(
                "Unavailable"
            )

        # ==========================
        # WAVEFORM GRAPHS
        # ==========================

        self.plot_waveforms(data)

        self.progress_bar.setRange(0, 100)

        self.progress_bar.setValue(100)

        self.capture_status.setText(
            f"Capture completed | "
            f"{len(data)} samples/channel | "
            f"Frequency: {frequency:.3f} Hz"
        )

        self.export_button.setEnabled(True)

        self.log_message.emit(
            f"AC capture completed: "
            f"{frequency:.3f} Hz"
        )

    def capture_failed(self, message):

        self.progress_bar.setRange(0, 100)

        self.progress_bar.setValue(0)

        self.capture_status.setText(
            f"Capture failed: {message}"
        )

        self.log_message.emit(
            f"AC capture error: {message}"
        )

        QMessageBox.critical(
            self,
            "AC Capture Error",
            message
        )


    def capture_cancelled(self, message):

        self.progress_bar.setRange(0, 100)

        self.progress_bar.setValue(0)

        self.capture_status.setText(message)

        self.log_message.emit(message)


    def worker_finished(self):

        worker = self.worker

        self.worker = None

        self.stop_button.setEnabled(False)

        self.capture_button.setEnabled(
            self.connected
        )

        self.frequency_input.setEnabled(True)

        self.amplitude_input.setEnabled(True)

        self.offset_input.setEnabled(True)

        self.busy_changed.emit(False)

        if worker is not None:

            worker.deleteLater()

    def export_capture(self):

        if self.capture_data is None:
            return

        if self.capture_results is None:
            return

        try:

            data = self.capture_data

            results = self.capture_results

            config = self.capture_config

            folder = (
                Path(__file__).resolve().parent
                / "Reports"
                / "AC_Captures"
            )

            folder.mkdir(
                parents=True,
                exist_ok=True
            )

            timestamp = datetime.now().strftime(
                "%Y%m%d_%H%M%S_%f"
            )

            run_id = uuid4().hex[:8]

            filename = (
                f"AC_Capture_{timestamp}_{run_id}"
            )

            csv_path = folder / f"{filename}.csv"

            excel_path = folder / f"{filename}.xlsx"

            # ==========================
            # WAVEFORM DATA
            # ==========================

            waveform_df = pd.DataFrame(
                data,
                columns=[
                    "Time (us)",
                    "VIN (V)",
                    "VOUT (V)",
                    "VSENSE (V)",
                    "Current (mA)"
                ]
            )

            # ==========================
            # SUMMARY
            # ==========================

            impedance = results["impedance"]

            summary = {
                "Frequency (Hz)":
                    results["frequency"],

                "Gain (V/V)":
                    results["gain"],

                "Gain (dB)":
                    results["gain_db"],

                "Phase (deg)":
                    results["phase"],

                "Impedance Magnitude (Ohm)":
                    abs(impedance),

                "Resistance (Ohm)":
                    impedance.real,

                "Reactance (Ohm)":
                    impedance.imag,

                "Impedance Phase (deg)":
                    np.angle(impedance, deg=True),

                "Displacement Power Factor":
                    results["power_factor"],

                "Samples per Channel":
                    len(data),

                "Sample Rate from Timestamps (Hz)":
                    1e6 / np.mean(np.diff(data[:, 0]))
            }

            summary_df = pd.DataFrame(
                list(summary.items()),
                columns=["Parameter", "Value"]
            )

            # ==========================
            # CHANNEL MEASUREMENTS
            # ==========================

            measurement_rows = []

            channels = [
                ("VIN", results["vin"], 1, "V"),
                ("VOUT", results["vout"], 1, "V"),
                (
                    "Current",
                    results["current"],
                    1000,
                    "mA"
                )
            ]

            for name, channel, scale, unit in channels:

                measurement_rows.append({
                    "Channel": name,
                    "Unit": unit,
                    "DC Offset":
                        channel["dc_offset"] * scale,
                    "Minimum":
                        channel["minimum"] * scale,
                    "Maximum":
                        channel["maximum"] * scale,
                    "Peak-to-Peak":
                        channel["peak_to_peak"] * scale,
                    "AC RMS":
                        channel["rms_ac"] * scale,
                    "Total RMS":
                        channel["rms_total"] * scale
                })

            measurements_df = pd.DataFrame(
                measurement_rows
            )

            # ==========================
            # CONFIGURATION
            # ==========================

            config_df = pd.DataFrame({
                "Parameter": [
                    "Set Frequency (Hz)",
                    "Amplitude (Vpk)",
                    "DC Offset (V)",
                    "Samples per Cycle",
                    "Capture Cycles",
                    "Calibration Status"
                ],

                "Value": [
                    config["frequency"],
                    config["amplitude"],
                    config["offset"],
                    100,
                    10,
                    "Prototype - Not Validated"
                ]
            })

            # ==========================
            # EXPORT CSV AND EXCEL
            # ==========================

            waveform_df.to_csv(
                csv_path,
                index=False,
                mode="x"
            )

            with pd.ExcelWriter(
                excel_path,
                engine="openpyxl"
            ) as writer:

                summary_df.to_excel(
                    writer,
                    sheet_name="Summary",
                    index=False
                )

                measurements_df.to_excel(
                    writer,
                    sheet_name="Measurements",
                    index=False
                )

                waveform_df.to_excel(
                    writer,
                    sheet_name="Waveform",
                    index=False
                )

                config_df.to_excel(
                    writer,
                    sheet_name="Configuration",
                    index=False
                )

                from openpyxl.styles import (
                    Font,
                    PatternFill
                )

                from openpyxl.utils import (
                    get_column_letter
                )

                for sheet in writer.book.worksheets:

                    sheet.freeze_panes = "A2"

                    sheet.auto_filter.ref = (
                        sheet.dimensions
                    )

                    for cell in sheet[1]:

                        cell.font = Font(
                            bold=True,
                            color="FFFFFF"
                        )

                        cell.fill = PatternFill(
                            "solid",
                            fgColor="203864"
                        )

                    for column in sheet.columns:

                        width = max(
                            len(str(cell.value or ""))
                            for cell in column
                        )

                        letter = get_column_letter(
                            column[0].column
                        )

                        sheet.column_dimensions[
                            letter
                        ].width = min(width + 3, 45)

                        for cell in column[1:]:

                            if isinstance(
                                cell.value, float
                            ):

                                cell.number_format = (
                                    "0.000000"
                                )

            self.log_message.emit(
                f"CSV saved: {csv_path}"
            )

            self.log_message.emit(
                f"Excel saved: {excel_path}"
            )

            self.capture_status.setText(
                "Capture exported successfully"
            )

            QMessageBox.information(
                self,
                "Export Complete",
                f"Reports saved to:\n{folder}"
            )

        except Exception as error:

            self.log_message.emit(
                f"Export error: {error}"
            )

            QMessageBox.critical(
                self,
                "Export Error",
                str(error)
            )

