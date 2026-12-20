import sys

from PySide6.QtWidgets import QApplication
from gui import AutomatedTestStation


def main():

    app = QApplication(sys.argv)

    app.setStyle("Fusion")

    window = AutomatedTestStation()

    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()