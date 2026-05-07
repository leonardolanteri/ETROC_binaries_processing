#!/bin/bash

# Set the range of run numbers
START=135190
END=135205
RB=0
cd ..
# Loop through the range
for ((i=START; i<=END; i++)); do
    echo "Processing run $i..."
    python major_lazer.py etroc-binary hitmap --run_num "$i" --rb "$RB"
done


