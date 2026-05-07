from cProfile import label
import json
import os
import sys
import matplotlib.pyplot as plt
import mplhep as hep


#
# -- IV curves at 904
#

# (at DESY)
V_207 = [10, 15, 20, 25, 30, 35, 40, 45, 50, 75, 100, 125, 150, 175, 200, 210, 220, 225]
I_207 = [0.435, 0.785, 2.45, 7.9, 8.25, 8.545, 8.8, 9.2, 9.6, 11.56, 14.13, 17.5, 22, 28.5, 38.4, 44.3, 53.25, 67.2]

# (at DESY)
V_209 = [0, 5, 7, 10, 15, 20, 23, 25, 28, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100, 105, 110, 115, 120, 125, 130, 135, 140, 145, 150, 155, 160, 165, 170, 175, 180, 185, 190, 195, 197, 210, 220, 230, 235, 240, 245, 250, 255, 260]
I_209= [0, 0.2, 0.3, 0.45, 1.15, 4.38, 9.11, 9.4, 9.68, 9.86, 10.26, 10.7, 11.16, 11.76, 12.15, 12.65, 13.21, 13.77, 14.3, 14.85, 15.43, 16.08, 16.73, 17.42, 18.22, 19.03, 19.9, 20.78, 21.71, 22.68, 23.78, 24.89, 26.08, 27.37, 28.46, 29.86, 31.4, 33.12, 34.95, 36.97, 39.11, 41.52, 44.22, 45, 52.3, 61, 72.6, 79, 86.5, 97, 110, 128, 155]
# (at DESY)
V_208 = [10, 15, 20, 25, 30, 35, 40, 45, 55, 75, 100, 100, 100, 110, 110, 120, 120, 120]
I_208 = [0, 0.29, 1.47, 5.25, 5.53, 5.8, 6, 6.3, 6.9, 8.2, 15.1, 13.65, 13.5, 23.25, 22.3, 39.37, 38.7, 34]
#
#
plt.style.use(hep.style.CMS)
fig, ax = plt.subplots(1, 1, figsize=(10, 8))
ax.set_xlabel('HV (V)', fontsize=24)
ax.set_ylabel(r'I ($\mu$A)', fontsize=24)
ax.plot(V_207, I_207, linestyle='-', c='#3f90da', label='Module 207', linewidth=2)
ax.axvline(x=220, color='#3f90da', linestyle='--')
ax.text(215., 100, '220 V', fontsize=18, ha='right', color='#3f90da')
ax.plot(V_208, I_208, linestyle='-', c='#ffa90e', label='Module 208', linewidth=2)
ax.axvline(x=120, color='#ffa90e', linestyle='--')
ax.text(115., 135, '120 V', fontsize=18, ha='right', color='#ffa90e')
ax.plot(V_209, I_209, linestyle='-', c='#bd1f01', label='Module 209', linewidth=2)
ax.axvline(x=240, color='#bd1f01', linestyle='--')
ax.text(245., 170, '240 V', fontsize=18, ha='left', color='#bd1f01')
ax.set_xlim([0, 300])
ax.set_ylim([0, 200])
ax.legend(loc='best', fontsize = 20, frameon = True, ncol=1)
ax.text(0., 1.02, '(DESY, room temperature)', fontsize=20, ha='left', color='k', transform=ax.transAxes)
fig.savefig('IV_scan_3mod_DESY.png', dpi=400)


#
# -- Plots to investigate the X2 number of events in .dat due to inconsistencies in l1counter
#

#run = 113906
#jsonfile = 'output_run_%i_rb0_BAD.json'%(run)
run = 113355
jsonfile = 'output_run_%i_rb0_GOOD.json'%(run)

# Open json with corrupted data
with open(jsonfile, 'r') as f:
    string = f.read()
    val = eval(string)
    print(type(val))
    data = json.loads(val)
    print(type(data))

# Loop over data
event = []
bcid = []
l1counter = []
nhits = []
elink = []
for ev in data:
    event.append(ev['event'])
    bcid.append(ev['bcid'])
    l1counter.append(ev['l1counter'])
    nhits.append(ev['nhits'][0])
    elink.append(ev['elink'][0] if len(ev['elink']) > 0 else -99)

