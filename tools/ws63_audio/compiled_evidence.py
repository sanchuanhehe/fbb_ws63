"""Shared exact nm FUNC ranges and direct instruction evidence, not a CFG proof."""
import re
from stack_audit import instructions


class Functions:
    def __init__(self,assembly,symbols):
        self.insns=instructions(assembly);self.symbols=[]
        for line in symbols.splitlines():
            p=line.split()
            if len(p)==4 and p[2] in ('T','t'):
                self.symbols.append((int(p[0],16),int(p[1],16),p[3]))

    def code(self,name,part=False):
        found=[r for r in self.symbols if r[2]==name or part and r[2].startswith(name+'.')]
        if len(found)!=1:raise ValueError('missing/ambiguous compiled FUNC '+name)
        start,size,label=found[0];body=[x for x in self.insns if start<=x[0]<start+size]
        if not size or not body:raise ValueError('empty compiled FUNC '+label)
        return body

    def pointer(self,body,name,register):
        found=[r[0] for r in self.symbols if r[2]==name]
        return len(found)==1 and literal(body,found[0],register)


def edge(body,name):
    return any(op in ('jal','jal16','call','tail','j','j16') and
        re.search(r'<'+re.escape(name)+r'>$' ,arg) for _,op,arg in body)


def literal(body,value,register=None):
    for _,op,arg in body:
        if op not in ('li','l.li'):continue
        fields=arg.split(',')
        if len(fields)!=2 or register and fields[0]!=register:continue
        try:
            if int(fields[1],0)==value:return True
        except ValueError:pass
    return False
