"""Run the V3 worker against one saved frozen input."""

import json
import sys

sys.path.insert(0, sys.argv[1])

from core.teacher_v3_runtime import analyze


try:
    result = analyze(json.load(sys.stdin))
except (KeyError, TypeError, ValueError) as error:
    result = {'error': str(error)}
print(json.dumps(result, ensure_ascii=False, allow_nan=False))
