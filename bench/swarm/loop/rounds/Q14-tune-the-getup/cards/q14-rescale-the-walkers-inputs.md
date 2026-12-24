---
track: g1-floor
claim: After its last layer is tuned, rescaling the inputs of the walking network gains about as much again as a third of the first tuning
status: practice
evidence: +0.0105 (se 0.0022) on 150 full unseen episodes, every family up, slippery +0.027; 63 more numbers, 32 generations, 32 minutes
breaks: it was still climbing at the end, so the limit is not known
---
One log gain per input group (left and right together) and four offsets. Search it from the tuned network, starting from stands that the current get-up reaches.
A rank-8 change of the last layer (232 numbers) from there gave only +0.002 (se 0.001) after 24 generations and was dropped; it was cut off after about 20 of 30 minutes.
