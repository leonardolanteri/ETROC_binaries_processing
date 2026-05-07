import logging
from os import environ
from pathlib import Path
import re
import shutil
import subprocess
from typing import Set, Union, List

from config import load_config
from plots import Clock_trace_generator, MCP_trace_generator, etroc_binary_monitor, TBplot
from process_binaries import consolidate_acquisition
from run_number import (extract_run_number, find_file_by_run_number, 
                        get_all_run_numbers)
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer
from watchdog.observers.polling import PollingObserver
from cernbox_api import CERNBoxAPI
from rich.logging import RichHandler
import time
import traceback
import json
from config import TBConfig

CONFIG = load_config()
# Dirs n Paths
ETROC_BINARY_DIR = CONFIG.etroc_binary_data_directory
SCOPE_BINARY_DIR =  CONFIG.scope_binary_data_directory
RUN_NUMBER_PATH = CONFIG.project_directory / 'daq/static/next_run_number.txt'

# Regular Expressions / File matching
SCOPE_TRC_FILE_REGEX = r"C(\d+)--Trace(\d+).trc"
MCP_FILENAME_REGEX = rf"C{CONFIG.oscilloscope.mcp_channel_number}--Trace(\d+).trc"
CLOCK_FILENAME_REGEX = rf"C{CONFIG.oscilloscope.clock_channel_number}--Trace(\d+).trc"
MERGED_FILENAME_REGEX = r"run_(\d+)_rb\d+.root"
MERGED_FILENAME = lambda run_number, rb: f"run_{run_number}_rb{rb}.root"
ETROC_FILENAME_REGEX_FUNC = lambda rb: rf"output_run_(\d+)_rb{rb}.dat"
ETROC_ANY_RB_REGEX = r"output_run_(\d+)_rb\d+.dat"
RUN_LOG_REGEX = r"runs_(\d+)_(\d+).json"

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(message)s',
                    datefmt='%Y-%m-%d %H:%M:%S',
                    handlers=[RichHandler()])
logging.getLogger("plots").setLevel(logging.INFO)
logging.getLogger("process_binaries").setLevel(logging.INFO)
logging.getLogger("run_number").setLevel(logging.INFO)

def get_run_log(run_number:int) -> Union[Path, None]:
    for run_log_path in CONFIG.run_log_directory.iterdir():
        run_log_match = re.match(RUN_LOG_REGEX, run_log_path.name)
        logging.debug(f"filepath: {run_log_path.name} and regex: {RUN_LOG_REGEX}, match: {run_log_match}")
        if not run_log_match:
            continue
        else:
            logging.debug(f"regex passed: {run_log_path}")
        run_start, run_stop = map(int, run_log_match.groups())
        logging.debug(f"run_start <= run_number <= run_stop is {run_start <= run_number <= run_stop}")
        if run_start <= run_number <= run_stop: #and (num_runs - 1) == (run_stop-run_start)
            # below is to reload num runs since the num runs can be changed when starting a run
            with open(run_log_path) as f:
                raw_log = json.load(f)
                if 'config' not in raw_log:
                    raise KeyError("Run log has no config")
                tb_config = TBConfig.model_validate(raw_log['config'])
                num_runs = tb_config.run_config.num_runs

            if (num_runs - 1) == (run_stop-run_start):
                logging.debug(f"*****WE MATCHED**** {run_number} at {run_log_path}")
                return run_log_path 
            else:
                logging.debug(f"Run log not found by checking: \
                                {run_start=}<={run_number=}<={run_stop} and {num_runs=}-1 == ({run_stop-run_start})")           

