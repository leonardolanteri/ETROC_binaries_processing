import sys
import re
from config import load_config

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QLabel
)

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
import matplotlib.pyplot as plt

from run_log import RunLogTableWidget
from thresholds import PngGridWidget

RUN_RANGE_REGEX = re.compile(r"runs_(\d+)_(\d+)\.json$")
RUN_DIR_REGEX   = re.compile(r"run_(\d+)$")
JSON_FILE_REGEX = re.compile(r"run_(\d+)\.json$")
TB_CONFIG = load_config()

from watchdog.observers import Observer
from hit_map3 import HitmapWidget, HitDataManager, RunDirHandler

import sys
from PyQt5.QtWidgets import QMainWindow, QApplication, QWidget, QTabWidget, QVBoxLayout, QLabel

# Creating the main window
class App(QMainWindow):
    def __init__(self):
        super().__init__()
        self.title = 'PyQt5 - QTabWidget'
        self.left = 0
        self.top = 0
        self.width = 1200
        self.height = 800
        self.setWindowTitle(self.title)
        self.setGeometry(self.left, self.top, self.width, self.height)

        self.tab_widget = MyTabWidget(self)
        self.setCentralWidget(self.tab_widget)

        self.show()

# Creating tab widgets
class MyTabWidget(QWidget):
    def __init__(self, parent):
        super(QWidget, self).__init__(parent)
        self.layout = QVBoxLayout(self)

        # Initialize tab screen
        self.tabs = QTabWidget()
        # print(TB_CONFIG.run_log_directory)
        data_mgr = HitDataManager(TB_CONFIG.run_log_directory, TB_CONFIG.monitor_directory)
        self.hit_map_tab = HitmapWidget(data_mgr)
        observer = Observer()
        handler  = RunDirHandler(data_mgr, self.hit_map_tab)
        observer.schedule(handler, str(TB_CONFIG.monitor_directory), recursive=False)
        observer.start()

        self.run_log_tab = RunLogTableWidget(TB_CONFIG.run_log_directory)

        run_logs = [p for p in TB_CONFIG.run_log_directory.iterdir() if ".png" in p.name]
        self.thresholds_tab = PngGridWidget(run_logs)
        self.hv_monitor_tab = QWidget()

        # Add tabs
        self.tabs.addTab(self.hit_map_tab, "Hit Map")
        self.tabs.addTab(self.run_log_tab, "Run Log")
        self.tabs.addTab(self.thresholds_tab, "Thresholds")
        self.tabs.addTab(self.hv_monitor_tab, "HV Monitor")

        # Add tabs to widget
        self.layout.addWidget(self.tabs)
        self.setLayout(self.layout)

if __name__ == '__main__':
    app = QApplication(sys.argv)
    ex = App()
    sys.exit(app.exec_())