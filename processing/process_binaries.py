"""
Decodes the ETROC and Oscilliscope binary

Simple processing routine that uses multiprocessing
Please watch this video if you are new to multiprocessing:
https://www.youtube.com/watch?v=X7vBbelRXn0 
"""
from lecroy_binary_decoder import LecroyReader
from etroc_binary_decoder import converter, root_dumper

import logging
import time
from multiprocessing import Pool
from pathlib import Path
from typing import List
import awkward as ak
import uproot
import json
import traceback
import shutil
import re
import logging
logger = logging.getLogger(__name__)

def consolidate_acquisition(output_file_path: str, etroc_binary_paths: List[str]=None, mcp_binary_path: str=None, clock_binary_path: str=None):
    logging.info(f"Consolidating to file: {output_file_path}")
    t_file_reads = time.perf_counter()
    mcp_waveform = LecroyReader(mcp_binary_path)
    clock_waveform = LecroyReader(clock_binary_path)
    etroc_unpacked_data = converter(etroc_binary_paths, skip_trigger_check=True)
    etroc_data = root_dumper(etroc_unpacked_data) # root dumper name is due to history 
    if etroc_data is None:
        print(f"no etroc data from {etroc_binary_paths}")
        return
    logger.debug(f"LOADING FILES TOOK {(time.perf_counter()-t_file_reads):.2f} seconds")

    oscillicsope_waveforms = {
        'mcp_volts': mcp_waveform.y,
        'mcp_seconds': mcp_waveform.x,
        'clock_volts': clock_waveform.y,
        'clock_seconds': clock_waveform.x,
    } 
    etroc_data = dict(zip(ak.fields(etroc_data), ak.unzip(etroc_data)))

    t_write_files = time.perf_counter()

    # with open(run_log_path, "r") as f:
    #     run_log = json.load(f)

    with uproot.recreate(output_file_path) as output:
        # Store Merged data
        etroc_data.update(oscillicsope_waveforms) #oscillicsope_waveforms | etroc_data
        output["pulse"] = etroc_data

        # Store Run Log Makes book keeping more annoying...
        # output["run_log"] = json.dumps(run_log)
        # logger.debug(f"THIS IS THE RUN LOG: {run_log}")
        N_events_etroc = len(etroc_data['event'])
        N_events_scope = len(oscillicsope_waveforms['mcp_volts'])
        if N_events_etroc != N_events_scope:
            logger.error(f"The length of the branches doesn't match for run: {output_file_path}, {N_events_etroc} vs {N_events_scope}")
    
    logger.debug(f"WRITE FILE TOOK {(time.perf_counter()-t_write_files):.2f} seconds")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Process ETROC and Oscilloscope binaries.")
    parser.add_argument('--run_start', type=int, help='First run number to reprocess')
    parser.add_argument('--run_stop', type=int, help='Last run number to reprocess')
    parser.add_argument('--overwrite', action="store_true", help='Will overwrite any already merged files. Otherwise it skips them.')
    args = parser.parse_args()

    from config import load_config
    from run_number import extract_run_number
    # Configure the logger
    logging.basicConfig(
        level=logging.INFO,  # Set the logging level
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",  # Define the log format
    )
    tb_config = load_config()

    etroc_binary_dir = tb_config.etroc_binary_data_directory
    scope_binary_dir = tb_config.scope_binary_data_directory

    merged_archive_dir = tb_config.final_merged_dir
    scope_archive_dir = tb_config.final_scope_binary_dir
    etroc_archive_dir = tb_config.final_etroc_binary_dir

    # FILE FORMATS
    mcp_filename  = lambda run: Path(f"C{ tb_config.oscilloscope.mcp_channel_number}--Trace{run}.trc")
    clock_filename = lambda run: Path(f"C{ tb_config.oscilloscope.clock_channel_number}--Trace{run}.trc")
    etroc_filename  = lambda run, rb: Path(f"output_run_{run}_rb{rb}.dat")
    merged_filename = lambda run, rb: Path(f"run_{run}_rb{rb}.root")

    logging.info(f"Looking through the scope directory of {len(list(scope_binary_dir.iterdir()))}")
    for scope_file in scope_binary_dir.iterdir():
        logging.debug(f"Using scope file for matching: {scope_file}")
        run = extract_run_number(scope_file, rf"C{tb_config.oscilloscope.mcp_channel_number}--Trace(\d+).trc")
        if not run:
            logging.debug("skipping, run did not match")
            continue

        if args.run_start and run < args.run_start:
            logging.debug(f"Skippinig {run=} as it is less than {args.run_start}")
            continue

        if run >= args.run_stop:
            logging.info(f"Stopping at {run=}")
            break
        
        logging.info(f"Trying {run=}")
        for rb in tb_config.telescope_config.rbs:
            merged_file = merged_archive_dir / merged_filename(run, rb)
            if merged_file.is_file() and not args.overwrite:
                logging.info(f"Skipping already merged run={merged_file}")
                continue

            etroc_binary_path  = etroc_binary_dir / etroc_filename(run, rb)
            mcp_binary_path    = scope_binary_dir / mcp_filename(run)
            clock_binary_path  = scope_binary_dir / clock_filename(run)

            if not clock_binary_path.is_file():
                logging.warning(f"Clock file does not exist, {clock_binary_path}")
                continue
            if not mcp_binary_path.is_file():
                logging.warning(f"MCP file does not exist, {mcp_binary_path}")
                continue       
            if not etroc_binary_path.is_file():
                logging.warning(f"ETROC file does not exist, {clock_binary_path}")
                continue

            try:
                consolidate_acquisition(
                    merged_archive_dir / merged_filename(run, rb),
                    etroc_binary_paths = [etroc_binary_path],
                    mcp_binary_path = mcp_binary_path,
                    clock_binary_path = clock_binary_path,
                )
                logging.info(f"Consolidated {run=}")
                shutil.copy(
                    str(etroc_binary_path),
                    str(etroc_archive_dir / etroc_binary_path.name)
                )
                logging.info(f"Moved all files to archive for {run=}")
            except Exception as e:
                logging.error(f"Merging failed: {e}")
        shutil.copy(str(mcp_binary_path), str(scope_archive_dir / mcp_binary_path.name))
        shutil.copy(str(clock_binary_path), str(scope_archive_dir / clock_binary_path.name))

