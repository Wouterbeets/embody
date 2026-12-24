cd ~/w; OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MUJOCO_GL=egl /home/user/sim/venv/bin/python bench_rooms.py --body body "$@"
