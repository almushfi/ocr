const headers={Authorization:`Bearer ${localStorage.getItem("sera_api_key")||""}`,"X-SERA-User-ID":localStorage.getItem("sera_user_id")||"test-user"};
async function load(){for(const [id,url] of [["targets","/api/v1/deployment-targets"],["dashboard","/api/v1/operations/dashboard"]]){const r=await fetch(url,{headers});document.getElementById(id).textContent=JSON.stringify(await r.json(),null,2)}}
document.getElementById("refresh").onclick=load;load();
