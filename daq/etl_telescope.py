try:
    from config import TelescopeConfig, ServiceHybridConfig, ModuleConfig
except ImportError:
    raise ImportError("Please run setup.sh for the test beam in order to set up the pathing correctly :)")

import sys
# This is very important, sometimes the python path gets confused
for py_path in sys.path:
    if "module_test_sw" in py_path and "ETL_TestingDAQ" not in py_path:
        print("COME ON MAN!!! the wrong module_test_sw was in there! Removed it for you :P")
        sys.path.remove("/home/etl/Test_Stand/module_test_sw")

from module_test_sw.tamalero.KCU import KCU
from module_test_sw.tamalero.ETROC import ETROC
from module_test_sw.tamalero.Module import Module
from module_test_sw.tamalero.ReadoutBoard import ReadoutBoard
from module_test_sw.tamalero.FIFO import FIFO
from module_test_sw.tamalero.DataFrame import DataFrame
from module_test_sw.tamalero import utils
from typing import List, Dict, Union
import sys
import logging
import hist
from hist import Hist
import mplhep as hep
import matplotlib.pyplot as plt
import numpy as np
plt.style.use(hep.style.CMS)
import sys
from pathlib import Path
import time

def pixel_heatmap(matrix: np.ndarray, output_path: Path, title:str=None) -> None:
    """
    Plots 16x16 array
    """
    fig, ax = plt.subplots(1, 1, figsize=(12, 12))
    cax = ax.matshow(matrix)
    ax.set_ylabel(r'$Row$')
    ax.set_xlabel(r'$Column$')
    fig.colorbar(cax, ax=ax)
    ax.set_title(title, fontsize=20)

    for (row, col), weight in np.ndenumerate(matrix.tolist()):
        # x = col, y = row
        plt.text(col, row, f'{int(weight)}', ha='center', va='center', color='black' , fontsize="xx-small")
    fig.savefig(output_path)
    fig.clear()

def generate_histplot_fig(axis, array):
    h = Hist(axis).fill(array)
    fig = plt.figure()
    hep.histplot(h)
    plt.grid()
    return fig, h


def noise_width_histogram(array: np.ndarray, output_path: Path) -> None:
    axis = hist.axis.Integer(0, 12, name="noise width", flow=True)
    fig, h = generate_histplot_fig(axis, array)
    plt.title(f"Noise Width, N={h.sum()}, mu={np.mean(array):.1f}±{np.std(array):.2f}")
    fig.savefig(output_path)
    fig.clear()

def baseline_histogram(array: np.ndarray, output_path: Path) -> None:
    axis = hist.axis.Regular(100,200, 700, name="baseline", flow=True)
    fig, h = generate_histplot_fig(axis, array)
    plt.title(f"Baseline, N={h.sum()}, mu={np.mean(array):.1f}±{np.std(array):.2f}")
    fig.savefig(output_path)
    fig.clear()

