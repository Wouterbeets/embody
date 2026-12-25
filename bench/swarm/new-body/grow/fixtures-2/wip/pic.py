import bench,sys
from bench import *
bench.TMAX=int(sys.argv[2]); run_cabinet(int(sys.argv[1]),pic=int(sys.argv[3]),verbose=False)
