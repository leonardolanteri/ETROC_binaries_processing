import sys
sys.path.append("..")
import matplotlib.pyplot as plt 
import numpy as np
import mplhep as hep
plt.style.use(hep.style.CMS)
import numpy as np

from processing.etroc_binary_decoder import converter, root_dumper

start = 113839
for i in range(300):
    f = f"/media/etl/Storage/DESY_April_2025/etroc_binary/output_run_{start-i}_rb0.dat"
    etroc_unpacked_data = converter(
        [f], 
        skip_trigger_check=True)
    etroc_data = root_dumper(etroc_unpacked_data)
    if etroc_data is None:
        print('empty')
    else:
        s = 0
        for ev in etroc_data:
            s+=1

        if s == 5000:
            print(f)
            print(s)
            break

