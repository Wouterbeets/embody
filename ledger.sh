#!/bin/sh
jq -rs 'map(select(.via // "" | startswith("learn:") | not)) | reduce .[].payload as $p ({}; .[$p.reflex] = $p) | .[] | [.reflex, .kept, .missed, (.unbet // 0), ((.kept + 9) / (.kept + .missed + 10) * 1000 | round / 1000), .rev, (.wanted // 0), (.chosen // 0), (.void // 0)] | @tsv'
