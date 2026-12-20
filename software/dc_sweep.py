
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import time

from datetime import datetime
from pathlib import Path
from uuid import uuid4
from instrument_control import STM32Instrument


# ==============================
# TEST CONFIGURATION
# ==============================

COM_PORT = "COM6"

R1 = 1000.0
R2 = 1000.0
SHUNT_R = 1.0

R_TOTAL = R1 + R2 + SHUNT_R

START_VOLTAGE = 0.0
STOP_VOLTAGE = 3.0
VOLTAGE_STEP = 0.25

SETTLING_TIME = 0.2
MEASUREMENT_COUNT = 5

# Test tolerances
VIN_TOLERANCE_V = 0.05
VOUT_TOLERANCE_V = 0.025
CURRENT_TOLERANCE_MA = 0.05
RESISTANCE_TOLERANCE_PERCENT = 5.0

REPORT_FOLDER = Path(__file__).resolve().parent / "Reports"


def run_dc_sweep(
    instrument,
    progress_callback=None,
    stop_callback=None
):

    measurements = []

    voltages = np.arange(
        START_VOLTAGE,
        STOP_VOLTAGE + VOLTAGE_STEP / 2,
        VOLTAGE_STEP
    )

    instrument.ping()
    instrument.output_off()
    instrument.set_mode("DC")
    instrument.set_dc_voltage(START_VOLTAGE)
    instrument.output_on()

    print("\nSTARTING DC VOLTAGE SWEEP")
    print("=" * 60)

    for index, voltage in enumerate(voltages):

        if stop_callback and stop_callback():
            raise InterruptedError("DC test cancelled")

        instrument.set_dc_voltage(voltage)

        time.sleep(SETTLING_TIME)

        samples = []

        for _ in range(MEASUREMENT_COUNT):
            if stop_callback and stop_callback():
                raise InterruptedError("DC test cancelled")

            sample = instrument.measure_dc()
            samples.append(sample)

        vin = np.mean([s["VIN"] for s in samples])
        vout = np.mean([s["VOUT"] for s in samples])
        vsense = np.mean([s["VSENSE"] for s in samples])
        current_ma = np.mean([s["I_mA"] for s in samples])

        # Theoretical calculations
        expected_vout = vin * (R2 + SHUNT_R) / R_TOTAL
        expected_current_ma = (vin / R_TOTAL) * 1000

        # Measurement errors
        vin_error = vin - voltage
        vout_error = vout - expected_vout
        current_error = current_ma - expected_current_ma

        # DC power
        power_mw = vin * current_ma

        # Calculate DUT resistance excluding shunt
        if abs(current_ma) >= 0.1:
            resistance = vin / (current_ma / 1000) - SHUNT_R
        else:
            resistance = np.nan

        # Individual test evaluation
        vin_pass = abs(vin_error) <= VIN_TOLERANCE_V
        vout_pass = abs(vout_error) <= VOUT_TOLERANCE_V
        current_pass = abs(current_error) <= CURRENT_TOLERANCE_MA

        valid = np.all(np.isfinite([
            vin, vout, vsense, current_ma
        ]))

        passed = valid and vin_pass and vout_pass and current_pass

        result = "PASS" if passed else "FAIL"

        measurements.append({
            "Set Voltage (V)": voltage,
            "VIN (V)": vin,
            "VOUT (V)": vout,
            "VSENSE (V)": vsense,
            "Current (mA)": current_ma,
            "Expected VOUT (V)": expected_vout,
            "Expected Current (mA)": expected_current_ma,
            "VIN Error (V)": vin_error,
            "VOUT Error (V)": vout_error,
            "Current Error (mA)": current_error,
            "Input Power (mW)": power_mw,
            "DUT Resistance (Ohm)": resistance,
            "Result": result
        })

        print(f"\nTest {index + 1}/{len(voltages)}")
        print(f"Set voltage: {voltage:.3f} V")
        print(f"Measured VIN: {vin:.4f} V")
        print(f"Measured VOUT: {vout:.4f} V")
        print(f"Current: {current_ma:.4f} mA")
        print(f"Expected current: {expected_current_ma:.4f} mA")
        print(f"Current error: {current_error * 1000:+.2f} uA")
        print(f"Input power: {power_mw:.4f} mW")
        print(f"Result: {result}")

        if progress_callback:

            progress_callback(
                index + 1,
                len(voltages),
                measurements[-1]
            )

    print("\nDC VOLTAGE SWEEP COMPLETE")

    return pd.DataFrame(measurements)


