import sys
from PyQt5.QtWidgets import QApplication, QLabel, QWidget, QVBoxLayout, QPushButton
from PyQt5.QtCore import Qt, QPoint, QTimer

from live_cc import get_live_text


class Overlay(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("AutoSub Overlay")
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setGeometry(300, 200, 600, 150)

        self.label = QLabel("Waiting for subtitles...")
        self.label.setStyleSheet("""
            QLabel {
                color: white;
                font-size: 24px;
                background-color: rgba(0, 0, 0, 160);
                padding: 15px;
                border-radius: 10px;
            }
        """)

        self.btn = QPushButton("Close")
        self.btn.setStyleSheet("""
            QPushButton {
                color: white;
                background-color: rgba(200, 50, 50, 180);
                border: none;
                padding: 8px 16px;
                border-radius: 5px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: rgba(220, 70, 70, 220);
            }
        """)
        self.btn.clicked.connect(self.close)

        layout = QVBoxLayout()
        layout.addWidget(self.label)
        layout.addWidget(self.btn)
        self.setLayout(layout)

        self.oldPos = self.pos()

        # Poll for live captions every 3.5 seconds
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_cc)
        self.timer.start(3500)

    def mousePressEvent(self, event):
        self.oldPos = event.globalPos()

    def mouseMoveEvent(self, event):
        delta = event.globalPos() - self.oldPos
        self.move(self.pos() + delta)
        self.oldPos = event.globalPos()

    def update_cc(self):
        try:
            text = get_live_text()
            if text:
                self.label.setText(text)
        except Exception as e:
            self.label.setText(f"[Error: {e}]")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    overlay = Overlay()
    overlay.show()
    sys.exit(app.exec_())
