# STM32-Automated-Test-Station
STM32-based automated electrical measurement system featuring DC, AC, and frequency response analysis, a Python GUI, and automated test reporting.

## Project Overview

This personal engineering project was developed to automate the characterization of passive electrical circuits using programmable DC and AC stimuli. The system generates test signals, acquires voltage and current measurements, calculates electrical parameters, evaluates configurable acceptance limits, and exports test reports.

The prototype uses an STM32 NUCLEO-G474RE development board and a custom breadboard analog front end, controlled through a Python graphical user interface (GUI).

## Key Features

- Programmable DC voltage and sinusoidal AC stimulus generation.
- Timer-triggered 12-bit ADC and DAC operation using DMA.
- Three-channel voltage and current-sense acquisition at up to 100 kS/s per channel (configured maximum).
- Shunt-based current measurement with differential amplification.
- Automated DC voltage sweeps and I-V characterization.
- AC waveform analysis, RMS measurements, phase shift, and complex impedance estimation.
- Frequency sweeps from 10 Hz to 1 kHz with Bode plots and cutoff frequency estimation.
- Configurable PASS/FAIL criteria and CSV/Excel report generation.
- Python GUI with background test execution, progress monitoring, and cancellation.

## System Architecture

```mermaid
flowchart TD
    PC[Python GUI and Test Automation] <-->|UART over ST-LINK USB| MCU[STM32G474RE]
    MCU --> DAC[12-bit DAC and DMA]
    DAC --> BUF[Op-Amp Voltage Buffer]
    BUF --> DUT[Device Under Test]
    DUT --> SHUNT[1 Ohm Current Shunt]
    SHUNT --> AMP[Current Sense Amplifier]
    BUF --> ADC[Three-Channel ADC and DMA]
    DUT --> ADC
    AMP --> ADC
    ADC --> MCU
    PC --> REPORT[CSV and Excel Reports]
```

## Hardware Design

The analog front end was designed and simulated in LTspice before being implemented on a breadboard.

| Component | Description |
| --- | --- |
| STM32 NUCLEO-G474RE | Signal generation, acquisition, and embedded control |
| TLV9062IDR | Dual rail-to-rail operational amplifier |
| UT5-1RB3 | 1 Ω precision current-sense resistor |
| Passive components | Biasing, amplification, and ADC input filtering |
| Breadboard | Prototype circuit assembly |

One amplifier channel buffers the DAC output, while the other amplifies the voltage across the low-side current shunt with a nominal gain of 100 V/V. A mid-supply reference biases the current measurement signal within the ADC input range.

The three ADC channels measure the stimulus voltage (VIN), DUT output voltage (VOUT), and amplified current-sense voltage (VSENSE).

See the [hardware folder](hardware/) for the schematic, simulation files, and bill of materials.

## Embedded Firmware

The firmware was developed in C using STM32CubeIDE and STM32 HAL libraries.

- TIM6 provides a common trigger for DAC updates and ADC scan sequences.
- DAC DMA transfers waveform samples from a lookup table.
- ADC DMA captures interleaved measurements from three input channels.
- AC captures contain 1,000 samples per channel over 10 waveform periods.
- A UART command interface supports remote configuration and data acquisition at 115200 baud.
- Captured data is transferred to the host computer after acquisition.

| Command | Function |
| --- | --- |
| `*IDN?` | Identify instrument |
| `MODE DC` / `MODE AC` | Select operating mode |
| `VOLT 2.0` | Set DC stimulus to 2 V |
| `FREQ 500` | Set AC frequency to 500 Hz |
| `AMPL 0.5` | Set AC peak amplitude |
| `OFFSET 1.5` | Set AC DC offset |
| `OUTPUT ON` / `OUTPUT OFF` | Enable stimulus or command zero output |
| `MEAS:DC?` | Acquire DC measurements |
| `CAPTURE` | Acquire AC waveforms |
| `STATUS?` | Query instrument configuration |

## Software and Test Capabilities

The desktop application was developed in Python using PySide6, NumPy, Matplotlib, PySerial, and data-processing libraries.

### DC Characterization

Automates programmable voltage sweeps, measures voltage and current, calculates input power, estimates DUT resistance using linear regression, and evaluates measurement errors against configurable limits.

