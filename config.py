from typing import List, Optional, Literal, Dict, Any, Tuple, Union
from pydantic import BaseModel, Field, FilePath, DirectoryPath, IPvAnyAddress, model_validator, field_validator, computed_field, ValidationError, AliasChoices
from pathlib import Path
import json
from rich.console import Console
console = Console()

def ensure_dir_exists(directory: DirectoryPath) -> DirectoryPath:
    directory.mkdir(exist_ok=True) # throws error if parents dont exists :)
    return directory 

def all_unique(array: list) -> bool:
    "Returns true if all the elements in an array are unique"
    return len(array) == len(set(array))


class SetByInputMixin:
    def set_by_input(self, field: str, input_msg_prefix:str=None) -> None:
        original_value = getattr(self, field)
        while True:
            prefix = input_msg_prefix or ""
            input_msg = f"{prefix}{field.upper()} (default={original_value}) = "
            user_input = input(input_msg).strip()
            if user_input == "":
                return
            try: 
                setattr(self, field, user_input)
                return
            except ValidationError as e:
                print(f"Not a valid input for {field}: {user_input}. ERROR: {e}")

################################################
################# VALIDATORS ###################
################################################

def ensure_dict_has_all_etroc_indices(v: Any, field_name: str) -> Dict[int, Any]:
    """
    Ensures a dictionary has keys for all ETROC indices (0-3).
    If a key is missing, it's set to None.
    If an invalid key exists, raises an error.
    """
    if v is None:
        return None
    if isinstance(v, dict):
        for key in v.keys():
            if key not in [0, 1, 2, 3]:
                raise ValueError(f"COME ON MAN! {field_name} dict keys must be ETROC indices 0-3, got {key}")
        # Fill in missing indices with None
        for idx in range(4):
            if idx not in v.keys():
                v[idx] = None
    return v

class RunConfig(BaseModel, SetByInputMixin, validate_assignment=True):
    comment: Optional[str] = Field(None, strip_whitespace=True)
    num_runs: int 
    beam_energy: int

