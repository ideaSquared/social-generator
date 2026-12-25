#!/bin/sh
# film.sh <set.py> <shot,shot|all> [still times] [check]    shows errors and progress only
set -o pipefail          # Blender's own exit code, not that of grep, or a failed render looks like a good one
"/c/Program Files/Blender Foundation/Blender 5.3/blender.exe" -b --factory-startup --python-exit-code 1 -P "$1" -- "$2" $3 $4 2>&1 | { grep -vE "^(Fra|FBX|Blender)|Saved:|Deprecat|use_nodes|^ *$" || true; }
