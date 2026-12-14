#!/bin/sh
jq -rs '
  reduce .[] as $e ({};
    if $e.name == "capability.retired" then (if $e.payload.type == "command" then del(.[$e.payload.name]) else . end)
    elif $e.name == "command.declared" then .[$e.payload.name].resident = ($e.payload.resident // "")
    elif $e.payload.type == "command" then .[$e.payload.name].head = ($e.payload.script[0:4000])
    else . end)
  | to_entries[] | .key as $n | .value
  | ((.head // "") | split("\n") | .[:(map(test("^(#|$)") | not) | index(true)) // length] | map(capture("^# (?<k>when|expect|within|hold|for|owns|after|every|fallback|sense|on|resident|want|tree|pos|async): *(?<v>.*)$") | [$n, .k, .v])) as $hs
  | (if (.resident // "") != "" and ($hs | any(.[1] == "resident") | not) then [[$n, "resident", .resident]] else [] end) + $hs
  | .[] | @tsv'
