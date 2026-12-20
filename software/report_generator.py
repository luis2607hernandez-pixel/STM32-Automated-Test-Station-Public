
import pandas as pd
import numpy as np

from pathlib import Path
from datetime import datetime

from openpyxl.styles import (
    Font,
    PatternFill,
    Alignment
)

from openpyxl.utils import get_column_letter


def generate_reports(
    report,
    resistance,
    capacitance,
    shunt_r,
    amplitude,
    offset,
    output_directory="Test_Reports"
):

    # ======================================
    # CREATE REPORT DIRECTORY
    # ======================================

    output_path = Path(output_directory)

    output_path.mkdir(
        parents=True,
        exist_ok=True
    )

    now = datetime.now()

    timestamp = now.strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    base_name = f"RC_Test_{timestamp}"

    csv_path = output_path / (
        base_name + ".csv"
    )

    excel_path = output_path / (
        base_name + ".xlsx"
    )

    # ======================================
    # MEASUREMENT DATA
    # ======================================

    measurement_rows = []

    for measurement in report["measurements"]:

        row = measurement.copy()

        # Excel does not support complex numbers
        row.pop("impedance", None)

        measurement_rows.append(row)

    measurements_df = pd.DataFrame(
        measurement_rows
    )

    # ======================================
    # SUMMARY DATA
    # ======================================

    summary_data = [
        ("Test Name", "RC Frequency Response"),
        ("Test Date", now.strftime("%Y-%m-%d")),
        ("Test Time", now.strftime("%H:%M:%S")),
        ("Resistance (Ohm)", resistance),
        ("Capacitance (uF)", capacitance * 1e6),
        ("Shunt Resistance (Ohm)", shunt_r),
        ("Stimulus Amplitude (Vpeak)", amplitude),
        ("Stimulus Offset (V)", offset),
        ("Total Frequency Points", report["total_points"]),
        ("Passed Points", report["passed_points"]),
        ("Failed Points", report["failed_points"]),
        ("Invalid Points", report["invalid_points"]),
        ("Theoretical Cutoff (Hz)", report["theoretical_cutoff"]),
        ("Measured Cutoff (Hz)", report["measured_cutoff"]),
        ("Cutoff Error (%)", report["cutoff_error_pct"]),
        (
            "Estimated Capacitance (uF)",
            report["estimated_capacitance"] * 1e6
        ),
        ("Cutoff Result", report["cutoff_result"]),
        ("Overall Result", report["overall_result"]),
        ("Calibration Status", "Prototype - Not Validated"),
        ("Test Limits Status", "Development Limits")
    ]

    summary_df = pd.DataFrame(
        summary_data,
        columns=["Parameter", "Value"]
    )

    # ======================================
    # ERROR STATISTICS
    # ======================================

    statistics_rows = []

    for parameter, stats in report["statistics"].items():

        statistics_rows.append({
            "Parameter": parameter,
            "Mean Error": stats["mean_error"],
            "Maximum Absolute Error": stats["max_error"],
            "RMS Error": stats["rms_error"],
            "Worst Frequency (Hz)": stats["worst_frequency"],
            "Acceptance Limit": stats["limit"],
            "Result": stats["result"]
        })

    statistics_df = pd.DataFrame(
        statistics_rows
    )

    # ======================================
    # TEST LIMITS
    # ======================================

    limits_df = pd.DataFrame([
        {
            "Parameter": parameter,
            "Absolute Error Limit": limit
        }

        for parameter, limit
        in report["limits"].items()
    ])

    # ======================================
    # EXPORT CSV
    # ======================================

    measurements_df.to_csv(
        csv_path,
        index=False,
        float_format="%.6f"
    )

    # ======================================
    # EXPORT EXCEL
    # ======================================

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

        statistics_df.to_excel(
            writer,
            sheet_name="Error Statistics",
            index=False
        )

        limits_df.to_excel(
            writer,
            sheet_name="Test Limits",
            index=False
        )

        # ==================================
        # EXCEL FORMATTING
        # ==================================

        for sheet in writer.book.worksheets:

            sheet.freeze_panes = "A2"

            sheet.auto_filter.ref = sheet.dimensions

            # Format column headers
            for cell in sheet[1]:

                cell.fill = PatternFill(
                    "solid",
                    fgColor="17365D"
                )

                cell.font = Font(
                    color="FFFFFF",
                    bold=True
                )

                cell.alignment = Alignment(
                    horizontal="center"
                )

            # Format measurement values
            for row in sheet.iter_rows(min_row=2):

                for cell in row:

                    if isinstance(cell.value, float):
                        cell.number_format = "0.0000"

                    if cell.value == "PASS":

                        cell.fill = PatternFill(
                            "solid",
                            fgColor="C6EFCE"
                        )

                        cell.font = Font(
                            color="006100",
                            bold=True
                        )

                    elif cell.value == "FAIL":

                        cell.fill = PatternFill(
                            "solid",
                            fgColor="FFC7CE"
                        )

                        cell.font = Font(
                            color="9C0006",
                            bold=True
                        )

                    elif cell.value == "INVALID":

                        cell.fill = PatternFill(
                            "solid",
                            fgColor="FFEB9C"
                        )

                        cell.font = Font(
                            color="9C6500",
                            bold=True
                        )

            # Automatically adjust column widths
            for column in sheet.columns:

                max_length = max(
                    len(str(cell.value))
                    if cell.value is not None
                    else 0

                    for cell in column
                )

                column_letter = get_column_letter(
                    column[0].column
                )

                sheet.column_dimensions[
                    column_letter
                ].width = min(max_length + 4, 45)

    # ======================================
    # CONFIRM REPORT GENERATION
    # ======================================

    print("\n" + "=" * 60)
    print("TEST REPORTS GENERATED")
    print("=" * 60)

    print(f"CSV: {csv_path.resolve()}")
    print(f"Excel: {excel_path.resolve()}")

    return csv_path, excel_path
