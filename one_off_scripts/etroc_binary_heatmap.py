import sys
sys.path.append("..")
import matplotlib.pyplot as plt 
import numpy as np
import mplhep as hep
plt.style.use(hep.style.CMS)
import numpy as np
import logging
# Get the same logger instance
logger = logging.getLogger("etroc_decoder")
# Set logging level to DEBUG
import argparse 

argParser = argparse.ArgumentParser()
argParser.add_argument("--run", action= "store" , type=str, required=True)
argParser.add_argument("--dock", action= "store_true", default = False)
argParser.add_argument("--rb", action= "store", default = 0)
args = argParser.parse_args()

# Create a file handler
log_file = "etroc_decoder.log"  # Set log file name
file_handler = logging.FileHandler(log_file)
logger.setLevel(logging.INFO)
from processing.etroc_binary_decoder import converter, root_dumper

if not logger.handlers:
    ch = logging.StreamHandler()
    ch.setLevel(logging.DEBUG)
    formatter = logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    ch.setFormatter(formatter)
    logger.addHandler(ch)
    logger.addHandler(file_handler)

other = "/media/etl/Storage/DESY_April_2025/etroc_binary"
hm = "/home/etl/DESY_APRIL_TEST_BEAM/etroc_binaries"

datFile=f"/media/etl/Storage/DesyNovember2025/etroc_binary/output_run_{args.run}_rb{args.rb}.dat"
if args.dock == True:
    datFile = f"/home/etl/TEST_BEAM_DATA_LOADING_DOCK/DesyNovember2025/etroc_binaries/output_run_{args.run}_rb{args.rb}.dat"

etroc_unpacked_data = converter(
   # [f"/home/etl/TEST_BEAM_DATA_LOADING_DOCK/Self_Trigger/etroc_binaries/output_run_{args.run}_rb{args.rb}.dat"],
    ["/home/etl/TEST_BEAM_DATA_LOADING_DOCK/POSTDesyNovember2025/etroc_binaries/output_run_135202_rb0.dat"],  
   #["/home/etl/TEST_BEAM_DATA_LOADING_DOCK/Self_Trigger/etroc_binaries/output_run_130767_rb0.dat"],
    #[f"{hm}/output_run_113863_rb0.dat"], 
    #[f"{hm}/output_run_113875_rb0.dat"],
    #[f"{other}/output_run_113640_rb0.dat"], 
    skip_trigger_check=True,
    verbose=True)
print("etroc after data_dumper", etroc_unpacked_data)
etroc_data = root_dumper(etroc_unpacked_data)


import awkward as ak
ak.to_json(etroc_data, "./etroc_binary_.json", num_indent_spaces=4)
hits = np.zeros([16, 16])
i = 0
print(len(etroc_data))
for ev in etroc_data:
    for row, col, chipid in zip(ev.row, ev.col, ev.chipid):
        if chipid == 1776 or str(args.rb)!="2":
            hits[row][col] += 1
    i+=1

fig, ax = plt.subplots(1, 1, figsize=(16, 16))
cax = ax.matshow(hits)
ax.set_ylabel(r'$Row$')
ax.set_xlabel(r'$Column$')
#ax.set_zlim(0, 2)
fig.colorbar(cax, ax=ax)

for (row, col), weight in np.ndenumerate(hits):
    # x = col, y = row
    plt.text(col, row, f'{int(weight)}', ha='center', va='center', color='black', fontsize=12)

import awkward as ak
print(etroc_data.event)
print(etroc_data.elink)
print(len(etroc_data.event))
hits_on_sides = etroc_data[ak.num(etroc_data.toa_code)>1]

# for h in hits_on_sides:
#     print(h.elink)

print(f"EVENTS: {i}")
print(f"Last event", etroc_data[-1])
fig.savefig(f"etroc_hitmap_rb{args.rb}.png")
plt.close()

l1cs = []
evs = []
for i,ev in enumerate(etroc_data):
    # if len(ev.elink)==1 and ev.elink[0] == 50 :
    l1cs.append(ev.l1counter)
    evs.append(ev.event)

plt.scatter(l1cs, evs)
plt.xlabel("l1counter")
plt.ylabel("event")
plt.savefig("l1counter_vs_event.png")
plt.close()


plt.scatter(etroc_data.l1counter, etroc_data.event)
plt.xlabel("l1counter")
plt.ylabel("event")
plt.savefig("l1counter_vs_event2.png")