![DC characterization](images/DC_Test.png)

### AC Waveform Analysis

Captures voltage and current waveforms and calculates frequency, peak-to-peak voltage, RMS values, gain, phase shift, and complex impedance using FFT and sinusoidal least-squares phasor estimation.

![AC waveform analysis](images/AC_Test.png)

### Frequency Response and Impedance Analysis

Automates frequency sweeps and compares measured RC circuit behavior with theoretical magnitude, phase, and impedance. The software estimates the cutoff frequency and evaluates results against configurable development limits.

![Frequency response](images/RC_Frequency_Sweep.png)

![Impedance analysis](images/Impedance_analysis.png)

### Automated Test Reporting

DC and frequency sweep tests generate CSV and formatted Excel reports containing measurements, configuration, error analysis, and PASS/FAIL results. AC waveform captures can also be exported.

[View sample test results](sample_results/)

## Measurement Principles

The current is estimated from the amplified shunt voltage:

$$I = \frac{V_{sense}-V_{offset}}{G R_{shunt}}$$

Voltage transfer gain and complex input impedance are calculated from the fundamental-frequency phasors:

$$H(j\omega)=\frac{\tilde V_{out}}{\tilde V_{in}}$$

$$Z(j\omega)=\frac{\tilde V_{in}}{\tilde I}$$

The measured input impedance includes the series current shunt. For the RC low-pass test configuration, the theoretical pole frequency is:

$$f_c=\frac{1}{2\pi(R+R_{shunt})C}$$

## Prototype Specifications

| Parameter | Specification |
| --- | --- |
| Microcontroller | STM32G474RE |
| ADC / DAC resolution | 12-bit |
| ADC channels | 3, sequential scan |
| Maximum configured AC sample rate | 100 kS/s per channel |
| AC frequency range | 10 Hz–1 kHz |
| Programmable DC voltage | 0–3 V |
| AC capture length | 1,000 samples per channel |
| Current shunt | 1 Ω |
| Nominal current amplifier gain | 100 V/V |
| Serial communication | UART, 115200 baud |
| Report formats | CSV, XLSX |

## Repository Structure

```text
STM32-Automated-Test-Station/
├── firmware/          # STM32CubeIDE project
├── software/          # Python GUI and test automation
├── hardware/          # Schematics, LTspice files, and BOM
├── images/            # Project screenshots and photographs
├── sample_results/    # Example measurement reports
├── .gitignore
└── README.md
```

## Getting Started

### Firmware

Open the firmware project in STM32CubeIDE, build it, and program the NUCLEO-G474RE using its onboard ST-LINK interface. Assemble the analog front end according to the hardware schematic before connecting a supported passive DUT.

### Python Application

From the repository root, install the Python dependencies and launch the application:

```powershell
cd software
py -m pip install -r requirements.txt
py main.py
```

Connect the Nucleo board via USB, select the corresponding virtual COM port in the GUI, and connect to the instrument. Select the appropriate test tab and configure the DUT and test parameters.

## Engineering Challenges and Limitations

This project is a functional engineering prototype, not a calibrated laboratory instrument. Measurement accuracy is affected by amplifier offset, component tolerances, ADC resolution, noise, and acquisition timing. Sequential ADC sampling and DAC settling can introduce phase measurement errors, particularly at higher frequencies.

The platform is intended only for low-voltage passive circuits stimulated by its own DAC. It is not designed to measure external voltage sources. The output-off command requests zero voltage rather than physically disconnecting the DUT.

Future improvements include independent voltage and current calibration, phase characterization, improved analog filtering, and a dedicated PCB implementation.

## Technologies and Tools

**Hardware:** STM32G474RE, operational amplifiers, current sensing, analog signal conditioning  
**Firmware:** Embedded C, STM32CubeIDE, HAL, ADC, DAC, DMA, timers, UART  
**Software:** Python, PySide6, NumPy, SciPy, Matplotlib, Pandas, PySerial, OpenPyXL  
**Engineering:** LTspice, circuit simulation, signal processing, automated testing, data analysis, Git

## Author

Luis Hernandez Baez

Electrical Engineering Graduate | Engineering Technician at EIG Hubbell

Personal engineering project focused on instrumentation, embedded systems, and automated electrical testing.
