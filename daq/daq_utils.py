from pathlib import Path
from functools import wraps
from pathlib import Path
from functools import wraps
from config import TBConfig
import subprocess
from typing import List, Literal
import logging
import matplotlib.pyplot as plt
import mplhep as hep
plt.style.use(hep.style.CMS)
import sys
import json
from hv_supply import HVParser, HVError
from datetime import datetime
import time

def is_beam_on(option: str) -> bool:
    """
    This is scuffed but whatever, forces the selection of y or abort.
    """
    switcher = {
        'y': lambda: print("Beam is on!"),
        'abort': lambda: sys.exit("CMON MAN! Aborting test beam run...")
    }
    if isinstance(option, str):
        option = option.strip().lower()
    func = switcher.get(option, None)
    if func:
        func()
        return True
    elif func is None:
        return False
    else:
        print("Invalid option. Please enter 'y' or 'abort'.")
        return False

def ensure_path_exists(func):
    @wraps(func)
    def wrapper(path: Path, *args, **kwargs):
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(exist_ok=True)
        return func(path, *args, **kwargs)
    return wrapper

def get_run_number(run_number_path: Path):
    with open(run_number_path, 'r') as file:
        run_number = file.read().strip()
    return int(run_number)

def set_run_number(run_number_path: Path, run: int):
    with open(run_number_path, 'w') as file:
        file.write(str(run))

def run_log_update(run: int, tb_config: TBConfig, etl_telescope, start_time: datetime):
    log = {
        'run_number': run,
        'finish_time': datetime.now().isoformat(),
        'start_time': start_time.isoformat(),
    }    
    for sh in tb_config.telescope_config.service_hybrids:
        if sh.HV_log_path is None:
            logging.warning("HV log path not supplied in config, skipping bias and leakage current logging")
            continue
        hv_parser = HVParser(sh.HV_log_path, reading_timeout_limit=120)
        for mod_config in sh.modules:
            try:
                log[f"module_{mod_config.id}_bias_voltage"]    = hv_parser.get_last_VMon_reading(sh.HV_channel)
            except HVError as e:
                logging.error(f"HV READING FAILED for Bias Voltage -> Check logging on HV supply: {e}")

            try:
                log[f"module_{mod_config.id}_leakage_current"] = hv_parser.get_last_IMon_reading(sh.HV_channel)
            except HVError as e:
                logging.error(f"HV READING FAILED for Leakage Current -> Check logging on HV supply: {e}")

    logging.info("logging etroc temperatures")
    for etroc in etl_telescope.connected_etrocs:
        logging.info(f"checking etroc, {etroc.chip_id}")
        try:
            log[f"module_{etroc.module_id}_chip_{etroc.chip_id}_temperature"] = etroc.read_temp(mode='VOLT') #adc readout
        except:
            logging.error("Failed to read out etroc temperature")
    
    # Read, update, and write run log
    with open(tb_config.active_run_log, 'r+') as f:
        run_group_log = json.load(f)
        if 'runs' in run_group_log:
            run_group_log['runs'].append(log)
            f.seek(0)
            json.dump(run_group_log, f, indent=4)
            f.truncate()
        else:
            logging.error("Run log corrupted during runs, lost the 'runs' key, skipping logging...")

