unsigned clear31(unsigned v){return v & 0x7fffffffU;}
unsigned clear30(unsigned v){return v & 0xbfffffffU;}
unsigned clear4(unsigned v){return v & 0xffffffefU;}
unsigned clear0(unsigned v){return v & 0xfffffffeU;}
unsigned low30(unsigned v){return v & 0x3fffffffU;}
unsigned req31(unsigned v){return(v & 0x7fffffffU)|0x80000000U;}
unsigned req30(unsigned v){return(v & 0xbfffffffU)|0x80000000U;}
