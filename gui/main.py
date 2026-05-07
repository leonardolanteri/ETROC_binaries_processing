'''
Author: Naomi Gonzalez
Descrition: GUI to see cummalitive run hit map and latest sub run hitmap for each etroc chipid 
'''

import sys
import os
import re
import json
import time
import threading
import numpy as np
from pathlib import Path
from datetime import datetime

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QLabel
)
from PyQt5.QtCore import Qt

from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
import matplotlib.pyplot as plt

RUN_RANGE_REGEX = re.compile(r"runs_(\d+)_(\d+)\.json$")
RUN_DIR_REGEX   = re.compile(r"run_(\d+)$")
JSON_FILE_REGEX = re.compile(r"run_(\d+)\.json$")

class HitDataManager:
    """
    Manages cumulative and latest hit matrices per chipid for a run range.
    """
    def __init__(self, state_dir: Path, plots_root: Path):
        self.state_dir = state_dir
        self.plots_root = plots_root
        self.num1, self.num2 = self._find_run_range()
        self.cumulative = {}  # chipid -> 16x16 numpy array
        self.latest = {}      # chipid -> latest-file 16x16 array

        # Load existing runs in range
        for run_dir in sorted(self.plots_root.iterdir()):
            m = RUN_DIR_REGEX.match(run_dir.name)
            if m:
                run_num = int(m.group(1))
                if self.num1 <= run_num <= self.num2:
                    self._process_run_dir(run_dir)

    def _find_run_range(self):
        # Find latest run_<num1>_<num2>.json in state_dir
        candidates = [
            f for f in self.state_dir.iterdir()
            if RUN_RANGE_REGEX.match(f.name)
        ]
        if not candidates:
            raise FileNotFoundError(
                "No run_<num1>_<num2>.json found in state directory"
            )

        # pick the file with the most recent modification time
        newest = max(candidates, key=lambda f: f.stat().st_mtime)

        # extract n1, n2 from its filename
        m = RUN_RANGE_REGEX.match(newest.name)
        n1, n2 = map(int, m.groups())
        return n1, n2

    def _process_run_dir(self, run_dir: Path):
        # wait for JSON file
        json_path = run_dir / f"run_{run_dir.name.split('_')[1]}.json"
        if not json_path.exists():
            return
        with open(json_path) as f:
            data = json.load(f)
        # data is expected: {chipid: [[16x16 list]]}
        for chipid_str, mat in data.items():
            chipid =int(float(chipid_str))
            mat_arr = np.array(mat,dtype=np.int64)
            # cumulate
            if chipid not in self.cumulative:
                self.cumulative[chipid] = np.zeros((16,16), dtype=int)
            self.cumulative[chipid] += mat_arr
            # latest replace
            self.latest[chipid] = mat_arr

    def process_new_run(self, run_dir: Path):
        """Process a newly added run directory."""
        self._process_run_dir(run_dir)

    def save_on_exit(self):
        # write cumulative per-chip JSONs
        for chipid, mat in self.cumulative.items():
            out = self.state_dir / f"hits_{chipid}_run_{self.num1}_{self.num2}.json"
            with open(out, 'w') as f:
                json.dump({str(chipid): mat.tolist()}, f, indent=2)

    def chipids(self):
        return sorted(self.cumulative.keys())

    def get_matrices(self, chipid: int):
        # return (cumulative, latest)
        return self.cumulative.get(chipid, np.zeros((16,16), int)), self.latest.get(chipid, np.zeros((16,16), int))

class RunDirHandler(FileSystemEventHandler):
    """Watches for new run directories."""
    def __init__(self, data_mgr, gui):
        super().__init__()
        self.data_mgr = data_mgr
        self.gui = gui

    def on_created(self, event):
        # if there is a new directory matching run_<num>
        path = Path(event.src_path)
        if path.is_dir():
            m = RUN_DIR_REGEX.match(path.name)
            if m:
                run_num = int(m.group(1))
                if self.data_mgr.num1 <= run_num <= self.data_mgr.num2:
                    # wait for its JSON file
                    json_file = path / f"run_{run_num}.json"
                    # poll for appearance
                    threading.Thread(target=self._wait_and_process, args=(path,)).start()

    def _wait_and_process(self, run_dir):
        run_num = run_dir.name.split('_')[1]
        json_path = run_dir / f"run_{run_num}.json"
        while not json_path.exists():
            time.sleep(0.5)
        self.data_mgr.process_new_run(run_dir)
        # notify GUI to update
        self.gui.reload_chipids()   
        self.gui.update_plots()
        self.gui.update_last_updated()

