
import numpy as np
import matplotlib.pyplot as plt
import time
from test_evaluation import (
    evaluate_sweep,
    print_test_report,
    DEFAULT_LIMITS
)

from report_generator import generate_reports
from instrument_control import STM32Instrument
from signal_processing import analyze_capture


COM_PORT = "COM6"

RESISTANCE = 1000.0
CAPACITANCE = 1e-6
SHUNT_R = 1.0

AMPLITUDE = 0.5
OFFSET = 1.5

FREQUENCIES = [
    10, 20, 30, 50, 75,
    100, 125, 159, 200, 250,
    350, 500, 650, 800, 1000
]


def theoretical_response(frequency):

    omega = 2 * np.pi * np.asarray(frequency)

    z_cap = 1 / (1j * omega * CAPACITANCE)

    # Include the low-side current shunt
    z_out = z_cap + SHUNT_R

    transfer = z_out / (RESISTANCE + z_out)

    gain_db = 20 * np.log10(np.abs(transfer))

    phase = np.angle(transfer, deg=True)

    return gain_db, phase


def run_frequency_sweep(
    instrument,
    progress_callback=None,
    stop_callback=None
):

    measurements = []

    instrument.ping()

    instrument.output_off()

    instrument.set_mode("AC")

    # Establish a valid configuration before
    # applying the requested stimulus settings
    instrument.set_amplitude(0.01)

    instrument.set_offset(OFFSET)

    instrument.set_amplitude(AMPLITUDE)

    instrument.set_frequency(FREQUENCIES[0])

    instrument.output_on()

    print("\nSTARTING FREQUENCY SWEEP")
    print("=" * 60)

    for index, frequency in enumerate(FREQUENCIES):

        if stop_callback and stop_callback():
            raise InterruptedError(
                "Frequency sweep cancelled"
            )

        print(
            f"\nTest {index + 1}/{len(FREQUENCIES)}"
            f" - {frequency} Hz"
        )

        instrument.set_frequency(frequency)

        time.sleep(0.2)

        data = instrument.capture()
        if stop_callback and stop_callback():
            raise InterruptedError(
                "Frequency sweep cancelled"
            )

        results = analyze_capture(data)

        measured_frequency = results["frequency"]

        gain_db = results["gain_db"]
        phase = results["phase"]

        impedance = results["impedance"]

        expected_gain, expected_phase = \
            theoretical_response(measured_frequency)

        gain_error = gain_db - expected_gain
        phase_error = phase - expected_phase

        measurements.append({
            "frequency": measured_frequency,
            "gain_db": gain_db,
            "phase": phase,
            "expected_gain_db": expected_gain,
            "expected_phase": expected_phase,
            "gain_error_db": gain_error,
            "phase_error_deg": phase_error,
            "impedance": impedance
        })

        print(f"Frequency: {measured_frequency:.2f} Hz")
        print(f"Gain: {gain_db:.3f} dB")
        print(f"Phase: {phase:.3f} deg")

        print(f"Expected gain: {expected_gain:.3f} dB")
        print(f"Expected phase: {expected_phase:.3f} deg")

        print(f"Gain error: {gain_error:.3f} dB")
        print(f"Phase error: {phase_error:.3f} deg")

        print(f"Impedance: {abs(impedance):.2f} ohm")

        #I added this
        #
        if progress_callback:

            progress_callback(
                index + 1,
                len(FREQUENCIES),
                measurements[-1]
            )

    print("\nFREQUENCY SWEEP COMPLETE")

    return measurements


def detect_cutoff(measurements):

    frequencies = np.array([
        m["frequency"] for m in measurements
    ])

    gains = np.array([
        m["gain_db"] for m in measurements
    ])

    # Sort measurements by frequency
    order = np.argsort(frequencies)

    frequencies = frequencies[order]
    gains = gains[order]

    # Estimate passband gain using the
    # first three low-frequency measurements
    passband_gain = np.mean(gains[:3])

    # Cutoff is 3.0103 dB below passband
    target_gain = passband_gain - 3.0103

    for i in range(len(frequencies) - 1):

        f1 = frequencies[i]
        f2 = frequencies[i + 1]

        g1 = gains[i]
        g2 = gains[i + 1]

        # Find the downward threshold crossing
        if g1 >= target_gain and g2 < target_gain:

            fraction = (
                (target_gain - g1) /
                (g2 - g1)
            )

            log_cutoff = (
                np.log10(f1) +
                fraction *
                (np.log10(f2) - np.log10(f1))
            )

            cutoff = 10 ** log_cutoff

            return cutoff, target_gain

    # Cutoff was not found in sweep range
    return None, target_gain


