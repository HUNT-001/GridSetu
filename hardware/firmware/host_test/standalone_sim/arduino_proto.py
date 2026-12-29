"""Mimic the Arduino IDE preprocessor: add '#include <Arduino.h>' and a prototype for every top-level
function, inserted just above the first function definition (that is what the IDE does)."""
import re, sys
src = open(sys.argv[1]).read().split('\n')
fn = re.compile(r'^(?!\s)(?!return\b|else\b|if\b|for\b|while\b|switch\b|typedef\b|struct\b|enum\b|class\b)[A-Za-z_][\w\s\*&:<>,]*?\b([A-Za-z_]\w*)\s*\(([^;{}]*)\)\s*\{')
protos, first = [], None
for i, line in enumerate(src):
    m = fn.match(line)
    if m and '=' not in line.split('(')[0]:
        protos.append(line[:line.rindex('{')].rstrip() + ';')
        if first is None: first = i
out = src[:first] + ['#line 1 "prototypes"'] + protos + src[first:]
open(sys.argv[2], 'w').write('#include <Arduino.h>\n' + '\n'.join(out))
print(f"{len(protos)} prototypes inserted above line {first + 1}")