class ModuleConfig(BaseModel, SetByInputMixin, validate_assignment=True):
    name: str = Field(..., strip_whitespace=True, description="Name/identifier of the module")
    id: int = Field(..., description="Module ID number")
    slot: Literal[0, 1, 2] = Field(..., description="Physical slot position on the readout board (0, 1, or 2)")
    offset: Dict[int, Union[int, None]] = Field(None, description="Threshold offset per ETROC (dict)")
    power_mode: Dict[int, Union[Literal['default','low', 'medium','high'], None]] = Field(None, description="Power mode per ETROC (dict)")
    reuse_thresholds: Dict[int, Union[bool, None]] = Field(None, description="Whether to reuse thresholds per ETROC (dict)")
    
    @field_validator('offset', mode='after')
    @classmethod
    def validate_offset(cls, v):
        """Ensure offset dict has all ETROC indices (0-3) if provided"""
        return ensure_dict_has_all_etroc_indices(v, "Offset")
    
    @field_validator('power_mode', mode='after')
    @classmethod
    def validate_power_mode(cls, v):
        """Ensure power_mode dict has all ETROC indices (0-3) if provided"""
        return ensure_dict_has_all_etroc_indices(v, "Power mode")
    
    @field_validator('reuse_thresholds', mode='after')
    @classmethod
    def validate_reuse_thresholds(cls, v):
        """Ensure reuse_thresholds dict has all ETROC indices (0-3) if provided"""
        return ensure_dict_has_all_etroc_indices(v, "Reuse thresholds")
    
    @model_validator(mode='after')
    def validate_dict_consistency(self):
        """Ensure offset, power_mode, and reuse_thresholds have the same keys"""
        filter_empty_values = lambda dict_field: {name: d for name, d in dict_field.items() if d is not None}
        dicts_to_check = {
            'offset': filter_empty_values(self.offset).keys(),
            'power_mode': filter_empty_values(self.power_mode).keys(),
            'reuse_thresholds': filter_empty_values(self.reuse_thresholds).keys()
        }
        all_keys = set().union(*dicts_to_check.values()) # union of all keys together
        # Get keys from first dict        
        for field_keys in dicts_to_check.values():
            if list(field_keys) != list(all_keys):
                raise ValueError(f"ETROC positions do not match between {list(dicts_to_check.keys())}")
        return self
    
    def set_offset_by_input(self, etroc_idx: int):
        while True:
            try:
                user_offset = input(f"  Offset (default={self.offset[etroc_idx]}): ").strip()
                if user_offset == "":
                    break
                updated_offset = self.offset.copy()
                updated_offset[etroc_idx] = int(user_offset.strip())
                setattr(self, 'offset', updated_offset)
                break
            except ValueError:
                console.print("[red]✗ Invalid input. Please enter an integer.[/red]")
    
    def set_power_mode_by_input(self, etroc_idx: int):
        while True:
            try: 
                user_power = input(f"  Power Modes (default, low, medium, high) (default={self.power_mode[etroc_idx]}): ").strip().lower()
                if user_power == "":
                    break
                updated_power_mode = self.power_mode.copy()
                updated_power_mode[etroc_idx] = user_power
                setattr(self, 'power_mode', updated_power_mode)
                break
            except ValueError as e:
                console.print(f"[red]✗ Invalid input. {e}.[/red]")
    
    def set_reuse_thresholds_by_input(self, etroc_idx: int):
        while True:
            user_reuse = input(f"  Reuse Thresholds? (y/n, default={self.reuse_thresholds[etroc_idx]}): ").strip().lower()
            if user_reuse == "":
                break
            if user_reuse in ['y', 'yes']:
                updated_reuse = self.reuse_thresholds.copy()
                updated_reuse[etroc_idx] = True
                setattr(self, 'reuse_thresholds', updated_reuse)
                break
            if user_reuse in ['n', 'no']:
                updated_reuse = self.reuse_thresholds.copy()
                updated_reuse[etroc_idx] = False
                setattr(self, 'reuse_thresholds', updated_reuse)
                break
            console.print("[red]✗ Please enter 'y' or 'n'[/red]") 

    @property
    def etroc_positions(self):
        # since we already check for consistency between the other ones we can do this.
        return list(self.offset.keys())

class ServiceHybridConfig(BaseModel, SetByInputMixin, validate_assignment=True):
    telescope_layer: Literal['first', 'second', 'third'] = Field(..., description="Which gets hit by the beam first, second, third. ")
    readout_board_name: str = Field(None, strip_whitespace=True, description="The name of the readout board")
    rb: Literal[0,1,2] = Field(..., description="This is the same rb in module_test_sw corresponds to how the rb is connected to the KCU. 1 and 2 mean via the firely while 0 means via SFP cages.")
    readout_board_version: Optional[str] = Field(..., strip_whitespace=True, description="The pcb board version")
    readout_board_config: str = Field(..., strip_whitespace=True, description="This is the readoutout board configuration, called type due to naming convention in module_test_sw. The rb configs have the format: module_test_sw/configs/<type>_<version>.yaml")
    bias_voltage: float
    self_triggering: Optional[bool] = Field(False, description="Whether this hybrid uses self-triggering mode")
    modules: List[ModuleConfig] = Field(default_factory=list, min_length=1, description="List of modules connected to this service hybrid")
    external_vref: Optional[bool] = Field(..., description="If the board has external vref or not.")

    HV_log_path: FilePath = Field(..., description="Path to log file that contains readout. Only for CAEN 4 Ch NIM/Desktop Programmable HV Power Supply")
    HV_channel: Optional[int] = Field(None, description="Channel on the HV supply, used for finding leakage currents in the HV log.")
    
    @field_validator('modules', mode='after')
    @classmethod
    def check_module_uniqueness(cls, modules: List[ModuleConfig]):
        """Validate that module slots, names, and IDs are all unique"""
        slots = [mod.slot for mod in modules]
        if not all_unique(slots):
            raise ValueError(f"COME ON MAN! Module slots must be unique. You have duplicates in: {slots}")
        
        names = [mod.name for mod in modules]
        if not all_unique(names):
            raise ValueError(f"COME ON MAN! Module names must be unique. You have duplicates in: {names}")
        
        ids = [mod.id for mod in modules]
        if not all_unique(ids):
            raise ValueError(f"COME ON MAN! Module IDs must be unique. You have duplicates in: {ids}")
        
        return modules
    
    @field_validator('telescope_layer',mode='before')
    @classmethod
    def lowercase_n_strip(cls, layer:Any) -> Any:
        if isinstance(layer, str):
            layer = layer.strip().lower()
        return layer
    
    @property
    def moduleids(self) -> List[int]:
        modids = {mod.slot: mod.id for mod in self.modules}
        moduleids = [0,0,0] 
        for slot in modids:
            moduleids[slot] = modids[slot]
        return moduleids
        
    def get_module_by_slot(self, slot: int):
        """
        Get module config on a service hy the slot it is connected in.
        """
        for mod_config in self.modules:
            if mod_config.slot == slot:
                return mod_config
        #raise ValueError(f"No module config at slot {slot} for service hybrid {self.name}")
    
    @property
    def reusing_thresholds(self) -> bool:
        """
        Are any of the etrocs reusing thresholds?
        """
        reusing_thresholds = False
        for mod in self.modules:
            for value in mod.reuse_thresholds.values():
                if value is None:
                    continue
                reusing_thresholds = value
        return reusing_thresholds
    
