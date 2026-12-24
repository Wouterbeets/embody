---
track: g1-floor
claim: Half an hour of search over 62 numbers on 4 CPU cores makes a GPU-trained walking network better at every family it was tested on
status: confirmed
evidence: exam g1-floor/001, 0.883 to 0.913 on 60 fresh trials and 0.885 to 0.915 on 150 more; slippery +0.08, the other four +0.015 to +0.023; effort lower
breaks: falls during the get-up stay, because another network is in charge there; not tried in a kitchen
---
The gain was larger in the exam than in practice (+0.024 to +0.027), so the search did not feed on its own trials. A good reason: it chose its result on episodes
it had never played, and it practised all families equally. Try this on any trained network that meets a slightly different robot, before asking for a GPU.
