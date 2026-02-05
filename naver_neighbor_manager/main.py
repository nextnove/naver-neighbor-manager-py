"""
N-Blog Manager Pro
네이버 블로그 이웃 관리 프로그램
"""
import sys
from PySide6.QtWidgets import QApplication
from .ui import MainWindow


def main() -> None:
    """애플리케이션 진입점"""
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()