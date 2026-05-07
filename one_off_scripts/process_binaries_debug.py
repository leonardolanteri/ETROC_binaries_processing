"""
Decodes the ETROC and Oscilliscope binary

Simple processing routine that uses multiprocessing
Please watch this video if you are new to multiprocessing:
https://www.youtube.com/watch?v=X7vBbelRXn0 
"""
from lecroy_binary_decoder import LecroyReader
from etroc_binary_decoder_debug import converter, root_dumper

import logging
import time
from multiprocessing import Pool
from pathlib import Path
from typing import List
import awkward as ak
import uproot
import json
import traceback
from config import TBConfig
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

    if len(etroc_data) != len(mcp_waveform.x):
        print(f"ETROC Data ({etroc_binary_paths}) has different length than mcp waveform: {len(etroc_data)} vs {len(mcp_waveform.x)}")
        return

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
    parser.add_argument('--run_stop',  type=int, help='Last run number to reprocess')
    parser.add_argument('--mcp_chnl', type=int, help="MCP channel number")
    parser.add_argument('--clock_chnl', type=int, help="Clock channel number")
    parser.add_argument('--rb0',  action="store_true", help='Is it for rb = 0?')
    parser.add_argument('--rb1',  action="store_true", help='Is it for rb = 1?')
    parser.add_argument('--rb2',  action="store_true", help='Is it for rb = 2?')
    parser.add_argument('--processes', type=int, default=3, help='Number of multiprocesses to spawn')
    parser.add_argument('--overwrite', action="store_true", help='Will overwrite any already merged files. Otherwise it skips them.')
    args = parser.parse_args()

    rbs = []
    if args.rb0:
        rbs.append(0)
    if args.rb1:
        rbs.append(1)
    if args.rb2:
        rbs.append(2)
    if not rbs:
        raise ValueError("You need to select what rbs was part of your run.")
    ######################################################################################
    ############################  CHANGE THESE FOR PROCESSING  ###########################
    ######################################################################################
    input("Make sure you selected the right rbs, check the arguments.")
    # INPUT RAW DIR
    ETROC_BINARY_DIR = Path("/home/etl/DESY_APRIL_TEST_BEAM/etroc_binaries")
    # SCOPE_BINARY_DIR = Path("/media/etl/Storage/DESY_April_2025/scope_binary")
    SCOPE_BINARY_DIR = Path("/home/etl/Test_Stand/daq/LecroyMount")

    # OUTPUT DIR
    OUTPUT_BASE_DIR = Path("/media/etl/Storage/DESY_April_2025_Reprocess")
    OUTPUT_MERGED = OUTPUT_BASE_DIR / "merging"
    OUTPUT_ETROC =  OUTPUT_BASE_DIR / "etroc_binaries"
    OUTPUT_SCOPE =  OUTPUT_BASE_DIR / "scope_binaries"

    # FILE FORMATS
    trace_path  = lambda chnl, run: SCOPE_BINARY_DIR/Path(f"C{chnl}--Trace{run}.trc")
    etroc_path  = lambda run, rb: ETROC_BINARY_DIR /Path(f"output_run_{run}_rb{rb}.dat")
    output_path = lambda run: OUTPUT_MERGED/Path(f"run_{run}.root")

    ######################################################################################
    ######################################################################################
    ######################################################################################

    def consolidate_acquisition_task(run):
        if output_path(run).is_file() and not args.overwrite:
            logger.info(f"The file: {output_path(run)}, is already created.")
            return "skipped"
        logger.info(f'Consolidating run: {run}')

        etroc_binary_paths = [etroc_path(run,rb) for rb in rbs]
        mcp_binary_path    = trace_path(args.mcp_chnl, run)
        clock_binary_path  = trace_path(args.clock_chnl, run)
        if not mcp_binary_path.is_file():
            logger.error(f"MCP File does not exist for {run} at {mcp_binary_path}")
            return "skipped"
        if not clock_binary_path.is_file():
            logger.error(f"Clock binary file does not exist for {run} at {clock_binary_path}")
            return "skipped"
        for ep in etroc_binary_paths:
            if not ep.is_file():
                logger.error(f"ETROC File does not exist for {run} at {ep}")
                return "skipped"
            
        try:
            consolidate_acquisition(
                output_path(run),
                etroc_binary_paths = etroc_binary_paths,
                mcp_binary_path = mcp_binary_path,
                clock_binary_path = clock_binary_path,
            )

            # do the moving
            for epath in etroc_binary_paths:
                shutil.copy(
                    str(epath),
                    str(OUTPUT_ETROC / epath.name)
                )
            shutil.copy(str(mcp_binary_path), str(OUTPUT_SCOPE / mcp_binary_path.name))
            shutil.copy(str(clock_binary_path), str(OUTPUT_SCOPE / mcp_binary_path.name))
        except Exception as e:
            logger.error(f"AN ERROR HAS OCCURED DURING CONVERSION for RUN {run}!: {e}")
            logger.error(traceback.format_exc())
            return "skipped"
        return "success"

    t_consolidated = time.perf_counter()
    with Pool(processes=args.processes) as pool:
        results = pool.imap_unordered(
            consolidate_acquisition_task, range(args.run_start, args.run_stop + 1)
        )
        for i,_ in enumerate(results):
            print(i)
            pass

    logger.info(f"COMPLETED IN: {(time.perf_counter()-t_consolidated):.2f} seconds")

