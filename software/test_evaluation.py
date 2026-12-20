
import numpy as np


# ==========================================
# DEFAULT TEST SPECIFICATIONS
# ==========================================

DEFAULT_LIMITS = {
    "gain_error_db": 1.0,
    "phase_error_deg": 5.0,
    "impedance_error_pct": 10.0,
    "impedance_phase_error_deg": 5.0,
    "resistance_error_pct": 10.0,
    "reactance_error_pct": 15.0,
    "cutoff_error_pct": 10.0
}


# ==========================================
# SUPPORT FUNCTIONS
# ==========================================

def percentage_error(measured, expected):

    if abs(expected) < 1e-12:
        return np.nan

    return 100 * (measured - expected) / abs(expected)


def phase_error(measured, expected):

    # Wrap phase error between -180 and +180
    return (measured - expected + 180) % 360 - 180


def check_limit(error, limit):

    if not np.isfinite(error):
        return "INVALID"

    if abs(error) <= limit:
        return "PASS"

    return "FAIL"


def calculate_statistics(errors, frequencies):

    errors = np.asarray(errors, dtype=float)
    frequencies = np.asarray(frequencies)

    valid = np.isfinite(errors)

    if not np.any(valid):
        return {
            "mean_error": np.nan,
            "max_error": np.nan,
            "rms_error": np.nan,
            "worst_frequency": np.nan
        }

    errors = errors[valid]
    frequencies = frequencies[valid]

    worst_index = np.argmax(np.abs(errors))

    return {
        "mean_error": np.mean(errors),
        "max_error": np.max(np.abs(errors)),
        "rms_error": np.sqrt(np.mean(errors ** 2)),
        "worst_frequency": frequencies[worst_index]
    }


# ==========================================
# AUTOMATED TEST EVALUATION
# ==========================================