class RunDaqStreamPY:
    """Runs the daq_stream.py script in a safe pythonic manner"""
    def __init__(self, tb_config: TBConfig, daq_dir: Path):
        self.tb_config = tb_config
        self.telescope_config = self.tb_config.telescope_config
        self.kcu_ip_address = self.telescope_config.kcu_ip_address
        self.rbs = [sh.rb for sh in self.telescope_config.service_hybrids]
        self.stream_daq_process = None

        # Paths
        self.daq_dir = daq_dir
        if not self.daq_dir.is_dir():
            raise ValueError(f"This {self.daq_dir} was not found or is not a directory.")
        
        self.static_dir              = self.daq_dir / Path('static')
        self.daq_stream_path         = self.daq_dir / Path("daq_stream.py")
        self.run_number_path         = self.static_dir / Path('next_run_number.txt')
        self.start_acquiring_path = self.static_dir / Path('start_acquiring.txt')
        self.binary_dir = self.tb_config.etroc_binary_data_directory

        self.is_rb_ready_paths = [self.static_dir/Path(f'is_rb_{rb}_ready.txt') for rb in self.rbs]

        self.mode: Literal["event_cnt", "lock"] = tb_config.telescope_config.daq_stream_mode
        self.ext_l1a: bool = tb_config.telescope_config.daq_ext_l1a

    # These are so the flags are always set to false when entering and exiting!
    def __enter__(self):
        # Start all statuses to False
        self.start_acquiring = False
        for is_rb_ready_path in self.is_rb_ready_paths:
            self.set_status(is_rb_ready_path, False)
        return self
    
    def __exit__(self, exc_type, exc_value, traceback):
        # Return all statuses to False
        self.start_acquiring = False
        for is_rb_ready_path in self.is_rb_ready_paths:
            self.set_status(is_rb_ready_path, False)

        # this makse sure to kill the process if a bug happens!    
        if self.stream_daq_process is not None: # hand checked this becomes None once completed
            self.stream_daq_process.kill()

    @property
    def stream_daq_command(self) -> List[str]:
        command = ['python', str(self.daq_stream_path), 
            '--l1a_rate', '0', 
            '--kcu', str(self.kcu_ip_address), 
            '--rb', ",".join(map(str,self.rbs)),
            '--run', str(get_run_number(self.run_number_path)), 
            '--lock', str(self.start_acquiring_path) if self.mode == "lock" else self.mode, # lock waits for scope to be ready
            '--binary_dir', str(self.binary_dir),
            '--daq_static_dir', str(self.static_dir),
            '--n_events', str(self.tb_config.telescope_config.daq_n_events)
        ] 
        if self.ext_l1a:
            command.append('--ext_l1a')
        print("executing kcu daq stream with command:")
        print(command)
        return command

    def execute_python_subprocess(self) -> None:
        """Launch the daq_stream.py which streams the data from the KCU."""
        self.stream_daq_process = subprocess.Popen(self.stream_daq_command) 
        time.sleep(10) # meant to reflect the sleep in autopilot.sh

    def wait_til_done(self) -> None:
        if self.stream_daq_process is not None: #just in case
            logging.info("Waiting for daq stream process to finish...")
            self.stream_daq_process.wait()
            logging.info("daq stream finished")
        else:
            logging.warning("DAQ stream subprocess completed or never started")

    @property
    def start_acquiring(self) -> bool:
        return self.get_status(self.start_acquiring_path)
    @start_acquiring.setter
    def start_acquiring(self, status: bool):
        daq_stream_message = f"Releasing daq streams" if status else "Closing daq streams"
        logging.info(daq_stream_message + f"based on scope is acquiring status: {status}")
        self._start_acquiring = self.set_status(self.start_acquiring_path, status)

    @staticmethod
    @ensure_path_exists
    def get_status(path: Path) -> bool:
        with open(path) as file:
            status = file.read().strip()
        if status == "":
            raise ValueError("No status, is an empty string, please start it in the False state, by typing False into the text file.")
        elif status not in ["True", "False"]:
            raise ValueError(f"Status (your_status=\"{status}\") was found to not be \"True\" or \"False\", please check code that sets the status here and in .")
        print(f"Getting status {status} of path {path}")
        return status == "True"
    
    @staticmethod
    @ensure_path_exists
    def set_status(path: Path, status: bool):
        with open(path, "w") as f:
            value = "True" if status else "False"
            f.write(value)
            f.truncate()
        print(f"Setting status {status} of path {path}")
        return value == "True"

    @property
    def rbs_are_ready(self) -> bool:
        rbs_are_ready = all(self.get_status(p) for p in self.is_rb_ready_paths)

        if rbs_are_ready:
            logging.info("All streams in daq_stream.py are initialized, waiting for scope acquisition!")
        
        return rbs_are_ready
    
