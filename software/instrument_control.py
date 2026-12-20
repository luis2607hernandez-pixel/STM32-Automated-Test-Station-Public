
import serial
import serial.tools.list_ports
import numpy as np
import time


class STM32Instrument:

    def identify(self):
        return self.query("*IDN?")

    def get_mode(self):
        return self.query("MODE?")

    def get_output_state(self):
        return self.query("OUTPUT?")


    def __init__(self, port, baudrate=115200):

        self.ser = serial.Serial(
            port,
            baudrate,
            timeout=1
        )

        time.sleep(1)

        self.ser.write(b"\r")
        self.ser.flush()

        time.sleep(0.2)

        self.ser.reset_input_buffer()
        self.ser.reset_output_buffer()

        print(f"Connected to {port}")

    def send_command(self, command):

        message = (command.strip() + "\r").encode("ascii")

        print(f"TX: {message!r}")

        self.ser.write(message)
        self.ser.flush()

    def read_response(self, timeout=5):

        start = time.monotonic()

        while time.monotonic() - start < timeout:

            line = self.ser.readline().decode(
                "utf-8",
                errors="ignore"
            ).strip()

            if line:
                return line

        raise TimeoutError("STM32 response timeout")

    def query(self, command):

        self.send_command(command)
        return self.read_response()

    def ping(self):

        response = self.query("PING")

        if response != "PONG":
            raise RuntimeError(response)

        print("STM32 communication verified")

    def set_frequency(self, frequency):

        response = self.query(
            f"FREQ {frequency}"
        )

        if response != "OK":
            raise RuntimeError(response)

        print(f"Frequency set to {frequency} Hz")

    def set_amplitude(self, amplitude):

        response = self.query(
            f"AMPL {amplitude}"
        )

        if response != "OK":
            raise RuntimeError(response)

        print(f"Amplitude set to {amplitude} V")

    def set_offset(self, offset):

        response = self.query(
            f"OFFSET {offset}"
        )

        if response != "OK":
            raise RuntimeError(response)

        print(f"Offset set to {offset} V")

    def get_status(self):

        return self.query("STATUS?")
    

    def set_mode(self, mode):
        mode = mode.upper()

        if mode not in ("DC", "AC"):
            raise ValueError("Mode must be DC or AC")

        response = self.query(f"MODE {mode}")

        if response != "OK":
            raise RuntimeError(response)

        print(f"Mode set to {mode}")

    def set_dc_voltage(self, voltage):
        response = self.query(f"VOLT {voltage:.4f}")

        if response != "OK":
            raise RuntimeError(response)

        print(f"DC voltage set to {voltage:.3f} V")

    def output_on(self):
        response = self.query("OUTPUT ON")

        if response != "OK":
            raise RuntimeError(response)

    def output_off(self):
        response = self.query("OUTPUT OFF")

        if response != "OK":
            raise RuntimeError(response)

    def measure_dc(self):
        response = self.query("MEAS:DC?")

        if response.startswith("ERROR"):
            raise RuntimeError(response)

        measurements = {}

        for item in response.split(","):
            key, value = item.split("=", 1)
            measurements[key.strip()] = float(value)

        return measurements


    def capture(self):

        self.send_command("CAPTURE")

        data = []
        capturing = False

        start = time.monotonic()

        while time.monotonic() - start < 30:

            line = self.ser.readline().decode(
                "utf-8",
                errors="ignore"
            ).strip()

            if line.startswith("ERROR") or \
               line.startswith("CAPTURE_ERROR"):

                raise RuntimeError(line)

            if line == "BEGIN_CAPTURE":

                capturing = True
                data = []

                print("Receiving capture...")

                continue

            if line == "END_CAPTURE" and capturing:

                if len(data) != 1000:

                    raise ValueError(
                        f"Expected 1000 samples, "
                        f"received {len(data)}"
                    )

                print(
                    f"Capture complete: "
                    f"{len(data)} samples"
                )

                return np.array(data)

            if capturing:

                try:

                    values = [
                        float(x)
                        for x in line.split(",")
                    ]

                    if len(values) == 5:
                        data.append(values)

                except ValueError:
                    continue

        raise TimeoutError("Capture timed out")
    


    def close(self):

        self.ser.close()
        print("Serial connection closed")


if __name__ == "__main__":

    import matplotlib.pyplot as plt

    instrument = STM32Instrument("COM6")

    try:

        instrument.ping()

        instrument.set_frequency(500)
        instrument.set_amplitude(0.5)
        instrument.set_offset(1.5)

        print("\nINSTRUMENT STATUS")
        print(instrument.get_status())

        time.sleep(0.2)

        data = instrument.capture()

        time_ms = data[:, 0] / 1000
        vin = data[:, 1]
        vout = data[:, 2]
        current = data[:, 4]

        fig, axes = plt.subplots(
            2, 1,
            figsize=(12, 7),
            sharex=True
        )

        fig.suptitle(
            "STM32 Programmable Measurement System"
        )

        axes[0].plot(time_ms, vin, label="VIN")
        axes[0].plot(time_ms, vout, label="VOUT")

        axes[0].set_ylabel("Voltage (V)")
        axes[0].legend()
        axes[0].grid(True)

        axes[1].plot(
            time_ms,
            current,
            label="Current",
            color="green"
        )

        axes[1].set_ylabel("Current (mA)")
        axes[1].set_xlabel("Time (ms)")
        axes[1].legend()
        axes[1].grid(True)

        plt.tight_layout()
        plt.show()

    finally:

        instrument.close()