def get_unmerged_runs(merged_root_dir: Path) -> Set:
    """
    Finds unmerged runs by comparing run numbers between trace files and etroc binaries
    """
    merged_runs = get_all_run_numbers(
        merged_root_dir,
        MERGED_FILENAME_REGEX
    )

    all_runs = set()
    all_runs |= get_all_run_numbers(SCOPE_BINARY_DIR, MCP_FILENAME_REGEX)
    all_runs |= get_all_run_numbers(SCOPE_BINARY_DIR, CLOCK_FILENAME_REGEX)

    etroc_runs = set()
    for rb in CONFIG.telescope_config.rbs:
        # need to use "&" bec if there were any runs with not all rbs binary data
        etroc_runs &= get_all_run_numbers(
            ETROC_BINARY_DIR, ETROC_FILENAME_REGEX_FUNC(rb))
    all_runs |= etroc_runs
    return all_runs - merged_runs


def print_run_number(run_number: int) -> None:
    print("\n")
    logging.info(f"###############################")
    logging.info(f"######     MERGING RUN   ######")
    logging.info(f"######        {run_number}     ######")
    logging.info(f"###############################")
    print("\n")

def extract_event_run_number(file_path, reg_expressions: List[str]) -> Union[int, None]:
    """Extracts run number from file path, returning first match in the reg expressions"""
    for reg_exp in reg_expressions:
        event_run_number = extract_run_number(file_path, reg_exp, force_file_exist=False)
        if event_run_number is not None:
            return event_run_number

############################################################################################
############################# WATCHDOG EVENT HANDLERS ######################################
############################################################################################

class MergeToRootHandler(FileSystemEventHandler):
    def on_created(self, event):
        total_merge_time = time.perf_counter()
        if event.src_path.endswith(".yaml"):
            logging.info(f"DAQ made internal log at {event.src_path}")
            return
        event_file_path = Path(event.src_path)
        if not event_file_path.exists():
            logging.debug(f"Probably merged file was already created so this file has been moved: {event_file_path}")
            return
        if event_file_path.is_dir():
            logging.warning(f"File path is a directory. {event_file_path}")
            return
        
        etroc_regs = [ETROC_FILENAME_REGEX_FUNC(rb) for rb in CONFIG.telescope_config.rbs]
        scope_regs = [CLOCK_FILENAME_REGEX, MCP_FILENAME_REGEX]

        ##################### Get run number from event
        event_run_number = extract_event_run_number(event_file_path, etroc_regs+scope_regs)
        if event_run_number is None:
            logging.warning(f"UNABLE TO MATCH RUN RUMBER FOR: {event_file_path}")
            return

        ###################### Check we have all binary files
        # Check if we have all required binaries: etroc(s), mcp and clock
        found_etroc_binaries = [find_file_by_run_number(ETROC_BINARY_DIR, event_run_number, reg) 
                                for reg in etroc_regs]
        found_mcp_binary   = find_file_by_run_number(SCOPE_BINARY_DIR, event_run_number, MCP_FILENAME_REGEX)
        found_clock_binary = find_file_by_run_number(SCOPE_BINARY_DIR, event_run_number, CLOCK_FILENAME_REGEX)

        found_binaries = found_etroc_binaries + [found_mcp_binary] + [found_clock_binary]
        num_found_files = len([i for i in found_binaries if i is not None])
        num_needed_files = len(found_binaries)
        logging.info(
            f"[MERGE PROGRESS {num_found_files}/{num_needed_files}]: EVENT TRIGGERED BY {event_file_path.name}"
        )
        if not all(found_binaries):
            return
        
        ######################### Get Run log
        run_log = get_run_log(event_run_number)
        if run_log is None:
            logging.error(f"NOT MERGING RUN {event_run_number}: Run log not found")
            return
        
        logging.info(print_run_number(event_run_number))
        ##################################################################################
        merged_paths = [CONFIG.final_merged_dir / MERGED_FILENAME(event_run_number, rb) for rb in CONFIG.telescope_config.rbs]
        for merged_path, etroc_binary in zip(merged_paths, found_etroc_binaries):
            if merged_path.exists():
                continue
            try:
                time.sleep(1.5) # this is to give time for the files to move over before trying to read them
                consolidate_acquisition(
                    merged_path,
                    etroc_binary_paths=[str(etroc_binary)],
                    mcp_binary_path=str(found_mcp_binary),
                    clock_binary_path=str(found_clock_binary),
                )
            except Exception as e:
                logging.error(f"Merging failed, probably due to inconsistent number of runs: {e}")
                return
            shutil.move(
                str(etroc_binary),
                str(CONFIG.final_etroc_binary_dir)
            )
        shutil.move(str(found_mcp_binary), str(CONFIG.final_scope_binary_dir))
        shutil.move(str(found_clock_binary), str(CONFIG.final_scope_binary_dir))
        logging.info(f"[TOTAL MERGE TIME 🕒] {time.perf_counter()-total_merge_time}")