def print_cutoff_results(measurements):

    theoretical_cutoff = 1 / (
        2 * np.pi *
        (RESISTANCE + SHUNT_R) *
        CAPACITANCE
    )

    measured_cutoff, target_gain = \
        detect_cutoff(measurements)

    print("\n" + "=" * 60)
    print("AUTOMATIC CUTOFF FREQUENCY ANALYSIS")
    print("=" * 60)

    print(
        f"Theoretical cutoff: "
        f"{theoretical_cutoff:.2f} Hz"
    )

    print(
        f"Cutoff threshold: "
        f"{target_gain:.4f} dB"
    )

    if measured_cutoff is None:

        print("Cutoff not found within sweep range.")

        return

    error_hz = (
        measured_cutoff - theoretical_cutoff
    )

    error_percent = (
        error_hz / theoretical_cutoff
    ) * 100

    estimated_capacitance = 1 / (
        2 * np.pi *
        (RESISTANCE + SHUNT_R) *
        measured_cutoff
    )

    print(
        f"Measured cutoff: "
        f"{measured_cutoff:.2f} Hz"
    )

    print(f"Cutoff error: {error_hz:+.2f} Hz")

    print(f"Percentage error: {error_percent:+.2f}%")

    print(
        f"Estimated capacitance: "
        f"{estimated_capacitance * 1e6:.4f} uF"
    )

    print("=" * 60)


def plot_bode(measurements, figure=None):

    frequencies = np.array([
        m["frequency"] for m in measurements
    ])

    measured_gain = np.array([
        m["gain_db"] for m in measurements
    ])

    measured_phase = np.array([
        m["phase"] for m in measurements
    ])

    theoretical_frequencies = np.logspace(
        np.log10(min(FREQUENCIES)),
        np.log10(max(FREQUENCIES)),
        500
    )

    theoretical_gain, theoretical_phase = \
        theoretical_response(theoretical_frequencies)

    cutoff = 1 / (
        2 * np.pi *
        (RESISTANCE + SHUNT_R) *
        CAPACITANCE
    )

    standalone = figure is None

    if standalone:

        fig, axes = plt.subplots(
            2, 1,
            figsize=(12, 9),
            sharex=True
        )

    else:

        fig = figure

        fig.clear()

        axes = fig.subplots(
            2, 1,
            sharex=True
        )

    #
    #fig, axes = plt.subplots(
    #    2, 1,
    #    figsize=(12, 9),
    #    sharex=True
    #)
    

    fig.suptitle(
        "Automated RC Frequency Response Analysis",
        fontsize=15
    )

    # Magnitude response

    axes[0].semilogx(
        theoretical_frequencies,
        theoretical_gain,
        "--",
        label="Theoretical"
    )

    axes[0].semilogx(
        frequencies,
        measured_gain,
        "o-",
        label="Measured"
    )

    axes[0].axhline(
        -3.01,
        color="gray",
        linestyle=":"
    )

    axes[0].axvline(
        cutoff,
        color="red",
        linestyle=":",
        label=f"Theoretical Fc = {cutoff:.2f} Hz"
    )

    axes[0].set_title("Magnitude Response")
    axes[0].set_ylabel("Gain (dB)")
    axes[0].grid(True, which="both")
    axes[0].legend()

    # Phase response

    axes[1].semilogx(
        theoretical_frequencies,
        theoretical_phase,
        "--",
        label="Theoretical"
    )

    axes[1].semilogx(
        frequencies,
        measured_phase,
        "o-",
        label="Measured"
    )

    axes[1].axhline(
        -45,
        color="gray",
        linestyle=":"
    )

    axes[1].axvline(
        cutoff,
        color="red",
        linestyle=":"
    )

    axes[1].set_title("Phase Response")
    axes[1].set_ylabel("Phase (degrees)")
    axes[1].set_xlabel("Frequency (Hz)")
    axes[1].grid(True, which="both")
    axes[1].legend()


    measured_cutoff, target_gain = \
        detect_cutoff(measurements)

    if measured_cutoff is not None:

        axes[0].axvline(
            measured_cutoff,
            color="green",
            linestyle="--",
            label=(
                f"Measured Fc = "
                f"{measured_cutoff:.2f} Hz"
            )
        )

        axes[0].scatter(
            measured_cutoff,
            target_gain,
            color="green",
            s=70,
            zorder=5
        )

        axes[0].axhline(
            target_gain,
            color="green",
            linestyle=":"
        )

        axes[1].axvline(
            measured_cutoff,
            color="green",
            linestyle="--",
            label=(
                f"Measured Fc = "
                f"{measured_cutoff:.2f} Hz"
            )
        )

        axes[0].legend()
        axes[1].legend()


    fig.tight_layout()

    if standalone:
        plt.show()

    return fig


