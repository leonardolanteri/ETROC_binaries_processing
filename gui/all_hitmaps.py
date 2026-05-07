"""
Engineer: Naomi Gonzalez
Description: This script processes ROOT files in a given directory, generating hitmaps for each chipid
"""

import json
import threading
import queue
import time
from pathlib import Path
import argparse

import numpy as np
import uproot
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

STATE_FILE = "hitmap_state.json"
BATCH_SIZE  = 1000   # both commit interval and snapshot interval

class StateManager:
    def __init__(self, state_path: Path):
        self.path = state_path
        self._lock = threading.Lock()
        if self.path.exists():
            with open(self.path, "r") as f:
                self.state = json.load(f)
        else:
            # state has per-file last_event, plus global chipid matrices
            self.state = {
                "files": {},    # filename -> {"last_event": int}
                "chipids": {}   # chipid (str) -> 16x16 list-of-lists
            }

    def get_file_offset(self, filename):
        return self.state["files"].get(filename, {}).get("last_event", 0)

    def set_file_offset(self, filename, offset):
        with self._lock:
            self.state["files"].setdefault(filename, {})["last_event"] = offset

    def get_chip_matrix(self, chipid: int):
        cid = str(chipid)
        if cid not in self.state["chipids"]:
            # initialize 16×16 zeros
            self.state["chipids"][cid] = [[0]*16 for _ in range(16)]
        return self.state["chipids"][cid]

    def save(self):
        with self._lock:
            tmp = self.path.with_suffix(".tmp")
            with open(tmp, "w") as f:
                json.dump(self.state, f, indent=2)
            tmp.replace(self.path)


class Worker(threading.Thread):
    def __init__(self, work_queue: queue.Queue, state: StateManager, out_dir: Path, batch_size: int):
        super().__init__(daemon=True)
        self.q = work_queue
        self.state = state
        self.out_dir = out_dir
        self.batch_size = batch_size

    def run(self):
        while True:
            item = self.q.get()
            if item is None:
                break
            self.process_file(item)
            self.q.task_done()

    def process_file(self, path: Path):
        fname = path.name
        last_offset = self.state.get_file_offset(fname)
        tree = uproot.open(str(path))["pulse"]
        total = tree.num_entries
        events = tree.arrays(["chipid","row","col"], library="np", entry_start=last_offset)
        batch_count = 0

        for idx, (cids, rows, cols) in enumerate(zip(*events), start=last_offset):
            # cids is array of all chipids in event idx, same for rows, cols
            for cid, r, c in zip(cids, rows, cols):
                mat = self.state.get_chip_matrix(int(cid))
                mat[r][c] += 1
            batch_count += 1

            # every batch_size events, snapshot + commit
            if batch_count >= self.batch_size:
                self.snapshot(idx + 1)
                self.state.set_file_offset(fname, idx + 1)
                self.state.save()
                batch_count = 0

        # final snapshot + commit
        self.snapshot(total)
        self.state.set_file_offset(fname, total)
        self.state.save()

    def snapshot(self, upto_event: int):
        """For each chipid in state, produce a hitmap PNG."""
        for cid, mat in self.state.state["chipids"].items():
            fig, ax = plt.subplots(figsize=(6,6))
            arr = np.array(mat)
            cax = ax.matshow(arr, cmap="viridis")
            for (r, c), val in np.ndenumerate(arr):
                ax.text(c, r, str(int(val)), ha="center", va="center", color="white", fontsize=8)
            ax.set_title(f"Chip {cid} hits up to event {upto_event}")
            ax.set_xlabel("Column"); ax.set_ylabel("Row")
            fig.colorbar(cax, ax=ax)
            out = self.out_dir / f"chip_{cid}_hitmap_up_to_{upto_event}.png"
            fig.savefig(out)
            plt.close(fig)


def producer_thread(dir_to_watch: Path, forced_file: Path, q: queue.Queue):
    if forced_file:
        q.put(forced_file)
    else:
        for f in dir_to_watch.glob("*.root"):
            q.put(f)
    # signal end
    q.put(None)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", help="Directory of ROOT files")
    p.add_argument("--file",     help="Only process this one file")
    p.add_argument("--state",    default=STATE_FILE)
    p.add_argument("--outdir",   default=".")
    p.add_argument("--batch",    type=int, default=BATCH_SIZE,
                   help="Events per incremental snapshot & state commit")
    args = p.parse_args()

    work_q = queue.Queue()
    state = StateManager(Path(args.state))
    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    # start consumer
    worker = Worker(work_q, state, outdir, args.batch)
    worker.start()

    # start producer
    producer_thread(Path(args.directory), Path(args.file) if args.file else None, work_q)

    work_q.join()
    worker.join()

if __name__ == "__main__":
    main()