class ArchiveWatcherHandler(FileSystemEventHandler):
    def on_created(self, event):
        file_path = Path(event.src_path)
        logging.info(f"[ARCHIVED 💿]: {file_path.name}")

        try:
            processors = [
                (MERGED_FILENAME_REGEX, lambda run_number, out_dir: TBplot(file_path).etroc_hitmap(output_directory=out_dir)),
                # (CLOCK_FILENAME_REGEX,  lambda run_number, out_dir: Clock_trace_generator(path=file_path, output_dir=out_dir, run_number=run_number)),
                (MCP_FILENAME_REGEX,    lambda run_number, out_dir: MCP_trace_generator(path=file_path, output_dir=out_dir, run_number=run_number)),
                (ETROC_ANY_RB_REGEX,    lambda run_number, out_dir: etroc_binary_monitor(file_path, out_dir, run_number)),
            ]
            for regex, processor in processors:
                if run_number := extract_run_number(file_path, regex):
                    output_dir = CONFIG.monitor_directory / f"run_{run_number}"
                    output_dir.mkdir(parents=True, exist_ok=True)  # Ensure directory exists
                    processor(run_number, output_dir)
                    break
            else:
                logging.warning(f"No matching regex found for {file_path.name}")
            logging.info(f"[MONITOR] Plots finished for {file_path.name} data")
        except Exception as e:
            error_msg = ''.join(traceback.format_exception(None, e, e.__traceback__))
            logging.error(f"Monitor Process failed for {file_path}: {error_msg}")

class ConfigUpdateHandler(FileSystemEventHandler):
    def __init__(self, observer):
        super(ConfigUpdateHandler).__init__()
        self.observer = observer

    def on_modified(self, event):
        logging.critical("Config updated, EXITING WATCHDOG!")
        subprocess.Popen(['notify-send', "ETL TB - CRITICAL - Config was updated, exiting watchdog"])
        self.observer.stop()

if __name__ == "__main__":
    pc_observer = PollingObserver()
    polling_observer = PollingObserver()

    merge_to_root_handler = MergeToRootHandler()

    # Display User the unmerged runs
    logging.info("========= UNMERGED RUNS =========")
    logging.info(
        sorted(get_unmerged_runs(CONFIG.final_merged_dir)))
    logging.info("=================================\n")

    pc_observer.schedule(merge_to_root_handler, ETROC_BINARY_DIR)
    polling_observer.schedule(merge_to_root_handler, SCOPE_BINARY_DIR)

    polling_observer.schedule(ArchiveWatcherHandler(), CONFIG.final_archive_directory, 
                              recursive=True)

    pc_observer.schedule(
        ConfigUpdateHandler(observer=pc_observer), 
        CONFIG.project_directory / Path("configs/active_config/"))
    
    logging.info(f"""
--------- CONFIG DIRECTORIES ---------
ETROC BINARIES = {ETROC_BINARY_DIR}
SCOPE BINARIES = {SCOPE_BINARY_DIR}
ARCHIVE        = {CONFIG.final_archive_directory}
------------------------------------------                 
""")
    
    pc_observer.start()
    polling_observer.start()
    logging.info(f"🐶 Watchdog is now monitoring directories...")

    try: # thx watchdog documentation
        while pc_observer.is_alive():
            pc_observer.join(1)
    finally:
        pc_observer.stop()
        pc_observer.join()
        polling_observer.stop()
        polling_observer.join()