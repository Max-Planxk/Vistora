"use strict";
const byId = id => document.getElementById(id);
const modelNames = {popularity:"Popularity",weighted:"Weighted rating",content:"Genre content",user_knn:"User-KNN",item_knn:"Item-KNN",als:"Matrix factorization (ALS)"};
const scoreNames = {rating_count:"Rating count",weighted_rating:"Weighted rating",cosine_similarity:"Cosine similarity",predicted_rating:"Predicted rating",raw_als_ranking_score:"Raw ALS score"};
const genreName = value => value === "sci_fi" ? "Sci-fi" : value === "film_noir" ? "Film noir" : value === "childrens" ? "Children's" : value.replaceAll("_"," ").replace(/^./, x => x.toUpperCase());
const textEl = (tag,text,cls) => {const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e;};
const activeRequests = new Map();
let evaluation = null;
const currentView = document.body.dataset.page;
let artworkIndex = new Map();
let tmdbEnabled = false;
let artObserver;
const artQueue = [];
let activeArt = 0;
const artCache = new Map();
const WATCHLIST_KEY = "vistora.watchlist.v1";
let watchlist = new Map();
try { const saved = JSON.parse(localStorage.getItem(WATCHLIST_KEY) || "[]"); if (Array.isArray(saved)) for (const movie of saved) if (movie && Number.isInteger(movie.movie_id) && typeof movie.title === "string" && Array.isArray(movie.genres)) watchlist.set(movie.movie_id,movie); } catch {}
let benchmarkLoading = false;
async function api(path, options={}) {
  const response=await fetch(path,{...options,headers:{"Accept":"application/json",...(options.headers||{})}});
  const data=await response.json().catch(()=>null);
  if(!response.ok){
    const detail=data?.detail;
    const message=typeof detail==="string"?detail:Array.isArray(detail)?detail.map(e=>e.msg).join("; "):"Request failed ("+response.status+").";
    throw new Error(message);
  }
  if(data===null)throw new Error("The API did not return JSON.");
  return data;
}
function status(id,message="",error=false){ const e=byId(id);e.textContent=message;e.classList.toggle("error",error); }
function count(id,n){byId(id).textContent=n+" "+(n===1?"film":"films");}
function startRequest(key){activeRequests.get(key)?.abort();const c=new AbortController();activeRequests.set(key,c);return c;}
function isCurrent(key,c){return activeRequests.get(key)===c&&!c.signal.aborted;}
function saveWatchlist(){
  try { localStorage.setItem(WATCHLIST_KEY,JSON.stringify([...watchlist.values()])); return true; }
  catch { return false; }
}
function paintSave(button,movie){
  const saved=watchlist.has(movie.movie_id);
  button.textContent=saved?"✓":"＋";
  button.classList.toggle("saved",saved);
  button.setAttribute("aria-pressed",String(saved));
  button.setAttribute("aria-label",saved?"Remove "+movie.title+" from watchlist":"Save "+movie.title+" to watchlist");
  button.title=saved?"Remove from watchlist":"Save to watchlist";
}
function toggleSaved(movie,button){
  if(watchlist.has(movie.movie_id))watchlist.delete(movie.movie_id);else watchlist.set(movie.movie_id,movie);
  const persisted=saveWatchlist();paintSave(button,movie);
  if(!persisted)button.title="Browser storage unavailable; only saved for this page.";
  if(currentView==="/watchlist")renderWatchlist();
}
function applyArtwork(img,credit,row){
  if(!row || !(/^(?:\/static\/artwork\/[a-z0-9-]+\.webp|https:\/\/image\.tmdb\.org\/t\/p\/w500\/[A-Za-z0-9_-]+\.jpg)$/.test(row.url)))return;
  img.src=row.url;
  img.alt="Movie poster for "+row.title;
  img.hidden=false;
  img.addEventListener("load",()=>img.parentElement.classList.add("has-poster"),{once:true});
  img.addEventListener("error",()=>{img.hidden=true;credit.hidden=true;img.parentElement.classList.remove("has-poster");},{once:true});
  if(row.source && /^https:\/\/(?:commons\.wikimedia\.org|www\.themoviedb\.org)\//.test(row.source)){
    credit.href=row.source;credit.textContent=row.credit+" ↗";credit.hidden=false;
  }
}
function pumpArtwork(){
  while(activeArt<3 && artQueue.length){
    const {img,credit,id}=artQueue.shift();
    if(!img.isConnected)continue;
    activeArt++;
    const cached=artCache.get(id);
    const promise=cached||api("/api/artwork/"+id).catch(()=>null);
    artCache.set(id,promise);
    promise.then(row=>{if(img.isConnected)applyArtwork(img,credit,row);}).finally(()=>{activeArt--;pumpArtwork();});
  }
}
function requestArtwork(img,credit,movie){
  const local=artworkIndex.get(movie.movie_id);
  if(local){applyArtwork(img,credit,local);return;}
  if(!tmdbEnabled)return;
  img._artJob={img,credit,id:movie.movie_id};
  if(artObserver)artObserver.observe(img.parentElement);else{artQueue.push(img._artJob);pumpArtwork();}
}
function cards(id, movies){
  const container=byId(id);
  container.replaceChildren();
  for(const [index,movie] of movies.entries()){
    const fragment=byId("movie-template").content.cloneNode(true);
    fragment.querySelector(".poster").style.setProperty("--hue", String((movie.movie_id*61)%360));
    fragment.querySelector(".rank").textContent=String(index+1).padStart(2,"0");
    fragment.querySelector(".poster-number").textContent=String(movie.movie_id).padStart(3,"0");
    fragment.querySelector(".movie-year").textContent=(movie.year??"Year unknown")+"  ·  ID "+movie.movie_id;
    fragment.querySelector(".movie-title").textContent=movie.title;
    const genres=fragment.querySelector(".genre-tags");
    for(const genre of movie.genres)genres.append(textEl("span",genreName(genre)));
    fragment.querySelector(".score-type").textContent=scoreNames[movie.score_type]||movie.score_type;
    fragment.querySelector(".score-value").textContent=movie.score_type==="rating_count"?String(Math.round(movie.score)):movie.score.toFixed(3);
    fragment.querySelector(".movie-source").textContent=(modelNames[movie.source]||movie.source.replaceAll("_"," "))+" · "+movie.training_rating_count+" training ratings";
    fragment.querySelector(".similar-btn").addEventListener("click",()=>loadSimilar(movie));
    const button=fragment.querySelector(".save-btn");
    paintSave(button,movie);button.addEventListener("click",()=>toggleSaved(movie,button));
    const img=fragment.querySelector(".movie-art"),credit=fragment.querySelector(".art-credit");
    container.append(fragment);
    requestArtwork(img,credit,movie);
  }
}
function showInterpretation(p){
  const node=byId("interpretation");node.replaceChildren();
  const parts=[modelNames[p.model]||p.model,"Top "+p.k];
  if(p.genres.length)parts.push("All: "+p.genres.map(genreName).join(", "));
  if(p.any_genres.length)parts.push("Any: "+p.any_genres.map(genreName).join(", "));
  if(p.exclude_genres.length)parts.push("Exclude: "+p.exclude_genres.map(genreName).join(", "));
  if(p.min_year!=null||p.max_year!=null)parts.push("Years: "+(p.min_year??"any")+" – "+(p.max_year??"any"));
  if(p.mood)parts.push("Mood: "+p.mood.replaceAll("_"," "));
  node.append(textEl("strong","Interpreted:"),document.createTextNode(parts.join(" · ")));
  for(const note of p.notes)node.append(textEl("p",note));
  node.hidden=false;
}
async function ask(){
  const c=startRequest("ask"), submit=byId("ask-submit");
  const query=byId("query").value.trim();
  if(!query){ status("discover-status","Enter a movie preference.",true);submit.disabled=false;return; }
  const payload={query,k:Number(byId("limit").value)};
  const user=byId("user-id").value.trim(),model=byId("model").value;
  if(user)payload.user_id=Number(user);
  if(model)payload.model=model;
  submit.disabled=true;status("discover-status","Finding your films…");byId("interpretation").hidden=true;byId("discover-results").replaceChildren();byId("discover-count").textContent="";
  try{
    const data=await api("/api/ask",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal:c.signal});
    if(!isCurrent("ask",c))return;
    showInterpretation(data.preferences);cards("discover-results",data.recommendations);count("discover-count",data.recommendations.length);
    status("discover-status",data.recommendations.length?"":"No films match those constraints. Try a broader request.");
  }catch(e){if(isCurrent("ask",c))status("discover-status",e.message,true);}
  finally{if(isCurrent("ask",c))submit.disabled=false;}
}
async function search(){
  const c=startRequest("search"),q=byId("title-query").value.trim();
  if(!q){status("search-status","Enter a movie title.",true);return;}
  status("search-status","Searching…");byId("search-results").replaceChildren();byId("search-count").textContent="";byId("search-heading").textContent="Search results";
  byId("similar-panel").hidden=true;activeRequests.get("similar")?.abort();
  try{
    const results=await api("/api/search?"+new URLSearchParams({q,k:"12"}),{signal:c.signal});
    if(!isCurrent("search",c))return;
    cards("search-results",results);count("search-count",results.length);status("search-status",results.length?"":"No matching title found.");
  }catch(e){if(isCurrent("search",c))status("search-status",e.message,true);}
}
async function loadSimilar(movie){
  if(currentView!=="/catalogue"){
    location.href="/catalogue?"+new URLSearchParams({similar:String(movie.movie_id),title:movie.title});
    return;
  }
  const c=startRequest("similar");
  byId("similar-panel").hidden=false;byId("similar-heading").textContent="Similar to "+movie.title;
  byId("similar-results").replaceChildren();status("similar-status","Finding related films…");
  byId("similar-panel").scrollIntoView({behavior:"smooth",block:"start"});
  try{
    const results=await api("/api/similar/"+encodeURIComponent(movie.movie_id)+"?k=8",{signal:c.signal});
    if(!isCurrent("similar",c))return;
    cards("similar-results",results);status("similar-status",results.length?"":"No similar films found.");
  }catch(e){if(isCurrent("similar",c))status("similar-status",e.message,true);}
}
function tableRow(values,leader=false){const row=document.createElement("tr");if(leader)row.className="leader";for(const value of values)row.append(textEl("td",String(value)));return row;}
const fixed=x=>Number(x).toFixed(4);
const percent=x=>(x*100).toFixed(1)+"%";
function renderBenchmark(){
  const ratings=[...evaluation.rating_metrics].sort((a,b)=>a.RMSE-b.RMSE);
  const k=Number(byId("benchmark-k").value)||10;
  const rankings=evaluation.ranking_metrics.filter(row=>row.k===k).sort((a,b)=>b.ndcg-a.ndcg);
  byId("rating-body").replaceChildren(...ratings.map((r,i)=>tableRow([r.model,fixed(r.MAE),fixed(r.RMSE),r.test_ratings.toLocaleString()],i===0)));
  byId("ranking-body").replaceChildren(...rankings.map((r,i)=>tableRow([r.model,percent(r.precision),percent(r.recall),fixed(r.ndcg),percent(r.hit_rate),percent(r.catalogue_coverage)],i===0)));
  const summary=byId("benchmark-summary");summary.replaceChildren();
  for(const [label,value,model] of [["Lowest rating RMSE",fixed(ratings[0].RMSE),ratings[0].model],["Highest NDCG@"+k,fixed(rankings[0].ndcg),rankings[0].model]]){
    const card=textEl("div","","summary-card");card.append(textEl("p",label),textEl("strong",value),textEl("span",model));summary.append(card);
  }
  const bars=byId("rank-bars");bars.replaceChildren();
  // Scale bars to the largest displayed NDCG. Values remain labelled explicitly.
  const max=Math.max(...rankings.map(r=>r.ndcg),0.0001);
  for(const r of rankings){
    const row=textEl("div","","bar-row"),track=textEl("div","","bar-track"),fill=textEl("div","","bar-fill");
    fill.style.width=(r.ndcg/max*100)+"%";track.append(fill);row.append(textEl("span",r.model),track,textEl("span",fixed(r.ndcg),"bar-val"));bars.append(row);
  }
}
async function loadBenchmark(){
  if(evaluation){renderBenchmark();return;}
  if(benchmarkLoading)return;
  benchmarkLoading=true;status("benchmark-status","Loading held-out evaluation metrics…");
  try{evaluation=await api("/api/evaluation");renderBenchmark();byId("benchmark-content").hidden=false;status("benchmark-status");}
  catch(e){evaluation=null;status("benchmark-status",e.message,true);}
  finally{benchmarkLoading=false;}
}
function renderWatchlist(){
  const movies=[...watchlist.values()];
  cards("watchlist-results",movies);count("watchlist-count",movies.length);
  status("watchlist-status",movies.length?"":"Nothing saved yet. Discover a movie and press + to add it.");
}
function renderFeatured(){
  const node=byId("featured-posters");if(!node)return;
  for(const art of artworkIndex.values()){
    const link=textEl("a","","feature-poster");
    link.href="/catalogue?"+new URLSearchParams({similar:String(art.movie_id),title:art.title});
    const img=document.createElement("img");img.src=art.url;img.alt="Poster for "+art.title;img.loading="lazy";
    link.append(img,textEl("span",art.title));node.append(link);
  }
}
function renderCredits(){
  const node=byId("credits-list");if(!node)return;
  for(const art of artworkIndex.values()){
    const row=textEl("li","");
    const link=textEl("a",art.title);link.href=art.source;link.target="_blank";link.rel="noopener noreferrer";row.append(link);node.append(row);
  }
}
async function browseGenre(genre){
  const c=startRequest("search");
  byId("search-heading").textContent=genreName(genre)+" picks";
  byId("similar-panel").hidden=true;activeRequests.get("similar")?.abort();
  byId("search-results").replaceChildren();byId("search-count").textContent="";
  status("search-status","Exploring the genre…");
  try {
    const movies=await api("/api/recommend?"+new URLSearchParams({model:"popularity",genres:genre,k:"12"}),{signal:c.signal});
    if(!isCurrent("search",c))return;
    cards("search-results",movies);count("search-count",movies.length);status("search-status",movies.length?"":"No films match.");
  } catch(e){if(isCurrent("search",c))status("search-status",e.message,true);}
}
async function init(){
  if("IntersectionObserver" in window)artObserver=new IntersectionObserver(entries=>{
    for(const entry of entries)if(entry.isIntersecting){
      artObserver.unobserve(entry.target);
      const job=entry.target.querySelector(".movie-art")?._artJob;
      if(job){artQueue.push(job);pumpArtwork();}
    }
  },{rootMargin:"160px"});
  if(byId("ask-form")){
    byId("ask-form").addEventListener("submit",e=>{e.preventDefault();ask();});
    for(const button of document.querySelectorAll("[data-prompt]"))button.addEventListener("click",()=>{byId("query").value=button.dataset.prompt;byId("query").focus();});
  }
  if(byId("search-form")){
    byId("search-form").addEventListener("submit",e=>{e.preventDefault();search();});
    byId("close-similar").addEventListener("click",()=>{activeRequests.get("similar")?.abort();byId("similar-panel").hidden=true;});
  }
  byId("benchmark-k")?.addEventListener("change",()=>{if(evaluation)renderBenchmark();});
  try{
    const [health,art]=await Promise.all([api("/health"),api("/api/artwork").catch(()=>({posters:[],tmdb_enabled:false}))]);
    byId("health").className="health online";byId("health").lastChild.textContent=" API online";
    if(byId("movie-count"))byId("movie-count").textContent=health.movies.toLocaleString();
    if(byId("model-count"))byId("model-count").textContent=health.models.length;
    artworkIndex=new Map(art.posters.map(x=>[x.movie_id,x]));tmdbEnabled=art.tmdb_enabled;
    if(currentView==="/")renderFeatured();
    if(currentView==="/credits")renderCredits();
    if(currentView==="/watchlist")renderWatchlist();
    if(currentView==="/discover"){
      const models=await api("/api/models");
      for(const model of models){const option=textEl("option",model.name);option.value=model.id;byId("model").append(option);}
      const query=new URLSearchParams(location.search).get("q");
      if(query)byId("query").value=query;
      ask();
    }
    if(currentView==="/catalogue"){
      const genres=await api("/api/genres");
      for(const genre of genres){const btn=textEl("button",genreName(genre));btn.type="button";btn.addEventListener("click",()=>browseGenre(genre));byId("genre-chips").append(btn);}
      const url=new URLSearchParams(location.search), seed=Number(url.get("similar"));
      if(Number.isInteger(seed)&&seed>0)loadSimilar({movie_id:seed,title:url.get("title")||"Movie "+seed});
      else if(url.get("q")){byId("title-query").value=url.get("q");search();}
      else browseGenre("action");
    }
    if(currentView==="/lab")loadBenchmark();
  }catch(e){
    byId("health").className="health offline";byId("health").lastChild.textContent=" API unavailable";
    for(const id of ["discover-status","search-status","benchmark-status","watchlist-status"])if(byId(id))status(id,e.message,true);
  }
}
document.addEventListener("DOMContentLoaded",init);
