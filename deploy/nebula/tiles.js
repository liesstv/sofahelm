let selected, path, manual=false
const remembered=new Map()
function clear(){
  selected?.removeAttribute('data-sofa-video')
  selected=null
}
function browsing(){
  if(path!==location.pathname){
    clear()
    path=location.pathname
    manual=false
  }
  return !/^\/(login|videos|settings|signup|checkout)(\/|$)/.test(path) &&
    !document.querySelector('input:focus,textarea:focus,select:focus,[contenteditable=true]:focus') &&
    ![...document.querySelectorAll('dialog[open],[role=dialog]')].some(d=>d.getClientRects().length) &&
    ![...document.querySelectorAll('video')].some(v=>v.getBoundingClientRect().height>innerHeight*.75)
}
function videos(){
  const cards=[]
  for(const a of document.querySelectorAll('a[href*="/videos/"]')){
    if(a.origin!==location.origin||!a.pathname.startsWith('/videos/'))continue
    const r=a.getBoundingClientRect()
    if(r.width<105||r.width>innerWidth*.68||r.height<16||!a.checkVisibility({visibilityProperty:true}))continue
    if(r.width>innerWidth*.36&&r.height>200)continue
    const item={a,x:r.left+r.width/2,y:r.top,h:r.height}
    // A thumbnail and its caption often link to the same episode.
    const twin=cards.find(t=>t.a.pathname===a.pathname&&Math.abs(t.x-item.x)<60&&Math.abs(t.y-item.y)<Math.max(r.height,t.h)+40)
    if(!twin)cards.push(item)
    else if(twin.h<r.height)Object.assign(twin,item)
  }
  return cards.some(t=>t.h>=90)?cards.filter(t=>t.h>=90):cards
}
function choose(t){
  clear()
  selected=t.a
  selected.setAttribute('data-sofa-video','')
  remembered.set(path,selected.pathname)
  selected.focus({preventScroll:true})
  selected.scrollIntoView({behavior:'instant',block:'nearest',inline:'nearest'})
}
function first(cards){
  return cards.find(t=>t.a.pathname===remembered.get(path))||
    cards.find(t=>t.x>0&&t.x<innerWidth&&t.y>=0)
}
addEventListener('pointerdown',e=>{if(!e.target.closest?.('[role=dialog],dialog')){manual=true;clear()}},true)
setInterval(()=>{
  if(document.hidden||!browsing()||manual||selected?.isConnected)return
  const start=first(videos())
  if(start)choose(start)
},650)
addEventListener('keydown',e=>{
  if(e.altKey||e.ctrlKey||!['Enter','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)||!browsing())return
  if(e.key==='Enter'){
    if(!selected?.isConnected||document.activeElement!==selected)return
    e.preventDefault();e.stopImmediatePropagation()
    if(!e.repeat)selected.click()
    return
  }
  const cards=videos()
  const current=cards.find(t=>t.a===selected)
  let next=first(cards)
  if(current){
    const across=e.key==='ArrowLeft'||e.key==='ArrowRight'
    const sign=e.key==='ArrowLeft'||e.key==='ArrowUp'?-1:1
    let best=Infinity
    next=null
    for(const t of cards){
      const dx=t.x-current.x,dy=t.y-current.y
      const d=sign*(across?dx:dy)
      if(d<35||(across?Math.abs(dy)>35:t.x<0||t.x>innerWidth))continue
      const score=d+Math.abs(across?dy:dx)*.55
      if(score<best){best=score;next=t}
    }
  }
  if(!next&&!current)return
  manual=false
  e.preventDefault();e.stopImmediatePropagation()
  if(next)choose(next)
},true)
