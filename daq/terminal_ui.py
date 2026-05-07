from rich import print
from rich.console import Group, Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.align import Align
from typing import List, Tuple
from pathlib import Path
import json
from config import TBConfig, TelescopeConfig, load_config, ModuleConfig
import logging
logger = logging.getLogger(__name__)

console = Console()

def readout_board(moduleids: List[int], rb_name:str, subtitle: str="") -> Group:
    """
    Like in the config, moduleids is something like [209,None,None]
    """
    module_slots = []
    for mod in moduleids:
        if mod is not None:
            module_slots.append(Panel.fit(f"{mod:^5}", style="on green"))
        else:
            module_slots.append(Panel.fit("Empty", style="on grey39"))

    module_slots = Group(*module_slots)
    return Group(Panel.fit(module_slots, title=rb_name, subtitle=subtitle))

def display_telescope_config(telescope_config: TelescopeConfig):

    beam = Group("-------:low_brightness:")
    beam = Group(Text("─" * 25, style="bright_yellow") + Text("☀️"))  # Adjust the length (50) as needed
    grid = Table.grid(expand=False)
    grid.add_column(vertical="middle")

    for sh in telescope_config.service_hybrids:
        grid.add_column()

    row_args = (
        readout_board(sh.moduleids, sh.readout_board_name, subtitle=sh.telescope_layer) 
        for sh in telescope_config.ordered_service_hybrids)
    grid.add_row(beam,*row_args)

    # grid = Align.center(grid)
    print(Panel(grid, title="Telescope Configuration"))

def display_test_beam_logo(color="white"):
    art = r"""
▄▄▄█████▓▓█████   ██████ ▄▄▄█████▓    ▄▄▄▄   ▓█████ ▄▄▄       ███▄ ▄███▓
▓  ██▒ ▓▒▓█   ▀ ▒██    ▒ ▓  ██▒ ▓▒   ▓█████▄ ▓█   ▀▒████▄    ▓██▒▀█▀ ██▒
▒ ▓██░ ▒░▒███   ░ ▓██▄   ▒ ▓██░ ▒░   ▒██▒ ▄██▒███  ▒██  ▀█▄  ▓██    ▓██░
░ ▓██▓ ░ ▒▓█  ▄   ▒   ██▒░ ▓██▓ ░    ▒██░█▀  ▒▓█  ▄░██▄▄▄▄██ ▒██    ▒██ 
  ▒██▒ ░ ░▒████▒▒██████▒▒  ▒██▒ ░    ░▓█  ▀█▓░▒████▒▓█   ▓██▒▒██▒   ░██▒
  ▒ ░░   ░░ ▒░ ░▒ ▒▓▒ ▒ ░  ▒ ░░      ░▒▓███▀▒░░ ▒░ ░▒▒   ▓▒█░░ ▒░   ░  ░
    ░     ░ ░  ░░ ░▒  ░ ░    ░       ▒░▒   ░  ░ ░  ░ ▒   ▒▒ ░░  ░      ░
  ░         ░   ░  ░  ░    ░          ░    ░    ░    ░   ▒   ░      ░   
            ░  ░      ░               ░         ░  ░     ░  ░       ░   
                                           ░                                                                                                                                         
"""
    text = Align.center(Text(art, style=color, justify="center"), vertical="middle")
    print(text)

def test_beam_start_up(test_beam_name:str, color="white"):
    console = Console()
    display_test_beam_logo(color=color)

    color = "green3"#"medium_purple1"#"blue"
    console.rule(f"", characters="=", style=color)
    console.rule(f"[bold white] Welcome to {test_beam_name}", characters="=", style=color)
    console.rule(f"", characters="=", style=color)
    print("\n")