event_hashit = [event[x] for x in range(len(event)) if nhits[x]>0]                   
event_nohit = [event[x] for x in range(len(event)) if not nhits[x]>0]                   
bcid_hashit = [bcid[x] for x in range(len(event)) if nhits[x]>0]                   
bcid_nohit = [bcid[x] for x in range(len(event)) if not nhits[x]>0]                   
l1counter_hashit = [l1counter[x] for x in range(len(event)) if nhits[x]>0]                   
l1counter_nohit = [l1counter[x] for x in range(len(event)) if not nhits[x]>0]                   

event_elink50 = [event[x] for x in range(len(event)) if elink[x]==50]                   
event_elink20 = [event[x] for x in range(len(event)) if elink[x]==20]                   
bcid_elink50 = [bcid[x] for x in range(len(event)) if elink[x]==50]                   
bcid_elink20 = [bcid[x] for x in range(len(event)) if elink[x]==20]                   
l1counter_elink50 = [l1counter[x] for x in range(len(event)) if elink[x]==50]                   
l1counter_elink20 = [l1counter[x] for x in range(len(event)) if elink[x]==20]                   


# Plot: Check behavior of bcid and l1counter vs number of hits
plt.style.use(hep.style.CMS)
fig, (ax_l1counter, ax_bcid) = plt.subplots(2, 1, gridspec_kw={'height_ratios': [2.5, 2.5], 'hspace': 0.00}, sharex=True, figsize=(25, 10))
ax_bcid.set_xlabel('Event number')
ax_bcid.set_ylabel('BCID', fontsize=24)
ax_l1counter.set_ylabel('L1 counter', fontsize=24)
ax_bcid.plot(event_hashit, bcid_hashit, marker='o', linestyle='none', c='g', label='nhits > 0')
ax_l1counter.plot(event_hashit, l1counter_hashit, marker='o', linestyle='none', c='g', label='nhits > 0')
ax_bcid.plot(event_nohit, bcid_nohit, marker='o', linestyle='none', c='r', label='nhits = 0')
ax_l1counter.plot(event_nohit, l1counter_nohit, marker='o', linestyle='none', c='r', label='nhits = 0')
ax_bcid.set_xlim([0, 250])
ax_l1counter.legend(loc='best', fontsize = 24, frameon = True, ncol=1)
ax_l1counter.text(0., 1.1, 'Run number: %i'%(run), fontsize=25, ha='left', color='k', transform=ax_l1counter.transAxes)
fig.savefig('%i_event_vs_bcid_l1counter_nhits.png'%(run), dpi=400)
#
## Plot: Check behavior vs elink
plt.style.use(hep.style.CMS)
fig, (ax_l1counter, ax_bcid) = plt.subplots(2, 1, gridspec_kw={'height_ratios': [2.5, 2.5], 'hspace': 0.00}, sharex=True, figsize=(25, 10))
ax_bcid.set_xlabel('Event number')
ax_bcid.set_ylabel('BCID', fontsize=24)
ax_l1counter.set_ylabel('L1 counter', fontsize=24)
ax_bcid.plot(event_elink50, bcid_elink50, marker='o', linestyle='-', c='b', label='elink 50')
ax_l1counter.plot(event_elink50, l1counter_elink50, marker='o', linestyle='-', c='b', label='elink 50')
ax_bcid.plot(event_elink20, bcid_elink20, marker='o', linestyle='-', c='r', label='elink 20')
ax_l1counter.plot(event_elink20, l1counter_elink20, marker='o', linestyle='-', c='r', label='elink 20')
ax_bcid.set_xlim([0, 250])
ax_l1counter.legend(loc='best', fontsize = 24, frameon = True, ncol=1)
ax_l1counter.text(0., 1.1, 'Run number: %i'%(run), fontsize=25, ha='left', color='k', transform=ax_l1counter.transAxes)
fig.savefig('%i_event_vs_bcid_l1counter_elinks.png'%(run), dpi=400)
