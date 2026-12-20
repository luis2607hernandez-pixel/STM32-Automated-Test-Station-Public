
from PySide6.QtCore import QThread, Signal
import frequency_sweep as fs

from test_evaluation import evaluate_sweep

from report_generator import generate_reports
import dc_sweep
import numpy as np

from signal_processing import analyze_capture


class DCTestWorker(QThread):

    progress = Signal(int, int, object)

    completed = Signal(object, object, object)

    failed = Signal(str)

    cancelled = Signal(str)

    log_message = Signal(str)


    def __init__(self, instrument, config):

        super().__init__()

        self.instrument = instrument

        self.config = config.copy()


    def report_progress(self, completed, total, measurement):

        self.progress.emit(
            completed,
            total,
            measurement
        )



    def run(self):

        original_config = {}
        result_data = None

        try:

            # Apply GUI configuration to existing
            # DC measurement module

            for key, value in self.config.items():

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

            self.log_message.emit(
                "Starting automated DC test"
            )

            # Execute measurement sequence

            try:

                measurements = dc_sweep.run_dc_sweep(
                    self.instrument,
                    progress_callback=self.report_progress,
                    stop_callback=self.isInterruptionRequested
                )

            finally:

                self.instrument.output_off()

                self.log_message.emit(
                    "Instrument output disabled"
                )

            if self.isInterruptionRequested():

                raise InterruptedError(
                    "DC test cancelled"
                )

            # Evaluate results

            summary = dc_sweep.evaluate_dc_test(
                measurements
            )

            # Generate CSV and Excel reports

            report_paths = dc_sweep.export_dc_report(
                measurements,
                summary
            )

            # Store results temporarily

            result_data = (
                measurements,
                summary,
                report_paths
            )

        except InterruptedError as error:

            self.cancelled.emit(str(error))

        except Exception as error:

            self.failed.emit(str(error))

        finally:

            # Restore original module configuration

            for key, value in original_config.items():

                setattr(dc_sweep, key, value)

        # Send results only after restoring configuration

        if result_data is not None:

            self.completed.emit(*result_data)



class ACCaptureWorker(QThread):

    completed = Signal(object, object)

    failed = Signal(str)

    cancelled = Signal(str)

    log_message = Signal(str)


    def __init__(self, instrument, config):

        super().__init__()

        self.instrument = instrument

        self.config = config.copy()


    def check_interruption(self):

        if self.isInterruptionRequested():

            raise InterruptedError(
                "AC capture cancelled"
            )


    def run(self):

        result_data = None

        try:

            self.log_message.emit(
                "Starting AC waveform capture"
            )

            try:

                self.instrument.ping()

                self.instrument.output_off()

                self.check_interruption()

                self.instrument.set_mode("AC")

                # Establish a valid amplitude/offset
                # combination before enabling output

                self.instrument.set_amplitude(0.01)

                self.instrument.set_offset(
                    self.config["offset"]
                )

                self.instrument.set_amplitude(
                    self.config["amplitude"]
                )

                self.instrument.set_frequency(
                    self.config["frequency"]
                )

                self.check_interruption()

                self.instrument.output_on()

                self.log_message.emit(
                    "AC stimulus enabled"
                )

                self.check_interruption()

                self.log_message.emit(
                    "Acquiring waveform samples..."
                )

                data = self.instrument.capture()

                self.check_interruption()

                if data.shape != (1000, 5):

                    raise ValueError(
                        "Unexpected capture dimensions"
                    )

                if not np.all(np.isfinite(data)):

                    raise ValueError(
                        "Capture contains invalid values"
                    )

                if not np.all(np.diff(data[:, 0]) > 0):

                    raise ValueError(
                        "Invalid capture timestamps"
                    )

            finally:

                self.instrument.output_off()

                self.log_message.emit(
                    "Instrument output disabled"
                )

            self.check_interruption()

            results = analyze_capture(data)

            result_data = (data, results)

        except InterruptedError as error:

            self.cancelled.emit(str(error))

        except Exception as error:

            self.failed.emit(str(error))

        if result_data is not None:

            self.completed.emit(*result_data)


class FrequencySweepWorker(QThread):

    progress = Signal(int, int, object)

    completed = Signal(object, object, object)

    failed = Signal(str)

    cancelled = Signal(str)

    log_message = Signal(str)


    def __init__(self, instrument, config, limits):

        super().__init__()

        self.instrument = instrument

        self.config = config.copy()

        self.limits = limits.copy()


    def report_progress(
        self,
        completed,
        total,
        measurement
    ):

        self.progress.emit(
            completed,
            total,
            measurement
        )


    def run(self):

        original_config = {}

        result_data = None

        try:

            # Apply GUI configuration

            for key, value in self.config.items():

                original_config[key] = getattr(
                    fs, key
                )

                setattr(fs, key, value)

            self.log_message.emit(
                "Starting automated frequency sweep"
            )

            # Execute sweep

            try:

                measurements = fs.run_frequency_sweep(
                    self.instrument,
                    progress_callback=self.report_progress,
                    stop_callback=self.isInterruptionRequested
                )

            finally:

                self.instrument.output_off()

                self.log_message.emit(
                    "Instrument output disabled"
                )

            if self.isInterruptionRequested():

                raise InterruptedError(
                    "Frequency sweep cancelled"
                )

            # Detect cutoff frequency

            measured_cutoff, target_gain = (
                fs.detect_cutoff(measurements)
            )

            # Evaluate test results

            report = evaluate_sweep(
                measurements=measurements,
                resistance=fs.RESISTANCE,
                capacitance=fs.CAPACITANCE,
                shunt_r=fs.SHUNT_R,
                measured_cutoff=measured_cutoff,
                limits=self.limits
            )

            # Generate reports

            report_paths = generate_reports(
                report=report,
                resistance=fs.RESISTANCE,
                capacitance=fs.CAPACITANCE,
                shunt_r=fs.SHUNT_R,
                amplitude=fs.AMPLITUDE,
                offset=fs.OFFSET
            )

            result_data = (
                measurements,
                report,
                report_paths
            )

        except InterruptedError as error:

            self.cancelled.emit(str(error))

        except Exception as error:

            self.failed.emit(str(error))

        finally:

            # Restore original configuration

            for key, value in original_config.items():

                setattr(fs, key, value)

        # Emit only after configuration is restored

        if result_data is not None:

            self.completed.emit(*result_data)


