"""Claude Monitor — widget de consumo das janelas de uso da conta Claude."""
import sys

from PySide6.QtWidgets import QApplication

from widget import MonitorWidget


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    widget = MonitorWidget()
    widget.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
