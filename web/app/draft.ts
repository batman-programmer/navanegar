// The per-tab key survives a redirect, but isn't shared with unrelated sessions.
const key="navanegar-draft"
export async function draft(action:"save"|"read"|"clear",file?:File):Promise<File|undefined>{
 let id=sessionStorage.getItem(key)
 if(!id&&action==="clear")return
 if(!id&&action==="save"){id=crypto.randomUUID();sessionStorage.setItem(key,id)}
 const db=await new Promise<IDBDatabase>((resolve,reject)=>{
  const req=indexedDB.open("navanegar-pending",1)
  req.onupgradeneeded=()=>req.result.createObjectStore("files")
  req.onsuccess=()=>resolve(req.result)
  req.onerror=()=>reject(req.error)
 })
 try{
  return await new Promise<File|undefined>((resolve,reject)=>{
   const tx=db.transaction("files","readwrite"),store=tx.objectStore("files")
   let value:File|undefined
   tx.oncomplete=()=>{if(action==="clear")sessionStorage.removeItem(key);resolve(value)}
   tx.onabort=()=>reject(tx.error)
   const all=store.openCursor()
   all.onsuccess=()=>{
    const c=all.result
    if(!c)return
    if(c.value.until<=Date.now()||(c.key===id&&action==="clear"))c.delete()
    else if(action==="read"&&c.key===id)value=c.value.file
    c.continue()
   }
   if(action==="save")store.put({file,until:Date.now()+86400000},id!)
  })
 }finally{db.close()}
}
