# Introduction

This repository is for system test beams for the MTD ETL project. Currently we use a [KCU105](https://etl-rb.docs.cern.ch/Hardware/#kcu105) as the DAQ and a [MCP](https://en.wikipedia.org/wiki/Microchannel_plate_detector) as our time reference. 


This section is an overview of how data is collected from our backend FPGA board, KCU, and our Lecroy Oscilliscope for a single "event."  The picture below walks you through from particle to data.

![DAQ Readout](images/DAQ_Readout.png) <sup>Remember for the module, the particle hit data is stored, for each pixel, in the circular buffer of the ETROC after LGAD analog signal passes a discriminator value and then the ETROC works its magic for the timing information. The KCU simply accesses this circular buffer.</sup>

**Manuals**:
* [General operator's Lecroy Waverunner Oscilliscope manual](https://cdn.teledynelecroy.com/files/manuals/waverunner-8000-operators-manual.pdf)
    * [Remote Control and Automation Manual](https://cdn.teledynelecroy.com/files/manuals/maui-remote-control-and-automation-manual.pdf)

## Steps to Take Data During a Test Beam!

## 1. Configuration

1. **Prepare your beam-area setup**
    - Make sure all hardware in the beam area is in place and powered with proper networking!

2. **Edit the active config file**
    - Lives in `ETL_TestingDAQ/configs/active_config` and there can only be one file in here at a time!
    - The external variables for the test beam are documented in a file named `config.py` there are also defintions in the file explaining the variables. 
    - This file defines all variables needed to operate the test beam (str, int, paths etc...). All user inputs are validated by the Pydantic models (checks things like types, no duplicate modules, calculated paths, etc...). 
## 2. Source the Environment
```bash
source setup.sh
```
This gathers the right environment variables, puts you in the conda envirnoment, etc... more information in the "Getting Started" section.

## 2. Taking Data (`take_runs.py`) 
1. **Invoke the script** (in `ETL_TestingDAQ/daq/`)

   ```bash
   python take_runs.py
   ```
2. **What happens next**
    * You will be prompted on some information that commonly changes from each set of runs (LGAD bias voltage, ETROC threshold offset, etc...)
    * Will set up the ETL Front End Electronics based on the active config as well as the oscilloscope
        * Front End electronics are configured using [`module_test_sw`](https://gitlab.cern.ch/cms-etl-electronics/module_test_sw)
    * It will ask you if the beam is on and to turn on the watchdog (next section)
    * It will begin acquiring
        * The script will wait for the configured number of scope triggers (when MCP signal crosses the threshold set on the scope).
        * Once reached, it saves both ETROC and oscilloscope binaries into subdirectories under `base_directory`.
        * **Each batch of triggers is called a “run.”** The global run number is saved in this text file `ETL_TestingDAQ/daq/static/next_run_number.txt`

## 3. Starting the Watchdog (`daq_watchdog.py`)
1. **Launch the watchdog** (in `ETL_TestingDAQ/processing/`)

   ```bash
   python daq_watchdog.py
   ```
2. **Watchdog duties**
    * Monitors all directories where `take_runs.py` is writing data.
    * Waits until *all* ETROC binaries *and* oscilloscope trace files for a given run exist.
    * Merges them into a single ROOT file.
    * Once the ROOT file is created, `daq_watchdog.py` moves the following to the external archive drive:
        * All ETROC binary files (one or more, depending on your setup)
        * Clock and MCP oscilloscope trace binary
        * The merged ROOT file

## [Common Test Beam Routines](#common-test-beam-routines)
See this section for common routines we do like mount thes scope hard drive, or remerge binary files into root files, upload to cernbox etc...

## Getting Started from Scratch
This assumes you already have correctly setup the KCU and installed the ipbus-software. If not please follow all [these](https://github.com/nebraska-silicon-lab/Lab-Instructions/blob/master/sop/ETL/200%20-%20ETL%20Test%20Stand%20Setup.md) directions by Ian Reed on getting a Test Stand up and running (it covers everything needed to set up a Test Stand!). Don't forget to start the ipbus, `/opt/cactus/bin/controlhub_start` which we use to communicate with the KCU.

Next, you will need to clone the repository,
```
git clone --recurse-submodules https://gitlab.cern.ch/cms-etl-electronics/ETL_TestingDAQ.git
```

Then you need to install the conda environment and activate it,
```
conda env create --file=environment.yaml
conda activate etl_testing_daq
```

### Setup.sh
We use a shell script to configure the correct paths and gather needed environment variables. It is called `setup.sh`, however you will also need to make a `local_setup.sh` script which is documented below:
#### local_setup.sh
Needed Fields:
- `export CERNBOX_HOST = <cern box project link>`
    - EXAMPLE: `https://cernbox.cern.ch/cernbox/webdav/eos/project/m/mtd-etl-system-test`, note this is the webdav url!
- `export CERNBOX_LOGIN = <service or personal account login>`
    - EXAMPLE: `etlsystb`
- `export CERNBOX_PASSWORD = <account password>`
    - EXAMPLE: `bitemyshinymetal...`
- `export PYTHONPATH = $PYTHONPATH:<UHAL PACKAGE LOCATION>`
    - NOTE: Make sure this APPENDS to the python path by $PYTHONPATH. Currently you have the ipbus-software installed but the python package will not be apart of the conda package. You will know this is the correct path because in the uhal directory it should have a `__init__.py` file with a `__core.so` binary.
    - EXAMPLE: `$PYTHONPATH:/home/etl/ipbus-software/uhal/python/pkg/`
- `export LD_LIBRARY_PATH=...`
    - NOTE: `uhal` also has needed dependencies which you can include by `export LD_LIBRARY_PATH=/opt/cactus/lib:$LD_LIBRARY_PATH`
    - EXAMPLE: `/opt/cactus/lib:$LD_LIBRARY_PATH`

Then after setting up the `local_setup.sh` you can run:
```
source setup.sh
```
You are now ready to run the code for the test beam! Before running it though you need to define a config, right now toml file is only supported. Look in `configs` for a place to start! You can also read the pydantic models directly in `config.py` ;)

### Setting Up New Lecroy WaveRunner Scope
If you get a fresh lecroy oscilliscope from the epool will you will have to do the following two things to get the code to run.

- How to get to Control Panel
    - click on the windows icon in the bottom left, then hit control panel. This may take you to All Control Panel Items, you can click Control Panel in the navigation bar that looks like `Control Panel > All Control Panel Items` so it is `Control Panel`
    - ![alt text](images/control_panel_scope.png)

- Set up password for the Scope
    - Go to Control Panel, click User Accounts.
    - Final path should look like `Control Panel > User Accounts > User Accounts`
    - Click the first link, mine says change password because I already set it. Set the password, it is the same one used to mount the lecroy hard disc onto the pc. See that section below. 
    - ![alt text](images/scope_change_password.png)
- Set the remote control setting in the DSO program
    - Click Start DSO program if it is not already (should on boot)
    - Click Utilities in the navbar and then utilities setup
    - Go to Remote and under Control from, make it LXI. I circled where to select LXI as well as how to get to these settings.
    - ![alt text](images/scope_remote_control.png)
- Set IP Address
    - If you head to the same utilites settings in DSO as in the previous directions. If you click `Net Connections` in the same Remote settings where it shows the IP address. It will take you to a page that should show `Local Area Connection <number>`. If not follow this youtube video to get there: https://youtu.be/1SQ4kzLr5lk?si=UA_MuWNhugeGSpiI 
    - Press and hold the Local Area Connection button (this is like right clicking). You should see a menu pop up next to it, select properties.
    - Then click on Internet Protocol Version 4, then hit properties again. This is what the final screen should look like
    - ![alt text](images/scope_change_ip_address.png)

#### Saving and Mounting Lecroy Scope Hard Disc
Since the data is saved onto the oscilliscope, we need a way to move it off. The codebase assumes you did this and have the path to where you mounted the drive in the config (in a config, look for scope and under `binary_data_directory` it is this path).

You will need to make a folder on the oscilloscope for where your traces get saved. Unfortunately, I do not have exact instructions. If you open the DSO and go to save waveforms you should be able to set the path to where traces. This folder you create you may need to share it with LeCroyUser otherwise the permissions will not be correct. If it is in the base C drive you will, if it is in the LeCroyUser (already shared with itself, if that is the user you are using) you will need to set the path to something like `//<scope ip>/c$/Users/LeCroyUser`
```
sudo mount -t cifs //<scope ip>/Waveforms /your/path/for/binary_data_directory -o user=LeCroyUser,uid=etl,gid=etl,vers=2.0
```
It should prompt you to enter passwords and the one set in the Setting Up New Lecroy WaveRunner Scope section.

- Other Considerations
    - You will need to turn off the auto increment that the DSO does for saving trace files. (this maybe could be done programatically but is not.)

## Updating the Environment

If you work on a part are pushing to the repository, please push updates to `environment.yml`, your current activated conda environemnt can be made into a yaml file like: 
```
conda env export | grep -v "^prefix: " > environment.yml
```

## Testing the Data Acquistion

### With a Function Generator instead of MCP
This allows us to test the setup without needing a particle to hit the MCP. The picture below highlights the setup. The function generator simply creates a pulse that the oscilliscope will trigger upon. The trigger signal (just a 1V pulse for ~40ns) is sent to the KCU.

![function_generator_daq](images/function_generator_daq.png)

Here is what our Oscilliscope settings were: 

|Pulse Generator|
|---|
|![pulse_generator_settings](images/3CA769FC-A3AE-4C3D-81A7-CD92E135DFA8.jpg)|


# Common Test Beam Routines 
Below are some things we do commonly during a test beam. 

### Starting up the code
Execute in the base of the repository (it will set up the conda environment, get the uhal package, and set up pathing! See more on how to set it up later in the readme),
```
source setup.sh
```
Then you can run `take_runs.py` or `daq_watchdog.py` after you have ensured the config reflects the current setup.

### Edit the Config
The config lives in `ETL_TestingDAQ/configs/active_config` and specifies things like directories, module position on readout board, etroc power mode, scope ip address, scope settings, directories etc...

All you need to do is edit this toml file (one day we might move to just json...). See config section below for more details.


### Mounting the Lecroy Oscilloscope
This will use what is in the active config to mount the scope.
```python
python major_lazer.py mount-scope
```

### Merging By Hand
Go to processing directory and execute, 
```
python process_binaries.py --run_start 119253 --run_stop 119700
```
-  Usually you want to set run_stop before any runs merging, you will see the watchdog go wild but it is fine.

### Remote Descktop to Scope Through SSH into PC
Make sure you are ssh'ed like,
```
ssh -X etl@<ip of test stand pc>
```
Then, 
```
python major_lazer.py rdesktop_scope
```

### Setting Up HV Control and Logging
This is for CAEN 4 Ch NIM/Desktop Programmable HV Power Supply (NDT1471). 
To start the software on CERN Test Stand PC just type,
```
caengeco2020
```
From here you can control the HV supply and turn on the logging. 

### Backing Up to CERNBox
You can run,
```
python major_lazer.py backup push-dir /directory/to/backup/
```
- Typically, you want to upload something from the archive, so for example `/media/etl/Storage/SPS_May_2025/merged` will upload everything from that merged archive directory. But for run logs you can choose that file directly. 
- **This will will not reupload any files so you can always keep running it back to back!** 


### Network Setup
An out of the box strategy for setting up the networking for a test beam is explained here. You will need a network switch for this setup. The strategy,
- **KCU Connection:**  
  Plug the KCU directly into its own dedicated Ethernet port on your PC (often labeled something like `enp0s31f6`). This ensures you get the bandwidth needed for data transfer. See visual reference below. (make sure the KCU firmware has been flashed or you can't ping it!)
    - In your PC’s Network Settings, find the port for the KCU.
    - Set the IPv4 settings to **Manual**:
        - **Address:** `192.168.0.0`
        - **Netmask:** `255.255.255.0`
        - **Gateway:** leave blank
        - **DNS:** automatic
    - ETL TEST STAND COMPUTER SETTING NAME: "KCU For Top Ethernet Port"

- **Other Devices (Oscilloscope, Power Supplies etc.):**  
  Connect all other devices to the network switch. Then, connect the switch to a different Ethernet port on your PC (from picture below it is `enp4s0`).
    - For this port, set IPv4 settings to **Manual**:
        - **Address:** `192.168.1.0` (This could any ip address I think asa long as it’s different from the KCU and any of the connected devices) The important part is any device connected to the switch is in the same network (e.g `192.168.1.7` if the netmask is set to the one below).
        - **Netmask:** `255.255.255.0`
        - **Gateway:** leave blank
        - **DNS:** automatic
    - Make sure all devices on the switch use addresses in the `192.168.1.x` range and the same netmask. See other parts of readme for how to update the ip address of the devices.
    - ETL TEST STAND COMPUTER SETTING NAME: "Network Switch"

- **External Internet Connection:**  
  The external Ethernet cable (e.g., `enp6s0`) provides internet access.
    - To make this connection active, log in to [ETL-TEST-STAND.CERN.CH](https://landb.cern.ch/portal/devices/ETL-TEST-STAND.CERN.CH) with your CERN credentials and update the device info. This usually takes less than 10 minutes. If you do not see the Test Stand computer then you are not apart of the group `cms-etl-electronics` so you will need to email cms-etl-electronics@cern.ch or find someone who is! You can head to https://e-groups.cern.ch/e-groups/ also to self subscribe and find the members. 
    - ETL TEST STAND COMPUTER SETTING NAME: "Test Stand External"

#### Networking Visual Reference
- ![alt text](images/networking_back_of_pc.png)


#### Fiber Mapping With the Cassette
This image is useful when adding another rb via the firefly adapter on the KCU.

![alt text](images/cassette_fiber_mapping.jpg)