def evaluate_sweep(
    measurements,
    resistance,
    capacitance,
    shunt_r,
    measured_cutoff,
    limits=None
):

    if limits is None:
        limits = DEFAULT_LIMITS.copy()

    evaluated = []

    for measurement in measurements:

        row = measurement.copy()

        frequency = row["frequency"]
        omega = 2 * np.pi * frequency

        # Theoretical complex impedance
        expected_z = (
            resistance + shunt_r
            + 1 / (1j * omega * capacitance)
        )

        measured_z = row["impedance"]

        # Impedance magnitude and phase
        row["measured_z_mag"] = abs(measured_z)
        row["expected_z_mag"] = abs(expected_z)

        row["measured_z_phase"] = np.angle(
            measured_z, deg=True
        )

        row["expected_z_phase"] = np.angle(
            expected_z, deg=True
        )

        # Resistance and reactance
        row["measured_r"] = measured_z.real
        row["expected_r"] = expected_z.real

        row["measured_x"] = measured_z.imag
        row["expected_x"] = expected_z.imag

        # Calculate errors
        row["gain_error_db"] = (
            row["gain_db"]
            - row["expected_gain_db"]
        )

        row["phase_error_deg"] = phase_error(
            row["phase"],
            row["expected_phase"]
        )

        row["impedance_error_pct"] = percentage_error(
            row["measured_z_mag"],
            row["expected_z_mag"]
        )

        row["impedance_phase_error_deg"] = phase_error(
            row["measured_z_phase"],
            row["expected_z_phase"]
        )

        row["resistance_error_pct"] = percentage_error(
            row["measured_r"],
            row["expected_r"]
        )

        row["reactance_error_pct"] = percentage_error(
            row["measured_x"],
            row["expected_x"]
        )

        # Evaluate each measurement
        row_results = []

        for parameter, limit in limits.items():

            if parameter == "cutoff_error_pct":
                continue

            result = check_limit(
                row[parameter], limit
            )

            row[parameter + "_result"] = result

            row_results.append(result)

        if "INVALID" in row_results:
            row["result"] = "INVALID"

        elif "FAIL" in row_results:
            row["result"] = "FAIL"

        else:
            row["result"] = "PASS"

        evaluated.append(row)

    # ======================================
    # CALCULATE SWEEP STATISTICS
    # ======================================

    frequencies = [
        row["frequency"] for row in evaluated
    ]

    statistics = {}

    for parameter, limit in limits.items():

        if parameter == "cutoff_error_pct":
            continue

        errors = [
            row[parameter] for row in evaluated
        ]

        stats = calculate_statistics(
            errors, frequencies
        )

        stats["limit"] = limit

        results = [
            row[parameter + "_result"]
            for row in evaluated
        ]

        if not results or "INVALID" in results:
            stats["result"] = "INVALID"

        elif "FAIL" in results:
            stats["result"] = "FAIL"

        else:
            stats["result"] = "PASS"

        statistics[parameter] = stats

    # ======================================
    # CUTOFF FREQUENCY EVALUATION
    # ======================================

    theoretical_cutoff = 1 / (
        2 * np.pi *
        (resistance + shunt_r) *
        capacitance
    )

    if measured_cutoff is None:
        cutoff_error = np.nan
        estimated_capacitance = np.nan

    else:
        cutoff_error = percentage_error(
            measured_cutoff,
            theoretical_cutoff
        )

        estimated_capacitance = 1 / (
            2 * np.pi *
            (resistance + shunt_r) *
            measured_cutoff
        )

    cutoff_result = check_limit(
        cutoff_error,
        limits["cutoff_error_pct"]
    )

    # ======================================
    # OVERALL TEST RESULT
    # ======================================

    passed = sum(
        row["result"] == "PASS"
        for row in evaluated
    )

    failed = sum(
        row["result"] == "FAIL"
        for row in evaluated
    )

    invalid = sum(
        row["result"] == "INVALID"
        for row in evaluated
    )

    if invalid > 0 or cutoff_result == "INVALID":
        overall_result = "INVALID"

    elif failed > 0 or cutoff_result == "FAIL":
        overall_result = "FAIL"

    else:
        overall_result = "PASS"

    return {
        "measurements": evaluated,
        "statistics": statistics,
        "limits": limits,
        "theoretical_cutoff": theoretical_cutoff,
        "measured_cutoff": measured_cutoff,
        "cutoff_error_pct": cutoff_error,
        "cutoff_result": cutoff_result,
        "estimated_capacitance": estimated_capacitance,
        "total_points": len(evaluated),
        "passed_points": passed,
        "failed_points": failed,
        "invalid_points": invalid,
        "overall_result": overall_result
    }


# ==========================================
# TERMINAL TEST REPORT
# ==========================================

def print_test_report(report):

    print("\n" + "=" * 78)
    print("AUTOMATED TEST EVALUATION")
    print("=" * 78)

    print(
        f"{'Parameter':<28}"
        f"{'Max Error':>11}"
        f"{'RMS Error':>11}"
        f"{'Limit':>9}"
        f"{'Worst Hz':>10}"
        f"{'Result':>9}"
    )

    print("-" * 78)

    names = {
        "gain_error_db": "Gain (dB)",
        "phase_error_deg": "Transfer phase (deg)",
        "impedance_error_pct": "Impedance magnitude (%)",
        "impedance_phase_error_deg": "Impedance phase (deg)",
        "resistance_error_pct": "Resistance (%)",
        "reactance_error_pct": "Reactance (%)"
    }

    for parameter, stats in report["statistics"].items():

        print(
            f"{names[parameter]:<28}"
            f"{stats['max_error']:>11.3f}"
            f"{stats['rms_error']:>11.3f}"
            f"{stats['limit']:>9.2f}"
            f"{stats['worst_frequency']:>10.2f}"
            f"{stats['result']:>9}"
        )

    print("-" * 78)

    print(
        f"Cutoff error: "
        f"{report['cutoff_error_pct']:+.2f}%"
        f" | {report['cutoff_result']}"
    )

    print(f"Total frequency points: {report['total_points']}")
    print(f"Passed points: {report['passed_points']}")
    print(f"Failed points: {report['failed_points']}")
    print(f"Invalid points: {report['invalid_points']}")

    print("=" * 78)
    print(f"OVERALL RESULT: {report['overall_result']}")
    print("=" * 78)
