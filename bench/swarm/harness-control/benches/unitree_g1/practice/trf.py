import opt_fine as opt,json,sys
p={**opt.ctl.default(),**json.load(open(sys.argv[1]))["p"]}; print(opt.ep(p,T=12,trace=True))
