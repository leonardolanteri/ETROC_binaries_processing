import sys
sys.path.append("..")
import matplotlib.pyplot as plt 
import numpy as np

from processing.etroc_binary_decoder import converter, root_dumper
from pathlib import Path

# Convert the paths in strings and the binaries in ak.arrays

run_start=119187
run_stop=119190

etroc_binary_paths = []

for i in range(run_start, run_stop, 1):
    etroc_binary_paths.append("/home/etl/TEST_BEAM_DATA_LOADING_DOCK/SPS_MAY_2025/etroc_binaries/output_run_%d_rb0.dat"%(i))

hits = np.zeros([16, 16])
mask = []  # Define mask if needed

for i, file in enumerate(etroc_binary_paths):
    print(file)
    try:
        etroc_unpacked_data = converter([file], skip_trigger_check=True)
        etroc_data = root_dumper(etroc_unpacked_data)
        print(etroc_data.row)
        nfiles=nfiles+1

        for ev in etroc_data:
            for row, col in zip(ev.row, ev.col):
                if (row, col) not in mask:
                    hits[row][col] += 1
    except:
        print("error, skip run")

print("total hits:")
print(np.sum(hits))

for row in range(16):
    for col in range(16):
        hits[row][col] = float(hits[row][col])

fig, ax = plt.subplots(1, 1, figsize=(4, 4))
cax = ax.matshow(hits)
ax.set_ylabel(r'$Row$')
ax.set_xlabel(r'$Column$')
#ax.set_zlim(0, 20)
fig.colorbar(cax, ax=ax)
 
for (row, col), weight in np.ndenumerate(hits):
    # x = col, y = row
    plt.text(col, row, f'{int(weight)}', ha='center', va='center', color='black', fontsize=12)

#plt.setzlim(0, 20)
plt.show()
plt.savefig("temp.png")

