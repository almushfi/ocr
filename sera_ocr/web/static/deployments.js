const headers=()=>({Authorization:`Bearer ${document.getElementById("api-key").value}`,"X-SERA-User-ID":document.getElementById("user-id").value});
async function load(){for(const [id,url] of [["targets","/api/v1/deployment-targets"],["dashboard","/api/v1/operations/dashboard"]]){const r=await fetch(url,{headers:headers()});document.getElementById(id).textContent=JSON.stringify(await r.json(),null,2)}}
document.getElementById("refresh").onclick=load;load();
