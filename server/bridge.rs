// Compatibility path for upstream revisions with a different file ABI.
// Caller owns PCM until this synchronous call returns.
use tinyasr::{Files,Models,Transcription};
use std::{fs,slice};

#[no_mangle]
pub extern "C" fn open_model(mixed: bool) -> *mut Models {
    let name=if mixed {"en-fa"} else {"fa"};
    let Ok(asr)=fs::read(format!("/models/{name}.tzf")) else {return std::ptr::null_mut()};
    let Ok(vad)=fs::read("/models/silero_vad.onnx") else {return std::ptr::null_mut()};
    match Models::load(Files{asr:&asr,vad:&vad}) {
        Ok(m)=>Box::into_raw(Box::new(m)),
        Err(_)=>std::ptr::null_mut()
    }
}
#[no_mangle]
pub unsafe extern "C" fn transcribe(m:*const Models,pcm:*const f32,n:usize,
    emit:extern "C" fn(f32,f32,*const u8,usize)) {
    let model=&*m;
    let audio=slice::from_raw_parts(pcm,n);
    for part in Transcription::new(model,audio,&model.langs(),4) {
        for w in part {
            emit(w.start,w.end,w.text.as_ptr(),w.text.len());
        }
    }
}
