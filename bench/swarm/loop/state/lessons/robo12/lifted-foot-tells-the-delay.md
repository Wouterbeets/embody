---
track: robo12
claim: A walker can measure its own total delay to 0.4 ms within one second, from how a lifted foot answers its ankle motors
status: practice
evidence: 48 trials: mean absolute error 0.41 ms, worst 1.0 ms after 1 s, correlation with the drawn delay 0.98; it separates 0 from 2 from 16 ms
breaks: readings taken while the ankle leans on its stop must be left out, or the fit explains 20% of the motion instead of 99%. The ankle alone is not enough on every gait: on the planner it heard 4 to 5 ms too little until the swinging shank was counted (full row of the mass matrix), then 0.4 ms off on 120 trials
---
The ankle of a foot in the air is a plant the body knows: speed changes by torque over a fixed inertia. Keep 81 guesses (age of the senses times time constant of the motors), let each say which past command
should have caused this tick's change of speed, and keep the guess with the smallest error. No probing motion is needed. The total is sharp, its split into motors and senses less so.
The mistake that cost time: in this gait the knee folds so far that the ankle hits its 45 degree stop, and the stop's force looked like a wrong model.
