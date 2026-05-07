from PyQt5.QtWidgets import QWidget, QVBoxLayout, QGridLayout, QLabel, QScrollArea
from PyQt5.QtGui import QPixmap
from PyQt5.QtCore import Qt
from pathlib import Path
from typing import List

class PngGridWidget(QWidget):
    def __init__(self, files: List[Path], parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        content = QWidget()
        grid = QGridLayout(content)

        cols = 3  # Number of columns in the grid
        for idx, png_file in enumerate(sorted(files, reverse=True)):
            row, col = divmod(idx, cols)
            pixmap = QPixmap(str(png_file)).scaled(500, 500, aspectRatioMode=1)
            img_label = QLabel()
            img_label.setPixmap(pixmap)
            img_label.setAlignment(Qt.AlignCenter)
            name_label = QLabel(png_file.name)
            name_label.setAlignment(Qt.AlignCenter)
            vbox = QVBoxLayout()
            vbox.addWidget(img_label)
            vbox.addWidget(name_label)
            cell = QWidget()
            cell.setLayout(vbox)
            grid.addWidget(cell, row, col)
        content.setLayout(grid)
        scroll.setWidget(content)
        layout.addWidget(scroll)
        self.setLayout(layout)
