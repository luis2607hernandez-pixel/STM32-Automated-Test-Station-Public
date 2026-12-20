import numpy as np

# =====================================
# BASIC ELECTRICAL MEASUREMENTS
# =====================================

def calculate_signal_parameters(signal):

    dc_offset = np.mean(signal)

    ac_signal = signal - dc_offset

    return {
        "dc_offset": dc_offset,
        "minimum": np.min(signal),
        "maximum": np.max(signal),
        "peak_to_peak": np.ptp(signal),
        "rms_total": np.sqrt(np.mean(signal ** 2)),
        "rms_ac": np.sqrt(np.mean(ac_signal ** 2))
    }


# =====================================
# FREQUENCY MEASUREMENT USING FFT
# =====================================

def calculate_frequency(time, signal):

    dt = np.mean(np.diff(time))

    ac_signal = signal - np.mean(signal)

    spectrum = np.fft.rfft(ac_signal)

    frequencies = np.fft.rfftfreq(
        len(signal), d=dt
    )

    peak_index = np.argmax(
        np.abs(spectrum[1:])
    ) + 1

    return frequencies[peak_index]


# =====================================
# SINUSOIDAL FIT AND PHASOR
# =====================================

def calculate_phasor(time, signal, frequency):

    omega = 2 * np.pi * frequency

    matrix = np.column_stack([
        np.cos(omega * time),
        np.sin(omega * time),
        np.ones(len(time))
    ])

    coefficients = np.linalg.lstsq(
        matrix, signal, rcond=None
    )[0]

    a, b, dc = coefficients

    # Complex RMS phasor
    phasor = (a - 1j * b) / np.sqrt(2)

    return phasor


# =====================================
# COMPLETE CAPTURE ANALYSIS
# =====================================

def analyze_capture(data):

    time = data[:, 0] * 1e-6

    vin = data[:, 1]
    vout = data[:, 2]
    current = data[:, 4] / 1000

    vin_params = calculate_signal_parameters(vin)
    vout_params = calculate_signal_parameters(vout)
    current_params = calculate_signal_parameters(current)

    frequency = calculate_frequency(time, vin)

    vin_phasor = calculate_phasor(
        time, vin, frequency
    )

    vout_phasor = calculate_phasor(
        time, vout, frequency
    )

    current_phasor = calculate_phasor(
        time, current, frequency
    )

    transfer_function = vout_phasor / vin_phasor

    gain = np.abs(transfer_function)

    gain_db = 20 * np.log10(gain)

    phase = np.angle(
        transfer_function, deg=True
    )

    # Total impedance including shunt
    if np.abs(current_phasor) > 1e-9:

        impedance = vin_phasor / current_phasor

        power_factor = np.cos(
            np.angle(impedance)
        )

    else:

        impedance = complex(np.nan, np.nan)
        power_factor = np.nan

    return {
        "frequency": frequency,
        "vin": vin_params,
        "vout": vout_params,
        "current": current_params,
        "gain": gain,
        "gain_db": gain_db,
        "phase": phase,
        "impedance": impedance,
        "power_factor": power_factor
    }


# =====================================
# DISPLAY MEASUREMENT RESULTS
# =====================================

def print_results(results):

    vin = results["vin"]
    vout = results["vout"]
    current = results["current"]
    z = results["impedance"]

    print("\n" + "=" * 50)
    print("AUTOMATED ELECTRICAL MEASUREMENTS")
    print("=" * 50)

    print(f"Frequency: {results['frequency']:.2f} Hz")

    print("\nINPUT VOLTAGE")
    print(f"DC Offset: {vin['dc_offset']:.4f} V")
    print(f"Peak-to-Peak: {vin['peak_to_peak']:.4f} V")
    print(f"Total RMS: {vin['rms_total']:.4f} V")
    print(f"AC RMS: {vin['rms_ac']:.4f} V")

    print("\nOUTPUT VOLTAGE")
    print(f"DC Offset: {vout['dc_offset']:.4f} V")
    print(f"Peak-to-Peak: {vout['peak_to_peak']:.4f} V")
    print(f"Total RMS: {vout['rms_total']:.4f} V")
    print(f"AC RMS: {vout['rms_ac']:.4f} V")

    print("\nCURRENT")
    print(f"DC Current: {current['dc_offset'] * 1000:.4f} mA")
    print(f"Total RMS: {current['rms_total'] * 1000:.4f} mA")
    print(f"AC RMS: {current['rms_ac'] * 1000:.4f} mA")

    print("\nFREQUENCY RESPONSE")
    print(f"Voltage Gain: {results['gain']:.4f} V/V")
    print(f"Gain: {results['gain_db']:.4f} dB")
    print(f"Phase: {results['phase']:.4f} deg")

    print("\nIMPEDANCE")
    print(f"Resistance: {z.real:.2f} ohm")
    print(f"Reactance: {z.imag:.2f} ohm")
    print(f"Magnitude: {abs(z):.2f} ohm")
    print(f"Angle: {np.angle(z, deg=True):.2f} deg")
    print(f"AC Power Factor: {results['power_factor']:.4f}")

    print("=" * 50)