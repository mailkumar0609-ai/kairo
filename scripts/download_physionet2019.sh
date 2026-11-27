#!/usr/bin/env bash
# Download the open PhysioNet/CinC 2019 sepsis challenge training data
# (~40k ICU stays, 2 hospitals, open access, no credentialing needed).
# License: Open Data Commons Attribution v1.0 — cite the challenge paper.
set -euo pipefail
OUT=${1:-data/raw/physionet2019}
mkdir -p "$OUT"
wget -r -N -c -np -nH --cut-dirs=3 -P "$OUT" \
  https://physionet.org/files/challenge-2019/1.0.0/training/
echo "Done. Files in $OUT (expect training_setA/ and training_setB/)"
