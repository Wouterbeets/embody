---
track: all
claim: Compare pictures and states byte for byte before trusting a faster simulator
status: practice
evidence: closing robosuite's unused renderer made a kitchen trial 1.7 times faster because the robot's own camera had gone black; a blind test body behaved exactly as before
breaks: never
---
The states matched on every tick, because the test body had no eyes. Only the picture showed the fault. Freeing the spare renderer's textures, and leaving its
context open, saves the same 1.3 GB and keeps every pixel. Hiding what lies outside the camera's view is safe only while no light casts shadows.
