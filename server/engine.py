import ctypes as c
import json,re
from pathlib import Path
from functools import lru_cache
from media import RATE, chunks, segments

P,S,F,N=c.c_void_p,c.c_char_p,c.c_float,c.c_size_t
Emit=c.CFUNCTYPE(None,F,F,P,N)

def bind(lib,name,out,*args):
    fn=getattr(lib,name)
    fn.argtypes=args
    fn.restype=out
    return fn

def unpack(event):
    if isinstance(event,list):
        if len(event)>=3 and isinstance(event[0],str) and isinstance(event[1],(int,float)):
            yield event[1],event[2],event[0]
        elif len(event)>=3 and isinstance(event[2],str) and isinstance(event[0],(int,float)):
            yield event[0],event[1],event[2]
        else:
            for item in event:
                yield from unpack(item)
    if isinstance(event,dict):
        text=event.get("text",event.get("w",event.get("t")))
        a=event.get("start",event.get("s",event.get("t0")))
        b=event.get("end",event.get("e",event.get("t1")))
        if isinstance(text,str) and a is not None and b is not None and "words" not in event:
            yield a,b,text
        else:
            for item in event.values():
                yield from unpack(item)

class Native:
    """Read prototypes from the exact checkout. Reject unsupported signatures."""
    def __init__(self,lang):
        lib=c.CDLL("/models/libtinyasr.so")
        h=re.sub(r"/\*.*?\*/|//[^\n]*","",Path("/models/tinyasr.h").read_text(),flags=re.S)
        def function(name):
            name="tinyasr_"+name
            match=re.search(r"([\w\s*]+?)\b"+name+r"\s*\(([^()]*)\)\s*;",h)
            ret,args=match.groups()
            def kind(a):
                if "*" in a:
                    return S if "char" in a else P
                if "size_t" in a or "64_t" in a:
                    return N
                if re.search(r"\bvoid\b",a):
                    return None
                if "float" in a:
                    return F
                if "double" in a:
                    return c.c_double
                return c.c_int
            parts=args.split(",")
            return bind(lib,name,kind(ret),*map(kind,parts)),parts
        load,params=function("load_file")
        def value(arg,idx):
            if "char" in arg:
                if "vad" in arg: return b"/models/silero_vad.onnx"
                if idx==0: return f"/models/{lang}.tzf".encode()
                if "lang" in arg or "code" in arg: return b"fa"  # file_new accepts one primary language, also for en-fa
                return None
            if "*" in arg: return None
            return 4 if "beam" in arg else 1 if "thread" in arg else 0
        if load.restype!=P or list(load.argtypes[:2])!=[S,S]:
            raise ValueError(params)
        self.model=load(*(value(a,i) for i,a in enumerate(params)))
        if not self.model: raise ValueError("load")
        self.new,params=function("file_new")
        self.opts=[value(a,i) for i,a in enumerate(params) if i]
        self.push,_=function("file_push")
        self.next,_=function("file_next")
        self.finish,_=function("file_finish")
        self.free,_=function("file_free")
        if (self.new.restype!=P or self.next.restype!=S or len(self.push.argtypes)!=3
                or any(len(f.argtypes)!=1 for f in (self.next,self.finish,self.free))):
            raise ValueError("unsupported file ABI")
        if hasattr(lib,"tinyasr_string_free"):
            self.release=bind(lib,"tinyasr_string_free",None,P)
        else:
            self.release=None
        for fn in (self.push,self.next,self.finish):
            fn.json=fn.restype==S
            if fn.json: fn.restype=P

    def recognize(self,stream):
        f=self.new(self.model,*self.opts)
        if not f: raise ValueError("file")
        def read(fn,*args):
            raw=fn(f,*args)
            if not raw or not fn.json: return []
            try:
                data=c.string_at(raw)
                return list(unpack(json.loads(data))) if data else []
            finally:
                if self.release: self.release(raw)
        def drain():
            while words:=read(self.next):
                yield from words
        try:
            for block in stream:
                pcm=(F*(len(block)//4)).from_buffer_copy(block)
                yield from read(self.push,pcm,len(pcm))
                yield from drain()
            yield from read(self.finish)
            yield from drain()
        finally:
            self.free(f)

class Bridge:
    def __init__(self,lang):
        lib=c.CDLL("/models/libwordbridge.so")
        self.model=bind(lib,"open_model",P,c.c_bool)(lang=="en-fa")
        if not self.model: raise ValueError("model")
        self.run=bind(lib,"transcribe",None,P,P,N,Emit)

    def recognize(self,stream):
        buf=bytearray()
        offset=0
        def batch():
            words=[]
            def emit(a,b,p,n):
                words.append((offset+a,offset+b,c.string_at(p,n).decode()))
            pcm=(F*(len(buf)//4)).from_buffer(buf)
            self.run(self.model,pcm,len(pcm),Emit(emit))
            return words
        for block in stream:
            buf.extend(block)
            if len(buf)>=RATE*4*45:
                yield from batch()
                offset+=len(buf)/(4*RATE)
                buf=bytearray()
        if buf: yield from batch()

@lru_cache(maxsize=2)
def model(lang):
    return (Bridge if Path("/models/bridge").exists() else Native)(lang)

def transcribe(path,samples,lang,progress):
    def audio():
        total=0
        for block in chunks(path):
            total+=len(block)//4
            yield block
            progress(5+90*total//samples)
    return segments(model(lang).recognize(audio()),round(samples/16))

if __name__=="__main__":
    from media import decode
    wav=Path("/tmp/test.wav")
    count=decode(Path("/tmp/fa.wav"),wav)
    for lang in ("fa","en-fa"):
        rows=transcribe(wav,count,lang,lambda _:None)
        assert any(re.search("[آ-ی]",r["text"]) for r in rows)
        print("TinyASR smoke passed",lang,len(rows))
