#!/bin/sh
jq -rs --arg runs "${1:-}" 'map(select(.via // "" | startswith("learn:") | not)) | reduce .[].payload as $p ({}; .[$p.reflex] = $p) | .[] | [.reflex, .kept, .missed, (.unbet // 0), ((.kept + 9) / (.kept + .missed + 10) * 1000 | round / 1000), .rev, (.wanted // 0), (.chosen // 0), (.void // 0)] + if $runs == "" then [] else [(.surprise // 0), (.runs // [] | tojson)] end | @tsv'
