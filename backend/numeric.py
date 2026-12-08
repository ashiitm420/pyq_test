"""Exact source strings and decimal/fraction/range scoring without evaluation."""
import re
from decimal import Decimal,InvalidOperation
from fractions import Fraction
NUM=r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?(?:\s*/\s*[+-]?\d+(?:\.\d+)?)?'
def number(value):
    s=str(value).strip().replace('−','-')
    if not re.fullmatch(NUM,s):raise ValueError('Not a finite numeric value')
    if '/' in s:
        a,b=s.split('/');d=Decimal(a.strip())/Decimal(b.strip())
    else:d=Decimal(s)
    if not d.is_finite():raise ValueError('Not finite')
    return d

def parse_numeric_key(raw):
    raw=raw.strip();s=raw.replace('−','-').replace('–','-')
    # Portal exports join accepted answers with <sa_ans_sep>. Two close values
    # (e.g. 0.79 and 0.81 for "correct to one decimal place") are the ends of an
    # accepted range; anything else is a list of exact accepted values.
    if re.search(r'<\s*sa_ans_sep\s*>',s,re.I):
        parts=[p.strip() for p in re.split(r'<\s*sa_ans_sep\s*>',s,flags=re.I) if p.strip()]
        if not parts or any(not re.fullmatch(NUM,p) for p in parts):raise ValueError('Unrecognized explicit numeric key')
        values=[number(p) for p in parts]
        if len(parts)==2 and values[0]<values[1] and (values[1]-values[0])<=Decimal('0.1')*max(abs(values[0]),abs(values[1])):
            return {'kind':'range','raw':raw,'lower':parts[0],'upper':parts[1],'inclusive':True}
        return {'kind':'values','raw':raw,'values':parts}
    # Explicit inclusive range; signs remain part of individual numbers.
    m=re.fullmatch(r'\s*\[?\s*('+NUM+r')\s*(?:to|:|through|(?<=\d)\s+-\s+)\s*('+NUM+r')\s*\]?\s*',s,re.I)
    if m:
        lo,hi=m[1],m[2]
        if number(lo)>number(hi):raise ValueError('Reversed source numeric range')
        return {'kind':'range','raw':raw,'lower':lo,'upper':hi,'inclusive':True}
    vals=re.split(r'\s*(?:;|,|\bor\b|\|)\s*',s)
    if not vals or any(not re.fullmatch(NUM,v) for v in vals):raise ValueError('Unrecognized explicit numeric key')
    for v in vals:number(v)
    return {'kind':'values','raw':raw,'values':vals}

def numeric_correct(answer,key,tolerance=0):
    value=number(answer);tol=number(tolerance or 0)
    if isinstance(key,dict):
        if key.get('kind')=='alternatives':return any(numeric_correct(answer,k,tolerance) for k in key['keys'])
        if key.get('kind')=='range':return number(key['lower'])<=value<=number(key['upper'])
        if key.get('kind')=='values':return any(abs(value-number(v))<=tol for v in key['values'])
        raise ValueError('Unknown numeric key structure')
    return abs(value-number(key))<=tol


def parse_numeric_answer_block(raw):
    """Read explicit key lines; discard only a positively identified next section.

    Unknown trailing text stays an error. This never infers keys from question text.
    """
    lines=[line.strip() for line in raw.splitlines() if line.strip()]
    keys=[]
    for line in lines:
        try:keys.append(parse_numeric_key(line))
        except (ValueError,ArithmeticError):break
    if not keys:raise ValueError('Missing or invalid explicit numeric key')
    tail=lines[len(keys):]
    if tail:
        # A section title may immediately precede its labelled numeric Section Id.
        if not re.fullmatch(r'(?:Sub-)?Section\s+Id\s*:\s*\d+',tail[0],re.I):
            if not re.fullmatch(r'[^\W\d_][^:\n]{0,149}',tail[0],re.UNICODE):
                raise ValueError('Ambiguous text after numeric key')
            tail=tail[1:]
        if not tail or not re.fullmatch(r'(?:Sub-)?Section\s+Id\s*:\s*\d+',tail[0],re.I):
            raise ValueError('Unrecognized text after numeric key')
    clean='\n'.join(lines[:len(keys)])
    return keys[0] if len(keys)==1 else {'kind':'alternatives','raw':clean,'keys':keys}