class TelescopeConfig(BaseModel, SetByInputMixin, validate_assignment=True):
    kcu_ip_address: IPvAnyAddress
    kcu_firmware_version: Optional[str] = Field(None, strip_whitespace=True)
    service_hybrids: List[ServiceHybridConfig]
    l1a_delay: int
    daq_stream_mode: Literal["event_cnt", "lock"] = "lock"
    daq_run_time: int = 30 # seconds
    daq_ext_l1a: bool = True
    daq_n_events: int = 10_000 # only applies if in event_cnt mode

    @field_validator('service_hybrids', mode='after')
    @classmethod
    def layers_are_unique(cls, service_hybrids: List[ServiceHybridConfig]) -> List[ServiceHybridConfig]:
        layers = [sh.telescope_layer for sh in service_hybrids]
        if not all_unique(layers):
            raise ValueError(f"COME ON MAN! You cant have multiple service hybrids in the same layer! You gave: {layers} which has a duplicate.")
        return service_hybrids

    @field_validator('service_hybrids', mode='after')
    @classmethod
    def rbs_are_unique(cls, service_hybrids: List[ServiceHybridConfig]) -> List[ServiceHybridConfig]:
        readout_boards = [sh.rb for sh in service_hybrids]
        if not all_unique(readout_boards):
            raise ValueError(f"COME ON MAN! Detected multiple readout boards with the same rb, they should be unique! Your input: {readout_boards}")
        return service_hybrids

    @field_validator('service_hybrids', mode='after')
    @classmethod
    def rb_names_are_unique(cls, service_hybrids: List[ServiceHybridConfig]) -> List[ServiceHybridConfig]:
        readout_boards = [sh.readout_board_name for sh in service_hybrids]
        if not all_unique(readout_boards):
            raise ValueError(f"COME ON MAN! Detected multiple readout boards with the same name, they should be unique! Your input: {readout_boards}")
        return service_hybrids
    
    @field_validator('service_hybrids', mode='after')
    @classmethod
    def only_one_self_trig_sh(cls, service_hybrids: List[ServiceHybridConfig]) -> List[ServiceHybridConfig]:
        self_trig_rbs = [sh for sh in service_hybrids if sh.self_triggering]
        if len(self_trig_rbs) > 1:
            raise ValueError("You've selected self triggering on more than one module in the config. Please select one or none.")
        return service_hybrids
    
    @field_validator('service_hybrids', mode='after')
    @classmethod
    def modules_are_unique(cls, service_hybrids: List[ServiceHybridConfig]) -> List[ServiceHybridConfig]:
        modules = []
        for sh in service_hybrids:
            modules += [mod.id for mod in sh.modules]
        if not all_unique(modules):
            raise ValueError(f"COME ON MAN! Duplicate modules detected in the configuration file. {modules}")
        return service_hybrids
    
    @computed_field
    @property
    def rbs(self) -> List[int]:
        rbs = []
        for sh in self.service_hybrids:
            rbs.append(sh.rb)
        
        if not rbs:
            raise ValidationError("No readout boards provided")
        return rbs
    
    @property
    def ordered_service_hybrids(self):
        layer_order = ["first", "second", "third"]
        layer_map = {sh.telescope_layer: sh for sh in self.service_hybrids}
        return [layer_map[layer] for layer in layer_order if layer in layer_map]
    