logger = logging.getLogger(__name__)
class ETL_Telescope:
    def __init__(self, telescope_config: TelescopeConfig):
        self.config = telescope_config
        self.kcu: KCU = utils.get_kcu(self.config.kcu_ip_address, control_hub=True, verbose=True)
        if (self.kcu == 0):
            # if not basic connection was established the get_kcu function returns 0
            # this would cause the RB init to fail.
            sys.exit(1)
        # check that the KCU is actually connected
        data = 0xabcd1234
        self.kcu.write_node("LOOPBACK.LOOPBACK", data)
        if (data != self.kcu.read_node("LOOPBACK.LOOPBACK")):
            logger.error("No communications with KCU105... quitting")
            sys.exit(1)
        else:
            logger.info("Successful Test Communication with KCU!!")
        self.readout_boards: Dict[int,ReadoutBoard] = {}
        self.connected_etrocs = []
        self.thresholds = {}
        self.power_up()

    def power_up(self) -> None :
        """
        General power up sequence for test beams. 
        No test beam specific configuration is done here, 
        it just connects to FE and ensures communication.
        """
        for sh_config in self.config.service_hybrids:
            rb = self.connect_readout_board(sh_config)
            logger.info("--------------")
            rb.VTRX.get_version()
            logger.info(f"VTRX+ Info for RB {rb.rb}")
            logger.info(f"Version {rb.VTRX.ver}")
            logger.info("status at power up:")
            rb.VTRX.status()
            logger.info("--------------")

            rb.DAQ_LPGBT.read_adcs()
            self.connect_modules(sh_config)

            self.test_rb_daq(rb)
        input("Turn on HV")
        utils.header(configured=all(rb.configured for rb in self.readout_boards.values()))

    def connect_readout_board(self, sh_config: ServiceHybridConfig) -> ReadoutBoard:
        rb = ReadoutBoard(
            rb      = sh_config.rb, 
            trigger = True, 
            kcu     = self.kcu, 
            config  = sh_config.readout_board_config, 
            verbose = True
        )
        self.readout_boards[sh_config.rb] = rb
        print('Identified RB version: ' + str(rb.ver))
        return rb
    
    def connect_modules(self, sh_config: ServiceHybridConfig):
        readout_board = self.readout_boards[sh_config.rb]

        #if sh_config.external_vref:
        #    con = input('Turn VREF on now. Is it done? [y]/[n]')
        #    if not con=='y':
        #        raise InterruptedError("Invalid input, please allow: yes")

        logger.info(f"Connecting modules...  {sh_config.moduleids}")
        readout_board.connect_modules(
            moduleids = sh_config.moduleids, 
            hard_reset = True, 
            ext_vref = sh_config.external_vref)
        readout_board.MUX64.read_channels()
        for pos, mod in enumerate(readout_board.modules):
            readout_board.select_module(pos) # this needed?
            mod.show_status()
            if mod.connected and mod.id == 0:
                raise ValueError("You have a module connected without providing its id, please add to the config -> telescope_config -> service_hyrbid -> module_select ")

            for etroc in mod.ETROCs:
                if not etroc.is_connected():
                    continue
                self.connected_etrocs.append(etroc)
    
        if not any(mod.connected for mod in readout_board.modules):
            raise ConnectionError("No modules connected, aborting...")
        
        readout_board.deselect_modules()

    @property
    def rbs(self) -> List[int]:
        return list(self.readout_boards.keys())

    def test_rb_daq(self, rb: ReadoutBoard):
        df = DataFrame("ETROC2")
        fifo = FIFO(rb)
        fifo.send_l1a(1)
        fifo.reset()
        for mod in rb.modules:
            for etroc in mod.ETROCs:
                etroc.reset() # soft reset on fast commands
        logger.info(f"🏭 Producing some test data on RB={rb.rb}")
        fifo.send_l1a(10)
        logger.info(f"📫 Data in FIFO {rb.rb}:")

        for x in fifo.pretty_read(df):
            logger.info(x)
            break

    #################################################################
    ####################### NON POWER UP ############################
    #################################################################

    def configure_etrocs(self, reuse_thresholds_run_log:dict=None):
        """
        Configures all etrocs for the test beam for per etroc configuration 
        see _configure_etroc as this just loops through all the etroc and ensuring correct communication standards are taken
        """
        l1a_delay = self.config.l1a_delay
        if self.in_self_trig_mode:
            # turn all off before setting
            for i in range(5):
                self.kcu.write_node(f"READOUT_BOARD_{i}.TRIG_DLY_SEL", 0)
                # self.kcu.write_node(f"READOUT_BOARD_{i}.TRIG_LOCAL_ONLY", 1) # DEFAULT IS 1!!!!!!!!!!!! READ THIS !!!!!!!!!!!!
            self.kcu.write_node(f"READOUT_BOARD_{self.self_trig_rb.rb}.TRIG_DLY_SEL", 0)
            # self.kcu.write_node(f"READOUT_BOARD_{self.self_trig_rb.rb}.TRIG_LOCAL_ONLY", 0)

        modules = []
        for readout_board, sh_config in zip(self.readout_boards.values(), self.config.service_hybrids):
            readout_board.disable_MUX64()
            for slot, mod in enumerate(readout_board.modules):
                readout_board.select_module(slot)
                mod_config = sh_config.get_module_by_slot(slot)
                if mod_config is None:
                    continue
                modules.append(mod)
                if not mod.connected:
                    logger.info(f"Module {mod.id} is not connected!")
                    continue
                if mod_config.id != mod.id:
                    raise ValueError("Incorrect mapping between module config and module in tamalero based on moduleid. This needs to be debugged!")
                else:
                    logger.info(f"******Module {mod.id} is connected******")
                for pos, etroc in enumerate(mod.ETROCs):
                    if not etroc.is_connected():
                        continue
                    logger.info(f"Found ETROC connected in position {pos}")
                    if pos not in mod_config.etroc_positions: # i check already that the positions 
                        self.disable_etroc(etroc)
                        print("disabling etroc in position ", pos)
                        continue
                    if sh_config.rb != 0:
                        self._configure_etroc(
                            etroc = etroc,
                            position = pos,
                            module_config = mod_config,
                            module = mod,
                            l1a_delay = l1a_delay + 1,
                            reuse_thresholds_run_log=reuse_thresholds_run_log
                        )

                    else:
                        #self.disable_pixel(etroc, row=12, col=15)
                        #self.disable_pixel(etroc, row=15, col=12)
                        self._configure_etroc(
                            etroc = etroc,
                            position = pos,
                            module_config = mod_config,
                            module = mod,
                            l1a_delay = l1a_delay,
                            reuse_thresholds_run_log=reuse_thresholds_run_log
                        )
                        #self.disable_pixel(etroc, row=12, col=15)

                    readout_board.self_trig_refresh() # clears KCU registers always good to do for every rb
                    if sh_config.self_triggering:
                        etroc.configure_self_trig(refresh_self_trig=True)


        if not any(mod.connected for mod in modules):
            raise ConnectionError("No modules connected, aborting...")
        
    def disable_etroc(self, etroc: ETROC):
        etroc.disable_data_readout(broadcast=True)
        etroc.disable_trigger_readout(broadcast=True)

    def _configure_etroc(self, etroc: ETROC, position: int, module_config: ModuleConfig, module: Module, l1a_delay: int, reuse_thresholds_run_log:dict=None):
        """
        Helper function, should not be used on its own, make sure to do rb.select_module if this is used.
        """
        if not etroc.is_connected():
            logger.info(f"ETROC {etroc.chip_no} is not connected for module={module.id}!")
            return
        
        logger.info(f"Configuring ETROC {etroc.chip_no} (position {position} on module {module.id})")
        logger.info(f"Power modes = {module_config.power_mode} in position {position}")
        etroc.set_power_mode(module_config.power_mode[position])
        etroc.wr_reg("workMode", 0, broadcast=True)
        print("setting delay!", l1a_delay)
        etroc.set_L1Adelay(delay=l1a_delay, broadcast=True)
        
        thresholds_key = f"rb_{etroc.rb.rb}_module_{etroc.module_id}_etroc_{etroc.chip_no}"
        
        if not module_config.reuse_thresholds[position]:
            logger.info(f"Running threshold scan for ETROC {etroc.chip_no}")
            baseline, noise_width = etroc.run_threshold_scan(offset=module_config.offset[position])
            self.thresholds[thresholds_key] = {
                "noise_width": noise_width.tolist(),
                "baseline": baseline.tolist()
            }
            logger.info(f"{baseline=}")
            logger.info(f"{noise_width=}")
        else:
            logger.info(f"Reusing thresholds for ETROC {etroc.chip_no}")
            if not "thresholds" in reuse_thresholds_run_log:
                raise KeyError(f"Cannot reuse thresholds since there is no thresholds key in the run_log={reuse_thresholds_run_log}")
            all_thresholds = reuse_thresholds_run_log["thresholds"]
            if not all_thresholds:
                raise ValueError("You selected to reuse thresholds but none exist in the last run log.")
            elif thresholds_key not in all_thresholds:
                raise KeyError(f"The last run log did not contain {thresholds_key}")
            
            thresholds = all_thresholds[thresholds_key]
            self.thresholds[thresholds_key] = thresholds
            logger.critical(f"Reusing thresholds: BL={np.mean(thresholds['baseline'])}, NW={np.mean(thresholds['noise_width'])}")
            for row in range(16):
                for col in range(16):
                    thresh = int(thresholds["baseline"][row][col]) + module_config.offset[position] 
                    if thresh > 1023:
                        thresh = 1023
                    etroc.wr_reg("DAC", thresh, row=row, col=col)
            
        # Enable data readout after calibration
        etroc.enable_data_readout(broadcast=True)


    def plot_etroc_thresholds(self, threshold_dir: Path, threshold_file_prefix: str = ''):
        """
        Plots all etroc thresholds
        """
        for etroc_name, etroc_thresh in self.thresholds.items():
            noisewidth, baseline = np.array(etroc_thresh["noise_width"]), np.array(etroc_thresh["baseline"])
            pixel_heatmap(
                baseline,
                threshold_dir / f"{threshold_file_prefix}baseline_{etroc_name}.png",
                title = f"Baseline"
            )
            pixel_heatmap(
                noisewidth,
                threshold_dir / f"{threshold_file_prefix}noise_width_{etroc_name}.png",
                title = f"Noise Width"
            )
            noise_width_histogram(
                noisewidth.flatten(),
                threshold_dir / f"{threshold_file_prefix}noise_width_{etroc_name}_histogram.png"
            )
            baseline_histogram(
                baseline.flatten(),
                threshold_dir / f"{threshold_file_prefix}baseline_{etroc_name}_histogram.png"
            )

    def test_self_trigger(self, etroc: ETROC):
        """
        Test self trigger with charge injection
        """
        rb = self.self_trig_rb
        self.clear_event_cnt()

        df = DataFrame()
        fifo = FIFO(rb=rb)
        fifo.reset()
        delay = 10
        i = 0
        j = 0
        L1Adelay = self.config.l1a_delay
        q = 25
        etroc.QInj_set(q, delay, L1Adelay, row=i, col=j, broadcast = False)

        rb.self_trig_start()
        print("Sending Pulse, current event count: ", self.kcu.read_node(f'READOUT_BOARD_{rb.rb}.EVENT_CNT').value())

        for i in range(10):
            print("sending pulse", i)
            self.kcu.write_node(f"READOUT_BOARD_{rb.rb}.QINJ_PULSE", 1)
            print(self.kcu.read_node(f'READOUT_BOARD_{rb.rb}.EVENT_CNT').value(), 'events detected.')
            time.sleep(0.5)

        rb.self_trig_stop()
        self.clear_event_cnt()

        etroc.enable_data_readout(broadcast=True)#enable data readout
        etroc.disable_QInj(broadcast=True)       # disable charge injection
        etroc.set_L1Adelay(delay=L1Adelay, broadcast=True)#Change L1A delay
        etroc.enable_trigger_readout(broadcast=True) #enable trigger

    def clear_event_cnt(self):
        for sh in self.config.service_hybrids:
            self.kcu.write_node(f'READOUT_BOARD_{sh.rb}.EVENT_CNT_RESET', 1)
            time.sleep(0.01)
            self.kcu.write_node(f'READOUT_BOARD_{sh.rb}.EVENT_CNT_RESET', 0)
            time.sleep(0.01)

    @property
    def self_trig_rb_number(self) -> Union[None, int]:
        for sh in self.config.service_hybrids:
            if sh.self_triggering:
                return sh.rb

    @property
    def in_self_trig_mode(self) -> bool:
        return isinstance(self.self_trig_rb_number, int)
    
    @property
    def self_trig_rb(self) -> ReadoutBoard:
        """
        Get the rb that is selected for self triggering in the config
        """
        if not self.in_self_trig_mode:
            raise ValueError("You've chosen this method despite not selecting a rb for self triggering in the config.")
        return self.readout_boards[self.self_trig_rb_number]


    def disable_pixel(self, etroc: ETROC, row:int=0, col:int=0):
        print(f"Disabling Pixel: {row=}, {col=}")
        etroc.wr_reg('Bypass_THCal', 1, row=row, col=col)
        etroc.wr_reg("disDataReadout", 0x1, row=row, col=col) # Daniel = 0x0
        etroc.wr_reg("disTrigPath", 0x1, row=row, col=col) # New (24/03/2025)
        etroc.wr_reg("enable_TDC", 0x0, row=row, col=col) # New (24/03/2025)
        etroc.wr_reg("DAC", 1023, row=row, col=col) # New (24/03/2025)
        etroc.wr_reg("TH_offset", 63, row=row, col=col) # New (24/03/2025)
