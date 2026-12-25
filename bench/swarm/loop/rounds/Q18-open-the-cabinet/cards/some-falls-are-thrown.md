---
track: kitchen
claim: Some of the falls at the cabinet are not lost balance: the contact force jumps from under 200 N to over 100,000 N within four ticks and the robot is thrown a metre
status: practice
evidence: five such spikes in the first 47 visits scored for this round, in kitchens 16, 19, 31 and 50, one of them with the unchanged champion; three were followed by a fall
breaks: the cause is open. Two spikes came with no listed contact at all, two while a hand was squeezed against something, so better balance would not have saved these
---
Look at `private/contacts.tsv` round the tick of a fall before you blame the stance (`tools/force_spikes.py` does it for a folder of visits).
A robot that loses balance leans for half a second. A thrown one stands at 0.9996 upright and is 12 cm lower 0.1 s later.
In kitchens 16 and 50 the thrown falls came while the arm was folding back after a push on a half-open door.
The log lists only what the robot touches in the kitchen, so a hand pressed into the robot's own body would not show. That is the first thing to check.