class TriggerConfig(BaseModel, SetByInputMixin, validate_assignment=True):
    mode: str
    condition: str
    level: float
    slope: str
    units: str
    holdoff: int
    holdoff_units: str

class VerticalAxis(BaseModel, SetByInputMixin, validate_assignment=True):
    lower: float = Field(..., validation_alias=AliasChoices('lower', 'min'))
    upper: float = Field(..., validation_alias=AliasChoices('lower', 'max'))
    units: str

    # Write a validator that ensure lower is less than upper
    @model_validator(mode='after')
    def lower_less_upper(self):
        if self.lower > self.upper:
            raise ValueError("COME ON MAN! Min value needs to be less than max value")
        return self

class ChannelConfig(BaseModel, SetByInputMixin, validate_assignment=True):
    name: Literal["MCP", "Clock"] = Field(..., validation_alias=AliasChoices('for', 'name'))
    coupling: str
    vertical_axis: VerticalAxis
    trigger: Optional[TriggerConfig] = None

class AUXOUT(BaseModel, SetByInputMixin, validate_assignment=True):
    mode: str
    pulse_width: Tuple[int, str]
    amplitude: Tuple[float, str]
    
class Oscilloscope(BaseModel, SetByInputMixin, validate_assignment=True):
    # This should try to be general for any scope, i think its possible! But we will likely never have to go there...
    name: str = Field(..., strip_whitespace=True)
    ip_address: IPvAnyAddress
    sample_rate: Tuple[int, Literal["GS/s"]] = Field(..., max_length=2, min_length=2)
    horizontal_window: Tuple[int, str] = Field(..., max_length=2, min_length=2)
    segment_display: str
    sample_mode: str
    channels: Dict[int, ChannelConfig]
    number_of_segments: int = Field(...,le = 5000)
    auxout: AUXOUT

    @model_validator(mode='after')
    def single_trigger_channel(self):
        trigger_channels = [chnl for chnl in self.channels.values() if chnl.trigger is not None]
        if len(trigger_channels) != 1:
            raise ValueError(f"COME ON MAN! There must be exactly one trigger channel specified. You have specified {len(trigger_channels)}")
        return self

    @computed_field
    @property
    def mcp_channel_number(self) -> int:
        for chnl_num, chnl in self.channels.items():
            if chnl.name == "MCP":
                return chnl_num
        raise ValidationError("MCP channel not defined in the config.")
    
    @computed_field
    @property
    def clock_channel_number(self) -> int:
        for chnl_num, chnl in self.channels.items():
            if chnl.name == "Clock":
                return chnl_num
        raise ValidationError("Clock channel not defined in the config.")

