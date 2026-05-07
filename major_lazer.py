import click
import subprocess
from config import load_config
from daq.lecroy_controller import LecroyController
from daq.etl_telescope import ETL_Telescope
from processing.cernbox_api import CERNBoxAPI
from pathlib import Path
import time
import re
import json
from typing import Any
from rich.table import Table
from rich.console import Console
from processing.plots import etroc_binary_monitor

RUN_LOG_REGEX = r"runs_\d+_\d+.json"
def get_first_valid_elem(lst: list) -> Any:
    """Grabs the first non Falsey value in an array"""
    return next(item for item in lst if item)

@click.group()
def cli():
    """Main entry point for the ETL Testing DAQ tool."""
    pass

@cli.command()
def mount_scope():
    """Mount the LeCroy scope waveform directory to the PC"""
    click.echo("Mounting the LeCroy scope...")
    TB_CONFIG = load_config()
    mount_command = ["sudo", "mount", "-t", "cifs",
        f"//{TB_CONFIG.oscilloscope.ip_address}/Waveforms",
        str(TB_CONFIG.scope_binary_data_directory),
        "-o", "user=LeCroyUser,uid=etl,gid=etl,vers=2.0" # needs to be one string
    ]
    #sudo mount -t cifs //192.168.1.6/Waveforms /home/etl/Test_Stand/daq/LecroyMount -o user=LeCroyUser,uid=etl,gid=etl,vers=2.0
    print("Mounting with arguments:")
    print(mount_command)
    subprocess.run(mount_command)

@cli.command()
def rdesktop_scope():
    """Opens scope through ssh using rdesktop rdesktop """
    click.echo("Opening LeCroy scope window...")
    TB_CONFIG = load_config()
    scope_password = input("What is the password for the oscilloscope? ")
    command = ["rdesktop", "-N", "-u", "LeCroyUser", "-p",
        scope_password,
        str(TB_CONFIG.oscilloscope.ip_address),
    ]
    # rdesktop -N -u LeCroyUser -p <scope password> <scope ip>
    print("Executing:")
    print(command)
    subprocess.run(command)

@cli.command()
def init_etl():
    """Fire up the ETL Telescope with the configuration."""
    click.echo("Firing up the ETL Telescope with config...")
    TB_CONFIG = load_config()
    etl_telescope = ETL_Telescope(TB_CONFIG.telescope_config)

    # read etroc temperatures
    print("Reading etroc temperatures every 3 seconds 15 times...")
    for i in range(15):
        print(f"-----{i}-----")
        for etroc in etl_telescope.connected_etrocs:
            print("rb", etroc.rb.rb, "module", etroc.module_id, "chip_num", etroc.chip_id, "adc", etroc.read_temp(), "celcius", etroc.read_temp(mode="celcius"))
        print("\n")
        time.sleep(2)

@cli.command()
def init_scope():
    """Fire up the scope with the configuration."""
    click.echo("Firing up the scope with config...")
    TB_CONFIG = load_config()
    ip = TB_CONFIG.oscilloscope.ip_address
    channels = list(TB_CONFIG.oscilloscope.channels.keys())
    with LecroyController(ip, active_channels=channels) as lecroy:
        lecroy.setup_from_config(TB_CONFIG.oscilloscope)

@cli.group()
def log():
    """Commands related to run log"""
    pass

@log.command()
def show():
    TB_Config = load_config()

    run_log_dir = TB_Config.run_log_directory

    files = [file for file in run_log_dir.iterdir() if re.match(RUN_LOG_REGEX, file.name)]
    print("Sorting files by last modification time...")
    files = sorted(files, key=lambda f: f.stat().st_mtime)
    
    rows = []
    for file in files:
        with open(file) as f:
            run_log = json.load(f)

        if not run_log["runs"]:
            continue

        service_hybrids = run_log["config"]["telescope_config"]["service_hybrids"]
        for sh in service_hybrids:
            # take first elem because structure is: [[],[208],[]]
            module = get_first_valid_elem(sh["module_select"])[0]
            run_start = run_log["runs"][0]
            run_stop = run_log["runs"][-1]
            columns = [
                run_start["run_number"],
                run_stop["run_number"],
                run_stop["run_number"] - run_start["run_number"] + 1,
                module,
                sh["rb"],
                sh["bias_voltage"],
                sh["offset"],
                sh["power_mode"],
                run_log["config"]["run_config"]["beam_energy"]
            ]
            rows.append(columns)

    table = Table(show_header=True, header_style="bold magenta")
    headers = [
        "RunStart", "RunStop", "NRuns", "Module", "RB",
        "BiasVoltage", "Offset", "PowerMode", "BeamEnergy"
    ]
    for header in headers:
        table.add_column(header)
    print("RunStart\tRunStop\tNRuns\tModule\tRB\tBiasVoltage\tOffset\tPowerMode\tBeamEnergy")
    for row in rows:
        table.add_row(*(str(item) for item in row))
    console = Console()
    console.print(table)

    print("\nCopy-paste friendly (tab-separated):\n")
    print('\t'.join(headers))
    for row in rows:
        print('\t'.join(str(item) for item in row))
    return rows
    

