from scan3 import *
for x in(-.04,0,.05,.1):
  for roll in(-.7,):
    for yaw in(0,.3):
      for w in((1,1,1,.12,.06,.06),(1,1,1,.05,.05,.05)):
        o=[]
        for py,bow in((-.725,.22),(-.745,.22),(-.745,.3)):
          pe,re,e=T((.02,.075,.024),(yaw,0,roll),(x,py,-.2),bow,1.2,.48,1.4,w); o.append((round(e[0],3),round(e[1],3),round(e[2],3),round(re,2)))
        print(x,yaw,w[3:],o)
