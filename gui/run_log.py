import re
import json
from typing import Any
from pathlib import Path
from typing import List
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QTableWidget, QTableWidgetItem, QHeaderView
)
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt, QTimer
from pathlib import Path

RUN_LOG_REGEX = r"runs_\d+_\d+.json"
def get_first_valid_elem(lst: List) -> Any:
    """Grabs the first non Falsey value in an array"""
    return next(item for item in lst if item)

def run_table(run_log_dir: Path) -> List[List]:
    """
    Makes a table of all available run logs in the run log directory.
    """

    run_logs = [file for file in run_log_dir.iterdir() if re.match(RUN_LOG_REGEX, file.name)]
    run_logs = sorted(run_logs, key=lambda f: f.stat().st_mtime)

    rows = [
        ["RunStart", "RunStop", "NRuns", "Module", "RB",
        "BiasVoltage", "Offset", "PowerMode", "BeamEnergy"]
    ]
    for log in run_logs:
        with open(log) as f:
            run_log = json.load(f)

        if not run_log["runs"]:
            continue

        service_hybrids = run_log["config"]["telescope_config"]["service_hybrids"]
        for sh in service_hybrids:
            # take first elem because structure is: [[],[208],[]]
            for module in sh["modules"]:
                # module = get_first_valid_elem(sh["module_select"])[0]
                run_start = run_log["runs"][0]
                run_stop = run_log["runs"][-1]
                columns = [
                    run_start["run_number"],
                    run_stop["run_number"],
                    run_stop["run_number"] - run_start["run_number"] + 1,
                    module["id"],
                    sh["rb"],
                    sh["bias_voltage"],
                    str(module["offset"]),
                    str(module["power_mode"]),
                    run_log["config"]["run_config"]["beam_energy"]
                ]
            rows.append(columns)

    for r in rows:
        print("\t".join(str(x) for x in r))
    return rows

class RunLogTableWidget(QWidget):
    def __init__(self, run_log_dir: Path):
        super().__init__()
        self.run_log_dir = run_log_dir

        self.setWindowTitle("Run Log Table")
        self.resize(900, 500)
        self.setStyleSheet("""
            QWidget {
                background-color: #232629;
                color: #f0f0f0;
            }
            QHeaderView::section {
                background-color: #31363b;
                color: #f0f0f0;
                font-weight: bold;
                font-size: 14px;
                border: 0px;
                padding: 6px;
            }
            QTableWidget {
                gridline-color: #444;
                font-size: 13px;
            }
            QTableWidget::item:selected {
                background: #007acc;
                color: #fff;
            }
        """)
        layout = QVBoxLayout(self)
        self.table = QTableWidget()
        layout.addWidget(self.table)
        self.setLayout(layout)
        self.refresh_table()

        # Add file system watcher
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_table)
        self.timer.start(5000)  # 5000 ms = 5 seconds

    def refresh_table(self):
        table_data = run_table(self.run_log_dir)
        table_data = [table_data[0]] + table_data[1:][::-1]
        self.table.clear()
        self.table.setRowCount(len(table_data) - 1)
        self.table.setColumnCount(len(table_data[0]))
        self.table.setHorizontalHeaderLabels(table_data[0])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setVerticalHeaderLabels([str(i) for i in range(len(table_data) - 1, 0, -1)])
        self.table.setStyleSheet(self.table.styleSheet() + """
            QTableWidget {
                alternate-background-color: #2d3136;
                background-color: #232629;
            }
        """)
        font = QFont()
        font.setPointSize(12)
        self.table.setFont(font)
        for row_idx, row in enumerate(table_data[1:]):
            for col_idx, value in enumerate(row):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(row_idx, col_idx, item)