def plot_impedance(measurements, figure=None):

    frequencies = np.array([
        m["frequency"] for m in measurements
    ])

    measured_z = np.array([
        m["impedance"] for m in measurements
    ])

    # Generate theoretical impedance

    theoretical_f = np.logspace(
        np.log10(min(frequencies)),
        np.log10(max(frequencies)),
        500
    )

    omega = 2 * np.pi * theoretical_f

    theoretical_z = (
        RESISTANCE + SHUNT_R
        + 1 / (1j * omega * CAPACITANCE)
    )

    standalone = figure is None

    if standalone:

        fig, axes = plt.subplots(
            2, 2,
            figsize=(14, 9)
        )

    else:

        fig = figure

        fig.clear()

        axes = fig.subplots(2, 2)

    #fig, axes = plt.subplots(
     #   2, 2,
      #  figsize=(14, 9)
    #)

    fig.suptitle(
        "Automated Impedance Characterization",
        fontsize=15
    )

    plots = [
        (
            axes[0, 0],
            np.abs(measured_z),
            np.abs(theoretical_z),
            "Impedance Magnitude",
            "Impedance (Ohm)"
        ),
        (
            axes[0, 1],
            np.angle(measured_z, deg=True),
            np.angle(theoretical_z, deg=True),
            "Impedance Phase",
            "Phase (degrees)"
        ),
        (
            axes[1, 0],
            measured_z.real,
            theoretical_z.real,
            "Resistance",
            "Resistance (Ohm)"
        ),
        (
            axes[1, 1],
            measured_z.imag,
            theoretical_z.imag,
            "Reactance",
            "Reactance (Ohm)"
        )
    ]

    for ax, measured, theoretical, title, ylabel in plots:

        ax.semilogx(
            theoretical_f,
            theoretical,
            "--",
            label="Theoretical"
        )

        ax.semilogx(
            frequencies,
            measured,
            "o-",
            label="Measured"
        )

        ax.set_title(title)
        ax.set_xlabel("Frequency (Hz)")
        ax.set_ylabel(ylabel)

        ax.grid(True, which="both")
        ax.legend()

    fig.tight_layout()

    if standalone:
        plt.show()

    return fig




def main():

    instrument = STM32Instrument(COM_PORT)

    try:

        measurements = run_frequency_sweep(instrument)

    finally:

        try:
            instrument.output_off()
            print("Instrument output disabled")

        finally:
            instrument.close()

    print_cutoff_results(measurements)

    measured_cutoff, target_gain = detect_cutoff(
        measurements
    )

    report = evaluate_sweep(
        measurements=measurements,
        resistance=RESISTANCE,
        capacitance=CAPACITANCE,
        shunt_r=SHUNT_R,
        measured_cutoff=measured_cutoff,
        limits=DEFAULT_LIMITS
    )

    print_test_report(report)

    generate_reports(
        report=report,
        resistance=RESISTANCE,
        capacitance=CAPACITANCE,
        shunt_r=SHUNT_R,
        amplitude=AMPLITUDE,
        offset=OFFSET
    )

    plot_bode(measurements)

    plot_impedance(measurements)


if __name__ == "__main__":
    main()
