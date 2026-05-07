import sys
# This is very important, sometimes the python path gets confused
for py_path in sys.path:
    if "module_test_sw" in py_path and "ETL_TestingDAQ" not in py_path:
        print("COME ON MAN!!! the wrong module_test_sw was in there! Removed it for you :P")
        sys.path.remove("/home/etl/Test_Stand/module_test_sw")

from pathlib import Path
from etl_telescope import ETL_Telescope
from lecroy_controller import LecroyController as Lecroy
from config import load_config
from hv_supply import HVParser, HVError
from pathlib import Path
import json
import time
from datetime import datetime
import logging
from rich.logging import RichHandler
import matplotlib.pyplot as plt
import mplhep as hep
plt.style.use(hep.style.CMS)
import daq_utils
import terminal_ui

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(message)s',
                    datefmt='%Y-%m-%d %H:%M:%S',
                    handlers=[RichHandler()])
logging.getLogger('lecroy_controller').setLevel(logging.INFO)
logging.getLogger('etl_telescope').setLevel(logging.INFO)
logging.getLogger('terminal_ui').setLevel(logging.INFO)

################################################################################################################################
#####################################-------------TEST BEAM ROUTINE-------------################################################
################################################################################################################################

# LOAD THE CONFIG
tb_config = load_config()
logging.info("RUNNING CONFIG:")

tb_config, reuse_thresholds_run_log = terminal_ui.init_config(tb_config)

telescope_config = tb_config.telescope_config
scope_config = tb_config.oscilloscope
project_dir = tb_config.project_directory

# GET RUN NUMBERS
daq_dir = project_dir / Path('daq')
run_number_path = daq_dir/Path('static/next_run_number.txt')
run_start = daq_utils.get_run_number(run_number_path)
num_runs = tb_config.run_config.num_runs
run_stop = run_start + num_runs - 1 

##### Initialize Run Log #######################
run_log_dir = tb_config.run_log_directory
run_log_path = run_log_dir / Path(f"runs_{run_start}_{run_stop}.json")
tb_config.active_run_log = run_log_path
run_log = {
    "config": tb_config.model_dump(mode="json"),
    "runs": [],
    "thresholds": {}
}

########## CONFIGURE FRONT END ELECTRONICS
etl_telescope = ETL_Telescope(
    telescope_config)
etl_telescope.configure_etrocs(reuse_thresholds_run_log = reuse_thresholds_run_log)
etl_telescope.plot_etroc_thresholds(threshold_dir=run_log_dir)
run_log["thresholds"] = etl_telescope.thresholds

with open(tb_config.active_run_log, 'w') as f:
    json.dump(run_log, f, indent=4)

#################################################

# DAQ
scope_ip = scope_config.ip_address
channels = list(scope_config.channels.keys())
with Lecroy(scope_ip, active_channels=channels) as lecroy, daq_utils.RunDaqStreamPY(tb_config, daq_dir) as daq_stream:
    lecroy.setup_from_config(scope_config)

    user_input_for_watchdog_on = input("HOLD UP, is the watchdog on? If not you will need to manually merge binaries to root!")
    user_input_for_beam_on = None
    while not daq_utils.is_beam_on(user_input_for_beam_on):
        user_input_for_beam_on = input("Need somebody to turn the beam on! Is it on? (y/abort) ")

    logging.info(f"----------STARTING RUNS {run_start} TO {run_stop}----------")
    for run in range(run_start, run_start+num_runs):
        logging.info(f"::::::::::: ACQUIRING RUN {run} :::::::::::")
        start_time = datetime.now()
        # WILL STOP UNTIL daq_stream.start_acquiring is set
        daq_stream.execute_python_subprocess() 
        while not daq_stream.rbs_are_ready:
            time.sleep(5) 
        
        daq_stream.start_acquiring = True # releases daq streams
        # 6 microseconds of delay between these lines
        print("Lecroy starting acquisition (sending triggers)")
        lecroy.do_acquisition() # this hangs until acquisition is done.
        print("Lecroy finished acquisition (no triggers)")
        daq_stream.start_acquiring = False 
        time.sleep(10)# NOTE: attempt to wait for the scope to finish acquiring before saving the data
        for chnl in lecroy.active_channels:
            chnl.save(run)
        daq_stream.wait_til_done()

        # --------------------LOGGING--------------------------#
        daq_utils.run_log_update(
            run,
            tb_config,
            etl_telescope,
            start_time
        )
        #------------------------------------------------------#
        logging.info(f"::::::::::: FINISHED RUN {run} / {run_stop} :::::::::::")
        #+1 to make it the "next run number"
        daq_utils.set_run_number(run_number_path, run=run+1) 
