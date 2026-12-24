---
track: hands
claim: Fingertip sensors added nothing once the body read how far each finger stops short of its command
status: confirmed
evidence: with and without touch differ by at most two wins in 150 on every finished DexJoCo, ALOHA and Adroit bench and on the G1's hands; waiting for touch before lifting made Adroit hammer worse, 100 to 0
breaks: untested with noisy joint readings; the simulator's joint angles are perfect. Under five times the camera error the hammer won 65 with touch and 60 without on 60 seeds, too close to call
---
A finger that stops early is holding something. A pinch that closes too far is empty. Do not add up joint errors with their signs:
finger joints bend opposite ways on contact and cancel.