def evaluate_dc_test(df):

    valid = df[
        (df["Set Voltage (V)"] >= 0.25)
        & np.isfinite(df["VIN (V)"])
        & np.isfinite(df["Current (mA)"])
    ]

    voltage = valid["VIN (V)"].to_numpy()
    current = valid["Current (mA)"].to_numpy() / 1000

    if len(voltage) < 2 or np.ptp(voltage) == 0:
        raise ValueError("Insufficient data for regression")

    # Linear regression: I = slope * V + intercept
    slope, intercept = np.polyfit(voltage, current, 1)

    if not np.isfinite(slope) or slope <= 0:
        raise ValueError("Invalid conductance")

    estimated_resistance = (1 / slope) - SHUNT_R

    expected_resistance = R1 + R2

    resistance_error = (
        (estimated_resistance - expected_resistance)
        / expected_resistance
    ) * 100

    # Coefficient of determination
    fitted_current = slope * voltage + intercept

    ss_res = np.sum((current - fitted_current) ** 2)
    ss_tot = np.sum((current - np.mean(current)) ** 2)

    r_squared = 1 - ss_res / ss_tot if ss_tot > 0 else np.nan

    resistance_pass = (
        abs(resistance_error)
        <= RESISTANCE_TOLERANCE_PERCENT
    )

    passed_tests = int((df["Result"] == "PASS").sum())
    failed_tests = int((df["Result"] == "FAIL").sum())

    overall_result = (
        "PASS"
        if failed_tests == 0 and resistance_pass
        else "FAIL"
    )

    summary = {
        "Total Test Points": len(df),
        "Passed Points": passed_tests,
        "Failed Points": failed_tests,
        "Expected DUT Resistance (Ohm)": expected_resistance,
        "Estimated DUT Resistance (Ohm)": estimated_resistance,
        "Resistance Error (%)": resistance_error,
        "Conductance (S)": slope,
        "Current Intercept (uA)": intercept * 1e6,
        "R Squared": r_squared,
        "Maximum VIN Error (mV)":
            df["VIN Error (V)"].abs().max() * 1000,
        "Maximum VOUT Error (mV)":
            df["VOUT Error (V)"].abs().max() * 1000,
        "Maximum Current Error (uA)":
            df["Current Error (mA)"].abs().max() * 1000,
        "Resistance Test":
            "PASS" if resistance_pass else "FAIL",
        "Overall Result": overall_result
    }

    print("\n" + "=" * 60)
    print("DC TEST SUMMARY")
    print("=" * 60)

    for key, value in summary.items():

        if isinstance(value, (float, np.floating)):
            print(f"{key}: {value:.4f}")
        else:
            print(f"{key}: {value}")

    return summary


def export_dc_report(df, summary):

    REPORT_FOLDER.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    run_id = uuid4().hex[:8]

    filename = f"DC_Sweep_{timestamp}_{run_id}"

    csv_path = REPORT_FOLDER / f"{filename}.csv"
    excel_path = REPORT_FOLDER / f"{filename}.xlsx"

    summary_df = pd.DataFrame(
        list(summary.items()),
        columns=["Parameter", "Value"]
    )

    config_df = pd.DataFrame({
        "Parameter": [
            "R1 (Ohm)",
            "R2 (Ohm)",
            "Shunt Resistance (Ohm)",
            "Start Voltage (V)",
            "Stop Voltage (V)",
            "Voltage Step (V)",
            "Samples per Point",
            "VIN Tolerance (V)",
            "VOUT Tolerance (V)",
            "Current Tolerance (mA)",
            "Resistance Tolerance (%)"
        ],
        "Value": [
            R1,
            R2,
            SHUNT_R,
            START_VOLTAGE,
            STOP_VOLTAGE,
            VOLTAGE_STEP,
            MEASUREMENT_COUNT,
            VIN_TOLERANCE_V,
            VOUT_TOLERANCE_V,
            CURRENT_TOLERANCE_MA,
            RESISTANCE_TOLERANCE_PERCENT
        ]
    })

    df.to_csv(csv_path, index=False, mode="x")

    with pd.ExcelWriter(
        excel_path,
        engine="openpyxl"
    ) as writer:

        summary_df.to_excel(
            writer,
            sheet_name="Summary",
            index=False
        )

        df.to_excel(
            writer,
            sheet_name="Measurements",
            index=False
        )

        config_df.to_excel(
            writer,
            sheet_name="Configuration",
            index=False
        )

        from openpyxl.styles import Font, PatternFill

        for sheet in writer.book.worksheets:

            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions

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

                max_length = max(
                    len(str(cell.value))
                    if cell.value is not None else 0
                    for cell in column
                )

                sheet.column_dimensions[
                    column[0].column_letter
                ].width = min(max_length + 4, 45)

            for row in sheet.iter_rows(min_row=2):

                for cell in row:

                    if isinstance(cell.value, float):
                        cell.number_format = "0.0000"

                    if cell.value == "PASS":
                        cell.fill = PatternFill(
                            "solid",
                            fgColor="C6EFCE"
                        )

                    elif cell.value == "FAIL":
                        cell.fill = PatternFill(
                            "solid",
                            fgColor="FFC7CE"
                        )

    print("\nREPORTS SAVED")
    print(f"CSV: {csv_path}")
    print(f"Excel: {excel_path}")

    return csv_path, excel_path


