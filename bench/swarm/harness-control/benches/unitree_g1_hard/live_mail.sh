#!/bin/bash
# live_mail.sh HH_FOLDER SEED TAG: one real-time run whose mind is an agent answering through the mailbox
# then, in the agent: python3 mindbox.py wait RUN ; edit ; python3 mindbox.py done RUN
cd "$(dirname "$0")"; T=$(realpath ../../tools)
/home/user/venv/bin/python run.py --hh $1 --wall --no-rt --arms dual_stack --seeds $2 --mind "$T/mindbox.py serve" --timeout 3000 --bet min --hh-arg=--live --keep --tag $3 --out results/live_mail.json "${@:4}"