class TBConfig(BaseModel, SetByInputMixin, validate_assignment=True):
    base_directory: DirectoryPath = Field(..., description="Where a lot of directories are based off of")
    final_archive_directory: DirectoryPath = Field(..., description="Base directory for all the archived and merged data!")
    name: str = Field(..., strip_whitespace=True, description="Title of this test beam, ex March DESY 2025")

    run_config: RunConfig
    telescope_config: TelescopeConfig
    oscilloscope: Optional[Oscilloscope] = None

    # ensure that base directory and final archive directory exist
    @model_validator(mode='before')
    @classmethod
    def ensure_directories_exist(cls, data):
        # data can be a dict or a model instance
        if isinstance(data, dict):
            if 'base_directory' in data:
                data['base_directory'] = ensure_dir_exists(Path(data['base_directory']))
            if 'final_archive_directory' in data:
                data['final_archive_directory'] = ensure_dir_exists(Path(data['final_archive_directory']))
        return data

    @property
    def project_directory(self):
        # read from environment variables
        # if TEST_BEAM_PATH or whatever doesnt exist then throw error
        from os import environ, path
        if 'TEST_BEAM_BASE' not in environ:
            raise KeyError("\"Test_BEAM_BASE\" not in environment variables, did you source setup.sh?")
        project_dir = Path(path.expandvars("$TEST_BEAM_BASE/"))

        if not project_dir.is_dir():
            raise ValidationError("The found project (repository) directory is not actually a directory, please check!")

        return project_dir
    
    @computed_field
    @property
    def etroc_binary_data_directory(self) -> Path:
        return ensure_dir_exists(self.base_directory / "etroc_binaries")
    
    @computed_field
    @property
    def scope_binary_data_directory(self) -> Path:
        if self.oscilloscope:
            return ensure_dir_exists(self.base_directory / "scope_binaries")

    @computed_field
    @property
    def run_log_directory(self) -> Path:
        return ensure_dir_exists(self.base_directory / "run_logs")
    
    @computed_field
    @property
    def monitor_directory(self) -> Path:
        return ensure_dir_exists(self.base_directory / "plots")

    ###############################################
    ###### BELOW ARE PRECOMPUTED DIRECTORIES ######
    ###### COMPUTED FROM INPUTTED DIRS ABOVE ######
    ###############################################

    @computed_field
    @property
    def final_etroc_binary_dir(self) -> Path:
        return ensure_dir_exists(self.final_archive_directory / "etroc_binary")

    @computed_field
    @property
    def final_scope_binary_dir(self) -> Path:
        if self.oscilloscope is not None:
            return ensure_dir_exists(self.final_archive_directory / "scope_binary")
    
    @computed_field
    @property
    def final_merged_dir(self) -> Path:
        return ensure_dir_exists(self.final_archive_directory / "merged")

    @property
    def active_run_log(self) -> Optional[Path]:
        """
        Get the path to the active run log file (reads from disk)
        """
        state_file = Path("/tmp/active_run_log")
        if state_file.exists():
            return Path(state_file.read_text().strip())
        return None
    
    @active_run_log.setter
    def active_run_log(self, run_log_path: Path) -> None:
        """
        Set the path to the active run log file (persists to disk)
        """
        state_file = Path("/tmp/active_run_log")
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(str(run_log_path))
    
def get_config_path() -> Path:
    from os import environ, path
    
    if 'TEST_BEAM_BASE' not in environ:
        raise KeyError("\"Test_BEAM_BASE\" not in environment variables, did you source setup.sh?")

    active_config_dir = Path(path.expandvars("$TEST_BEAM_BASE/configs/active_config"))
    if not active_config_dir.is_dir():
        raise NotADirectoryError(f"This directory ({active_config_dir}) does not exist. The convention is all used configs are put in ETL_TestingDAQ/configs and the active config goes in ETL_TestingDAQ/configs/active_config.")

    active_configs = [c for c in active_config_dir.iterdir()]
    if len(active_configs) != 1:
        raise ValueError(f"There has to be exactly one config in the active config directory. Currently these are the configs in ETL_TestingDAQ/configs/active_config: {active_configs}")
    active_config_path = active_configs[0]
    return active_config_path

def load_config(relax_validation=False) -> TBConfig:
    """
    The active config should be put in the active config director, if there is more than one it throws an error.

    Implemented File Types:
    - toml
    
    Could be implemented:
    - pickle
    - json
    - yaml
    - ... anything that can be read into a python dictionary so it can be validated by pydantic
    """
    active_config_path = get_config_path()

    # LOAD THE CONFIG
    if active_config_path.suffix == '.toml':
        import tomli
        with open(active_config_path, 'rb') as f:
            data = tomli.load(f)
            # print(data)
    else:
        raise NotImplementedError(f"Sorry the file extension you provided ({active_config_path.suffix}) is not currently implemented!")
   
    if relax_validation:
        # if key is missing it wont add it but it wont run validation
        # so extra_fields are not added!
        return TBConfig.model_construct(**data)
    else:
        return TBConfig.model_validate(data)