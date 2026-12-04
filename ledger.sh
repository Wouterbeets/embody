#!/bin/sh
jq -rs 'reduce .[].payload as $p ({}; .[$p.reflex] = $p) | .[] | [.reflex, .kept, .missed, (.unbet // 0), ((.kept + 9) / (.kept + .missed + 10) * 1000 | round / 1000), .rev] | @tsv'
