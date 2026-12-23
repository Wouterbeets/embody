# Usage: bash interaction_review_chain.sh KIT INTERACTION_DIR REVIEW_NONCE
# Writes parts/*.json, one process per policy, four at a time. interaction_review_receipts.json holds the same rows, grouped by world.
K=$1; I=$2; R=$3; N=$(cat "$I/NONCE.txt"); V="python3 -I -B interaction_review_run.py $K $I"; mkdir -p parts
{
for p in control A B AB; do echo "python3 -I -B $I/run.py $K 'parts/primary.$p.json' $N 40 '$p' --seconds 900"; done
for p in control A B AB "late doubt only" "early doubt only" "late time only" "early time only" "late stamp" "early stamp" "late sd15" "late sd50"; do echo "$V 'parts/fresh.$p.json' $R 20 '$p' '{}' 900"; done
for p in "early perfect" "late perfect"; do echo "$V 'parts/errors15.$p.json' $N-errors 12 '$p' '{\"scale\":[1.5,1.5]}' 900"; done
for s in 1.0 1.25; do for p in control A "early perfect" "late perfect"; do echo "$V 'parts/errors$s.$p.json' $R-e$s 12 '$p' '{\"scale\":[$s,$s]}' 900"; done; done
} | tr '\n' '\0' | xargs -0 -P 4 -I{} bash -c '{}'
echo DONE
