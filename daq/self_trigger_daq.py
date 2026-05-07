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
import uhal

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

##### CONFIGURE FRONT END ELECTRONICS ###########
print(telescope_config)
etl_telescope = ETL_Telescope(
    telescope_config)
etl_telescope.configure_etrocs(reuse_thresholds_run_log = reuse_thresholds_run_log)
etl_telescope.plot_etroc_thresholds(threshold_dir=run_log_dir)

rb = etl_telescope.self_trig_rb
for mod in rb.modules:
    if not mod.connected:
        continue
    for etroc in mod.ETROCs:
        if not etroc.is_connected():
            continue
        print("Trying self trigger on etroc: ", etroc.chip_id)
        etl_telescope.test_self_trigger(etroc)

run_log["thresholds"] = etl_telescope.thresholds

with open(tb_config.active_run_log, 'w') as f:
    json.dump(run_log, f, indent=4)

#################################################
# [(33, 0, 64), (33, 1, 8), (34, 1, 61), (34, 2, 8)]
with daq_utils.RunDaqStreamPY(tb_config, daq_dir) as daq_stream:
    user_input_for_beam_on = input("Is the beam on? (y/abort) ")
    while not daq_utils.is_beam_on(user_input_for_beam_on):
        user_input_for_beam_on = input("Need somebody to turn the beam on! Is it on? (y/abort) ")

    logging.info(f"----------STARTING RUNS {run_start} TO {run_stop}----------")
    for run in range(run_start, run_start+num_runs):
        logging.info(f"::::::::::: ACQUIRING RUN {run} :::::::::::")
        start_time = datetime.now()

        if daq_stream.mode == "event_cnt":
            # THIS IS FOR THE MODE WHERE IT WAITS FOR N NUMBER OF EVETNS
            self_trig_rb = etl_telescope.self_trig_rb.rb
            etl_telescope.kcu.write_node(f'READOUT_BOARD_{self_trig_rb}.EVENT_CNT_RESET', 1)
            time.sleep(0.01)
            etl_telescope.kcu.write_node(f'READOUT_BOARD_{self_trig_rb}.EVENT_CNT_RESET', 0)
            time.sleep(0.01)
            etl_telescope.self_trig_rb.self_trig_start()

            daq_stream.execute_python_subprocess() 
        else:
            # THIS IS FOR WAITING X NUMBER OF SECONDS
            daq_stream.execute_python_subprocess() 
            while not daq_stream.rbs_are_ready:
                time.sleep(0.5) 

            daq_stream.start_acquiring = True # releases daq streams
            # add logic to start self trigger on the rb that is self triggeering
            etl_telescope.self_trig_rb.self_trig_start()
            logging.info(f"Started acquisition {telescope_config.daq_run_time} seconds")
            time.sleep(telescope_config.daq_run_time)
            daq_stream.start_acquiring = False 
            # do we sleep here or read event cnt? or what....
        time.sleep(10)
        daq_stream.wait_til_done()
        etl_telescope.self_trig_rb.self_trig_stop()

        try:
            daq_utils.run_log_update(
                run,
                tb_config,
                etl_telescope,
                start_time
            )
        except Exception as e:
            print("logging failed...", e)
        logging.info(f"::::::::::: FINISHED RUN {run} / {run_stop} :::::::::::")
        #+1 to make it the "next run number"
        daq_utils.set_run_number(run_number_path, run=run+1) 

