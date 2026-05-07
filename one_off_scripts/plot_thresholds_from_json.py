import sys
import json
import argparse
import numpy as np
from matplotlib import pyplot as plt
import mplhep as hep

plt.style.use(hep.style.CMS)

def plot_threshold_matrix(matrix, module_id, chip_no, outdir='../results/', noise_width=False):
    """
    Plot threshold matrix (baseline or noise_width) similar to ETROC.plot_threshold()

    Args:
        matrix: 16x16 numpy array of threshold values
        module_id: Module ID for labeling
        chip_no: Chip number for labeling
        outdir: Output directory for saving plots
        noise_width: If True, plot noise width; if False, plot baseline
    """
    # Create matrix heatmap
    fig, ax = plt.subplots(1, 1, figsize=(15, 15))

    if noise_width:
        cax = ax.matshow(matrix, vmax=16, vmin=0)
    else:
        cax = ax.matshow(matrix)

    ax.xaxis.tick_bottom()
    fig.colorbar(cax, ax=ax, shrink=0.8)

    # Add text values to each cell
    for i in range(16):
        for j in range(16):
            text = ax.text(j, i, int(matrix[i, j]),
                          ha="center", va="center", color="w", fontsize="xx-small")

    # Labels
    ax.set_xlabel('Column')
    ax.set_ylabel('Row')

    # Add CMS labels
    ax.text(0.0, 1.005, "CMS", fontsize=32, color='black',
            horizontalalignment='left', verticalalignment='bottom',
            transform=ax.transAxes, fontweight='bold')
    ax.text(0.12, 1.01, "ETL Preliminary", fontsize=24, color='black',
            horizontalalignment='left', verticalalignment='bottom',
            transform=ax.transAxes, fontstyle='italic')
    ax.text(1.0, 1.01, f"Module {module_id}", fontsize=24, color='black',
            horizontalalignment='right', verticalalignment='bottom',
            transform=ax.transAxes)

    # Save matrix plot
    if noise_width:
        fig.savefig(f'{outdir}/module_{module_id}_etroc_{chip_no}_noise_width.png')
    else:
        fig.savefig(f'{outdir}/module_{module_id}_etroc_{chip_no}_baseline.png')

    plt.close()

    # Create histogram
    fig, ax = plt.subplots(1, 1, figsize=(11, 9))

    # Add CMS labels
    ax.text(0.0, 1.005, "CMS", fontsize=32, color='black',
            horizontalalignment='left', verticalalignment='bottom',
            transform=ax.transAxes, fontweight='bold')
    ax.text(0.12, 1.01, "ETL Preliminary", fontsize=24, color='black',
            horizontalalignment='left', verticalalignment='bottom',
            transform=ax.transAxes, fontstyle='italic')
    ax.text(1.0, 1.01, f"Module {module_id}", fontsize=24, color='black',
            horizontalalignment='right', verticalalignment='bottom',
            transform=ax.transAxes)

    # Add statistics
    mean = np.round(np.mean(matrix), 2)
    std = np.round(np.std(matrix), 2)
    ax.text(0.9, 0.85, rf"$\mu = {mean}$" + '\n' + rf"$\sigma = {std}$",
            fontsize=24, color='black', horizontalalignment='right',
            verticalalignment='bottom', transform=ax.transAxes)

    # Create histogram
    ax.hist(matrix.flatten(),
            bins=np.linspace(0, 16, 17) if noise_width else 20,
            histtype='step', edgecolor='tab:blue', linewidth=2)

    if noise_width:
        ax.set_xlabel('Noise width')
        ax.set_xticks([0, 2, 4, 6, 8, 10, 12, 14, 16])
        ax.set_xticklabels(["0", "2", "4", "6", "8", "10", "12", "14", "16"])
        ax.set_xlim(0, 16)
    else:
        ax.set_xlabel('Baseline')

    ax.set_ylabel('Number of pixels')

    # Save histogram
    if noise_width:
        fig.savefig(f'{outdir}/module_{module_id}_etroc_{chip_no}_noise_width_histogram.png')
    else:
        fig.savefig(f'{outdir}/module_{module_id}_etroc_{chip_no}_baseline_histogram.png')

    plt.close()
    print(f"Saved plots for module {module_id}, ETROC {chip_no}, {'noise_width' if noise_width else 'baseline'}")


def main():
    argParser = argparse.ArgumentParser(description='Plot thresholds from JSON log file')

    argParser.add_argument("--rb", action="store", type=int, default=0,
                          help="Readout board number (default: 0)")
    argParser.add_argument("--json", action="store", type=str,
                          default="runs_133589_133688.json",
                          help="Path to JSON log file (default: runs_133589_133688.json)")
    argParser.add_argument("--outdir", action="store", type=str, default="./results/",
                          help="Output directory for plots (default: ./results/)")
    args = argParser.parse_args()

    # Load JSON file
    print(f"Loading JSON file: {args.json}")
    with open(args.json, 'r') as f:
        data = json.load(f)

    # Get DOCK path from config
    dock_path = data['config']['base_directory']
    print(f"DOCK path: {dock_path}")

    # Process thresholds for the specified rb
    thresholds = data.get('thresholds', {})

    # Filter thresholds for the specified rb
    rb_prefix = f"rb_{args.rb}_"
    processed_count = 0

    for key, values in thresholds.items():
        if key.startswith(rb_prefix):
            # Parse key: rb_X_module_Y_etroc_Z
            parts = key.split('_')
            module_id = int(parts[3])
            chip_no = int(parts[5])

            print(f"\nProcessing {key}:")
            print(f"  Module ID: {module_id}")
            print(f"  Chip No: {chip_no}")

            # Get baseline and noise_width matrices
            baseline = np.array(values['baseline'])
            noise_width = np.array(values['noise_width'])

            # Plot baseline
            plot_threshold_matrix(baseline, module_id, chip_no,
                                 outdir=args.outdir, noise_width=False)

            # Plot noise_width
            plot_threshold_matrix(noise_width, module_id, chip_no,
                                 outdir=args.outdir, noise_width=True)

            processed_count += 1

    if processed_count == 0:
        print(f"\nNo thresholds found for rb_{args.rb}")
    else:
        print(f"\nProcessed {processed_count} ETROC chip(s) for rb_{args.rb}")
        print(f"Plots saved to: {args.outdir}")


if __name__ == "__main__":
    main()