def module_etroc_config_preview_table(module_config: ModuleConfig) -> Table:
    table = Table(title="📋 Current Configuration", show_header=True, header_style="bold magenta")
    table.add_column("ETROC", style="cyan", width=8)
    table.add_column("Offset", justify="right", style="green")
    table.add_column("Power Mode", justify="center", style="blue")
    table.add_column("Reuse Thresholds", justify="center", style="yellow")
    
    for etroc_idx in range(4):
        offset = module_config.offset.get(etroc_idx, 0) if module_config.offset else 0
        power = module_config.power_mode.get(etroc_idx, 'default') if module_config.power_mode else 'default'
        reuse = module_config.reuse_thresholds.get(etroc_idx, False) if module_config.reuse_thresholds else False
        reuse_str = "✓ Yes" if reuse else "✗ No"
        table.add_row(f"{etroc_idx}", str(offset), power, reuse_str)
    return table

def request_run_log_path(check_for_thresholds=True) -> Path:
    while True:
        reuse_run_log = Path(input("Please provide the run log for the thresholds youd like to reuse: "))
        if not reuse_run_log.is_file():
            print("this file does not exist, try again...")
            continue
        if check_for_thresholds:
            try:
                with open(reuse_run_log) as f:
                    run_log = json.load(f)
                    if "thresholds" not in run_log:
                        print("this run log has no thresholds, try again...")
                        continue
            except UnicodeDecodeError as e:
                print("Could not parse json file, likely is not a json file, try again...")
                continue
        print("Found thresholds but not ensuring etrocs/modules etc... match up!")
        break
    return reuse_run_log

def init_config(tb_config: TBConfig) -> Tuple[TBConfig, dict]:
    logging.info("RUNNING CONFIG:")
    test_beam_start_up(tb_config.name, color="green4") #medium_violet_red, green4, grey85
    display_telescope_config(tb_config.telescope_config)

    telescope_config = tb_config.telescope_config
    console.print("[bold cyan]ℹ️  Tip:[/bold cyan] Press Enter to keep the current value or type a new one to change it.")

    tb_config.run_config.set_by_input("num_runs")
    tb_config.run_config.set_by_input("comment")
    tb_config.run_config.set_by_input("beam_energy")

    updated_shs = []
    for sh in telescope_config.service_hybrids:
        console.print(f"----- RB = {sh.rb} , with modules {sh.moduleids} -----")
        updated_modules = []
        sh.set_by_input("bias_voltage")
        for mod in sh.modules:
            # Display module header
            console.rule(f"[bold yellow]MODULE: {mod.name} (ID: {mod.id}) - SLOT {mod.slot}[/bold yellow]")

            console.print(module_etroc_config_preview_table(mod))
            
            # Ask if user wants to update
            update_choice = input("\n Do you want to update these values? (y/n, default=n): ").strip().lower()
            if update_choice not in ['y', 'yes']:
                console.print("[green]✓ Keeping current configuration[/green]")
                updated_modules.append(mod)
                continue
            
            console.print("[yellow]⚙️  Updating configuration...[/yellow]")
            for etroc_idx in range(4):  # 4 ETROCs per module
                if mod.offset.get(etroc_idx) is None:
                    # can just use offset cuz pydantic enforces
                    # that all of them have the same etroc idx
                    continue
                console.print(f"\n[bold cyan]ETROC {etroc_idx}[/bold cyan]")

                # Offset input
                mod.set_offset_by_input(etroc_idx)
                mod.set_power_mode_by_input(etroc_idx)
                mod.set_reuse_thresholds_by_input(etroc_idx)
            
            # Update the module config with collected inputs
            updated_modules.append(mod)
            console.print("[green]✓ Configuration updated[/green]")
        
        sh.modules = updated_modules
        updated_shs.append(sh)
    tb_config.telescope_config.service_hybrids = updated_shs
    

    reuse_thresholds_run_log = None
    if any(sh_config.reusing_thresholds for sh_config in tb_config.telescope_config.service_hybrids):
        with open(request_run_log_path()) as f:
            reuse_thresholds_run_log = json.load(f)

    console.print("\n")
    console.rule("[bold green]✓ Configuration Complete[/bold green]", characters="=", style="green")
    
    return tb_config, reuse_thresholds_run_log

if __name__ == "__main__":
    config = load_config()
    for sh in config.telescope_config.service_hybrids:
        print(sh)
        print(sh.moduleids)