class HitmapGUI(QMainWindow):
    def __init__(self, data_mgr):
        super().__init__()
        self.data_mgr = data_mgr
        self.setWindowTitle(f"Run {data_mgr.num1} to {data_mgr.num2}")
        self._init_ui()

    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        vlay = QVBoxLayout(central)

        # chipid selector
        htop = QHBoxLayout()
        htop.addWidget(QLabel("Select chipid:"))
        self.combo = QComboBox()
        self.combo.currentIndexChanged.connect(self.update_plots)
        htop.addWidget(self.combo, alignment=Qt.AlignLeft)
        vlay.addLayout(htop)

        # last-updated & sum display
        status = QHBoxLayout()
        self.last_update_label = QLabel("Last updated: N/A")
        status.addWidget(self.last_update_label, alignment=Qt.AlignLeft)
        self.sum_label = QLabel("Cumulative sum: 0")
        status.addWidget(self.sum_label, alignment=Qt.AlignRight)
        vlay.addLayout(status)

        # plot canvases
        self.fig_cum = plt.Figure(figsize=(4,4))
        self.ax_cum  = self.fig_cum.add_subplot(111)
        self.canvas_cum = FigureCanvas(self.fig_cum)

        self.fig_latest = plt.Figure(figsize=(4,4))
        self.ax_latest  = self.fig_latest.add_subplot(111)
        self.canvas_latest = FigureCanvas(self.fig_latest)

        hlay = QHBoxLayout()
        hlay.addWidget(self.canvas_cum)
        hlay.addWidget(self.canvas_latest)
        vlay.addLayout(hlay)

        self.reload_chipids()
        self.update_plots()
        self.update_last_updated()

    def reload_chipids(self):
        current = self.combo.currentText()
        self.combo.blockSignals(True)
        self.combo.clear()
        for cid in self.data_mgr.chipids():
            self.combo.addItem(str(cid))
        idx = max(0, self.combo.findText(current))
        self.combo.setCurrentIndex(idx)
        self.combo.blockSignals(False)

    def update_plots(self):
        cid_text = self.combo.currentText()
        if not cid_text:
            return
        cid = int(cid_text)
        cum, lat = self.data_mgr.get_matrices(cid)
        # plot cum
        self.ax_cum.clear()
        self.ax_cum.matshow(cum, cmap='viridis')
        self.ax_cum.set_title('Cumulative')
        # overlay text
        for (r,c), v in np.ndenumerate(cum):
            self.ax_cum.text(c, r, str(int(v)), ha='center', va='center', color='white', fontsize=6)
        # plot latest
        self.ax_latest.clear()
        self.ax_latest.matshow(lat, cmap='viridis')
        self.ax_latest.set_title('Latest')
        for (r,c), v in np.ndenumerate(lat):
            self.ax_latest.text(c, r, str(int(v)), ha='center', va='center', color='white', fontsize=6)

        self.canvas_cum.draw()
        self.canvas_latest.draw()

        # update cumulative sum display
        total = int(cum.sum())
        self.sum_label.setText(f"Cumulative sum: {total}")
    
    def update_last_updated(self):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.last_update_label.setText(f"Last updated: {ts}")

    def closeEvent(self, event):
        # save cumulative on exit
        self.data_mgr.save_on_exit()
        super().closeEvent(event)


def main():
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <state_dir_with_run_range_json> <plots_root_dir>")
        sys.exit(1)
    state_dir = Path(sys.argv[1])
    plots_root = Path(sys.argv[2])

    data_mgr = HitDataManager(state_dir, plots_root)

    app = QApplication(sys.argv)
    gui = HitmapGUI(data_mgr)
    gui.show()

    # start watchdog
    observer = Observer()
    handler  = RunDirHandler(data_mgr, gui)
    observer.schedule(handler, str(plots_root), recursive=False)
    observer.start()

    sys.exit(app.exec_())

if __name__ == '__main__':
    main()
