"use client"
import {useEffect,useRef,useState} from "react"
import {api,clock,fa,states,Job} from "./common"
import {Download,Play,Pause,Save,ArrowRight} from "lucide-react"
export default function Editor({id}:{id:string}){
 const [job,J]=useState<Job>(),[error,E]=useState(""),[ms,M]=useState(0),[playing,P]=useState(false)
 const [dirty,D]=useState(false),[saving,S]=useState(false),[saved,V]=useState(false)
 const audio=useRef<HTMLAudioElement>(null),rev=useRef(0),lock=useRef(false),edits=useRef(0)
 const path="jobs/"+encodeURIComponent(id)
 useEffect(()=>{
 let active=true,t:ReturnType<typeof setTimeout>
 async function load(){
 try{
 const result:Job=await api(path)
 if(!active)return
 J(result);rev.current=result.version
 if(!["ready","failed"].includes(result.state))t=setTimeout(load,950)
 }catch{if(active)E("فایل در دسترس نیست. از داشبورد دوباره باز کنید.")}
 }
 load()
 return()=>{active=false;clearTimeout(t)}
 },[path])
 async function save(){
 if(!dirty||!job||lock.current)return
 const n=edits.current
 lock.current=true;S(true);E("")
 try{
 const r=await api(path,{texts:job.rows.map(x=>x.text),version:rev.current},"PUT")
 rev.current=r.version
 if(n===edits.current){D(false);V(true)}
 }catch(e){E(e instanceof Error?e.message:"ذخیره نشد. دوباره تلاش کنید.")}
 finally{S(false);lock.current=false}
 }
 useEffect(()=>{
 if(!dirty)return
 function warn(e:BeforeUnloadEvent){e.preventDefault();e.returnValue=""}
 function pending(){if(!lock.current&&!error)void save()}
 window.addEventListener("beforeunload",warn)
 window.addEventListener("hashchange",pending)
 const t=!saving&&!error?setTimeout(save,650):undefined
 return()=>{clearTimeout(t);window.removeEventListener("beforeunload",warn);window.removeEventListener("hashchange",pending)}
 },[job,dirty,saving,error])
 function play(start?:number){
 const a=audio.current!
 if(start!==undefined)a.currentTime=start/1000
 if(start===undefined&&!a.paused)a.pause()
 else a.play().catch(()=>E("پخش نشد. اتصال را بررسی و صفحه را تازه کنید."))
 }
 return <section><a className="back" href="#dashboard"><ArrowRight/>داشبورد</a>
 {error&&<div role="alert">{error}</div>}
 {!job?!error&&"در حال دریافت فایل…":<>
 <h1><bdi>{job.name}</bdi></h1>
 {job.state==="failed"?<div className="card"><p role="alert">{job.error}</p><a className="primary" href="#upload">انتخاب فایل دیگر</a></div>
 :job.state!=="ready"?<div className="card center"><p role="status">{states[job.state]} · {fa(job.progress)}٪</p><progress max={100} value={job.progress}/><p>می‌توانید از داشبورد وضعیت را پیگیری کنید.</p></div>
 :<>
 <div className="card player">
 <audio ref={audio} preload="metadata" src={"/api/"+path+"/audio"} onTimeUpdate={e=>M(e.currentTarget.currentTime*1000)} onPlay={()=>P(true)} onPause={()=>P(false)}/>
 <div className="row" dir="ltr"><button className="primary" aria-label={playing?"مکث":"پخش"} onClick={()=>play()}>{playing?<Pause/>:<Play/>}</button>
 <time>{clock(ms)}</time><input type="range" aria-label="موقعیت صدا" min={0} step={50} max={job.duration} value={ms} onChange={e=>{const n=+e.target.value;audio.current!.currentTime=n/1000;M(n)}}/><time>{clock(job.duration)}</time></div>
 <div className="row wrap tools"><span role="status">{saving?"در حال ذخیره…":dirty?"تغییر ذخیره‌نشده":saved?"ذخیره شد":"متن آماده است"}</span>
 {dirty?<button disabled={saving} onClick={save}><Save/>ذخیره</button>:<div className="flex gap-3">{["TXT","SRT"].map(f=><a key={f} download className="outline" href={"/api/"+path+"/download/"+f.toLowerCase()}><Download/>{f}</a>)}</div>}</div></div>
 <p>برای شنیدن هر بخش، زمان آن را بزنید. ویرایش‌ها خودکار ذخیره می‌شوند.</p>
 {!job.rows.length&&<p>در این بخش گفتاری شناسایی نشد. اعتباری کسر نشد.</p>}
 <div className="card lines">{job.rows.map((r,i)=><div className={ms>=r.start&&ms<r.end?"active":""} key={i}>
 <button onClick={()=>play(r.start)}><time>{clock(r.start)}</time></button>
 <textarea aria-label={"متن بخش "+fa(i+1)} rows={2} maxLength={1000} value={r.text} onChange={e=>{
 const rows=job.rows.slice();rows[i]={...r,text:e.target.value}
 edits.current++;J({...job,rows});D(true);E("")
 }}/></div>)}</div></>}
 </>}
 </section>
}
