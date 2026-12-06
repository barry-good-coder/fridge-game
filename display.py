"""Shared display policy. Computation always retains unrounded SI values."""
import math
import re
SUP = str.maketrans('-+0123456789', '⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹')
UNSUP = str.maketrans('⁻⁺⁰¹²³⁴⁵⁶⁷⁸⁹', '-+0123456789')

def sci(value, unit=''):
    if not math.isfinite(value): return '—'
    mantissa, exponent = f'{value:.3e}'.split('e')
    number=mantissa if int(exponent)==0 else f'{mantissa} × 10{str(int(exponent)).translate(SUP)}'
    return number + (f' {unit}' if unit else '')

def parse_number(text):
    text=text.strip().translate(UNSUP).replace(' ', '').replace('×','*')
    match=re.fullmatch(r'([+-]?(?:\d+(?:\.\d*)?|\.\d+))(?:\*10\^?([+-]?\d+))?',text)
    if match:
        return float(match[1])*10**int(match[2] or 0)
    value=float(text)
    if not math.isfinite(value): raise ValueError('Enter a finite value')
    return value

def axis_sci(value, position=None):
    if not math.isfinite(value): return ''
    mantissa, exponent=f'{value:.3e}'.split('e')
    return rf'${mantissa}$' if int(exponent)==0 else rf'${mantissa}\times10^{{{int(exponent)}}}$'