def plot_dc_results(df, summary, figure=None):

    vin = df["VIN (V)"].to_numpy()
    current = df["Current (mA)"].to_numpy()

    theoretical_v = np.linspace(
        START_VOLTAGE,
        STOP_VOLTAGE,
        200
    )

    theoretical_i = theoretical_v / R_TOTAL * 1000

    theoretical_vout = (
        theoretical_v * (R2 + SHUNT_R) / R_TOTAL
    )

    theoretical_power = theoretical_v * theoretical_i

    fitted_i = (
        summary["Conductance (S)"] * theoretical_v * 1000
        + summary["Current Intercept (uA)"] / 1000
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


    fig.suptitle(
        "Automated DC Characterization",
        fontsize=16
    )

    # I-V characteristic
    axes[0, 0].plot(
        theoretical_v,
        theoretical_i,
        "--",
        label="Theoretical"
    )

    axes[0, 0].plot(
        vin,
        current,
        "o",
        label="Measured"
    )

    axes[0, 0].plot(
        theoretical_v,
        fitted_i,
        ":",
        label="Linear Regression"
    )

    axes[0, 0].set_title("I-V Characteristic")
    axes[0, 0].set_ylabel("Current (mA)")

    # Voltage transfer
    axes[0, 1].plot(
        theoretical_v,
        theoretical_vout,
        "--",
        label="Theoretical"
    )

    axes[0, 1].plot(
        vin,
        df["VOUT (V)"],
        "o-",
        label="Measured"
    )

    axes[0, 1].set_title("DC Voltage Transfer")
    axes[0, 1].set_ylabel("Output Voltage (V)")

    # Power characteristic
    axes[1, 0].plot(
        theoretical_v,
        theoretical_power,
        "--",
        label="Theoretical"
    )

    axes[1, 0].plot(
        vin,
        df["Input Power (mW)"],
        "o-",
        label="Measured"
    )

    axes[1, 0].set_title("DC Input Power")
    axes[1, 0].set_ylabel("Power (mW)")

    # Current measurement error
    axes[1, 1].plot(
        vin,
        df["Current Error (mA)"] * 1000,
        "o-",
        label="Current Error"
    )

    axes[1, 1].axhline(
        CURRENT_TOLERANCE_MA * 1000,
        color="red",
        linestyle="--",
        label="Tolerance"
    )

    axes[1, 1].axhline(
        -CURRENT_TOLERANCE_MA * 1000,
        color="red",
        linestyle="--"
    )

    axes[1, 1].axhline(
        0,
        color="gray",
        linestyle=":"
    )

    axes[1, 1].set_title("Current Measurement Error")
    axes[1, 1].set_ylabel("Error (uA)")

    for ax in axes.flat:
        ax.set_xlabel("Input Voltage (V)")
        ax.grid(True)
        ax.legend()

    fig.tight_layout()

    if standalone:
        plt.show()

    return fig


def main():

    instrument = STM32Instrument(COM_PORT)

    try:

        measurements = run_dc_sweep(instrument)

    finally:

        try:
            instrument.output_off()
            print("Instrument output disabled")

        finally:
            instrument.close()

    summary = evaluate_dc_test(measurements)

    export_dc_report(measurements, summary)

    plot_dc_results(measurements, summary)


if __name__ == "__main__":
    main()