@cli.group()
def backup():
    """Commands related to CERNBox backup."""
    pass

@backup.command()
@click.argument('path', required=False, default="public")
def show_remote(path):
    """Shows current directories in the CERNBox"""
    click.echo("Performing WebDAV full push...")
    cernbox = CERNBoxAPI()     

    if path != 'public':
        path = Path("public") / path
    for cernbox_dir in cernbox.fetch_remote(path):
        print(cernbox_dir)   

@backup.command()
@click.argument('local-dir', type=click.Path(exists=True, file_okay=False, dir_okay=True, path_type=Path))
@click.option('--base-remote-dir', type=click.Path(exists=False, file_okay=False, dir_okay=True, path_type=Path), default=None, help='Override the default remote directory name. Which is the final archive directory name')
def push_dir(local_dir, base_remote_dir):
    """
    Push a directory to the CERNbox, it will be based off the current final archive directory or the supplied base-remote-dir.
    You can use show_remote to find the base directory you want.
    """
    click.echo("Performing WebDAV full push...")
    TB_CONFIG = load_config()

    cernbox = CERNBoxAPI()        
    # This seems fairly robust... famous last words
    base_remote_dir = base_remote_dir if base_remote_dir else Path(TB_CONFIG.final_archive_directory.name)
    print(f"Saving to: {base_remote_dir}")
    base_remote_dirs =  list(map(Path,cernbox.fetch_remote("public")))
    if base_remote_dir not in base_remote_dirs:
        for d in base_remote_dirs:
            print(d)
        response = input("This base directory does not exist, do you wish to create it? (y/n) ")
        if response != 'y':
            return
        
    cernbox.upload(
        remote_dir = base_remote_dir / local_dir.name, 
        local_path  = local_dir
    )

def process_etroc_binary(run_num, rb, path):
    TB_CONFIG = load_config()
    
    if path:
        file_path = Path(path)
        if not run_num:
            # Try to extract run number from filename
            match = re.search(r"run_(\d+)", file_path.name)
            if match:
                run_num = int(match.group(1))
            else:
                run_num = 0
    elif run_num is not None and rb is not None:
        filename = f"output_run_{run_num}_rb{rb}.dat"
        file_path = TB_CONFIG.etroc_binary_data_directory / filename
        if not file_path.exists():
            file_path = TB_CONFIG.final_etroc_binary_dir / filename
            if not file_path.exists():
                click.echo(f"File not found for run {run_num} and rb {rb}")
                return
    else:
        click.echo("Please provide either --run_num and --rb OR a path to the binary file.")
        return

    click.echo(f"Processing {file_path}...")
    output_dir = Path.cwd() / "results"
    output_dir.mkdir(exist_ok=True)
    
    try:
        png_path = etroc_binary_monitor(file_path, output_dir, run_num)
        if png_path:
            click.echo(f"Hitmap saved to {png_path}")
            click.echo(f"JSON data saved to {output_dir / f'run_{run_num}_etroc_binary.json'}")
    except Exception as e:
        click.echo(f"Error processing file: {e}")

@cli.group()
def etroc_binary():
    """Commands related to ETROC binary files"""
    pass

@etroc_binary.command()
@click.option('--run_num', type=int, help='Run number')
@click.option('--rb', type=int, help='Readout board number')
@click.argument('path', type=click.Path(exists=True), required=False)
def hitmap(run_num, rb, path):
    """Generates a hitmap from ETROC binary data."""
    process_etroc_binary(run_num, rb, path)

if __name__ == "__main__":
    cli()
