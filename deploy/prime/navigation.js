// Scope automatic sign-in to the public home page. Amazon owns the actual login.
let focused
function reset(){
  focused?.closest('article')?.removeAttribute('data-sofa-card')
  focused?.removeAttribute('data-sofa-title')
  focused=null
}
function cards(){
  const seen=new Set()
  const result=[]
  for(const a of document.querySelectorAll('article a[href*="/detail/"]')){
    const article=a.closest('article')
    const box=article.getBoundingClientRect()
    if(seen.has(article)||box.width<115||box.width>innerWidth*.35||box.height<75||
       !article.checkVisibility({visibilityProperty:true}))continue
    if(!['www.primevideo.com','www.amazon.com'].includes(new URL(a.href).hostname))continue
    seen.add(article)
    result.push({a,x:box.left+box.width/2,y:box.top+box.height/2})
  }
  return result
}
function choose(a){
  reset()
  focused=a
  a.setAttribute('data-sofa-title','')
  const card=a.closest('article')
  card.setAttribute('data-sofa-card','')
  if(!card.hasAttribute('tabindex'))card.tabIndex=-1
  card.focus({preventScroll:true})
  card.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'})
}
function obstructed(){
  return [...document.querySelectorAll('[role=dialog],dialog[open]')].some(d=>d.getClientRects().length)||
    [...document.querySelectorAll('video')].some(v=>!v.paused&&v.getBoundingClientRect().height>innerHeight*.8)
}
const start=Date.now()
const check=setInterval(()=>{
  if(Date.now()-start>13000||!/^\/(region\/[^/]+\/?)?$/.test(location.pathname)||focused)return clearInterval(check)
  if(Date.now()-start<1700)return
  const login=[...document.querySelectorAll('a[href*="/auth-redirect"]')].find(a=>
    a.textContent.trim().toLowerCase()==='sign in'&&a.getClientRects().length&&
    new URL(a.href).origin===location.origin&&new URL(a.href).searchParams.get('signin')==='1')
  if(login && !sessionStorage.getItem('sofaLogin')){
    sessionStorage.setItem('sofaLogin','started')
    clearInterval(check)
    login.click()
    return
  }
  if(obstructed()||focused)return
  const items=cards()
  const first=items.find(t=>t.x>0&&t.x<innerWidth&&t.y>0&&items.some(other=>other.x>t.x+40&&Math.abs(other.y-t.y)<35))
  if(first){choose(first.a);clearInterval(check)}
},400)
addEventListener('pointerdown',()=>{clearInterval(check);reset()},true)
addEventListener('keydown',e=>{
  if(e.altKey||e.ctrlKey||e.target.matches?.('input,textarea,select,[contenteditable=true]')||
     location.pathname.includes('/detail/')||obstructed())return
  if(e.key==='Enter'&&focused?.isConnected&&focused.getClientRects().length){
    e.preventDefault();e.stopImmediatePropagation();const item=focused;reset();item.click();return
  }
  if(!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key))return
  const list=cards()
  const current=list.find(t=>t.a===focused)||list.find(t=>t.a.closest('article').contains(document.activeElement))
  let next=list.find(t=>t.x>0&&t.x<innerWidth&&t.y>0)
  if(current){
    const horizontal=['ArrowLeft','ArrowRight'].includes(e.key)
    const sign=['ArrowUp','ArrowLeft'].includes(e.key)?-1:1
    let best=Infinity
    next=null
    for(const t of list){
      const dx=t.x-current.x,dy=t.y-current.y
      const d=sign*(horizontal?dx:dy)
      if(d<25||(horizontal?Math.abs(dy)>40:t.x<0||t.x>innerWidth))continue
      const score=d+Math.abs(horizontal?dy:dx)*.65
      if(score<best){best=score;next=t}
    }
  }
  if(!next&&!current)return
  clearInterval(check)
  e.preventDefault();e.stopImmediatePropagation()
  if(next)choose(next.a)
},true)

// Detail pages have a primary Resume action and a separate episode grid.
let playback, detailPath='', selectedAt=0
function playChoices(){
  const result=[]
  for(const node of document.querySelectorAll('button,[role=button]')){
    if(node.matches(':disabled,[aria-disabled=true]'))continue
    const label=(node.getAttribute('aria-label')||node.innerText||'').trim().replace(/\s+/g,' ')
    if(!/^(?:Included with Prime, )?(?:Play|Resume|Watch now|Watch episode 1)(?: (?:S\d+ E\d+|Episode \d+|movie|from beginning))?$/i.test(label))continue
    if(/buy|rent|trial|subscribe|purchase|trailer|[$£€]/i.test(node.innerText||''))continue
    const b=node.getBoundingClientRect()
    if(b.width<60||b.height<24||!node.checkVisibility({visibilityProperty:true}))continue
    result.push({node,x:b.left+b.width/2,y:b.top+b.height/2})
  }
  return result
}
function highlightPlay(item){
  playback?.removeAttribute('data-sofa-play')
  playback=item.node
  playback.setAttribute('data-sofa-play','')
  playback.focus({preventScroll:true})
  playback.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'})
}
function details(){
  if(detailPath!==location.pathname){
    detailPath=location.pathname
    playback?.removeAttribute('data-sofa-play')
    playback=null
    selectedAt=0
    reset()
  }
  return detailPath.includes('/detail/')&&!obstructed()&&
    ![...document.querySelectorAll('video')].some(v=>v.currentTime>0&&v.getBoundingClientRect().height>innerHeight*.8)
}
setInterval(()=>{
  if(document.hidden||!details()||playback?.isConnected||selectedAt)return
  const first=playChoices()[0]
  if(first)highlightPlay(first)
},600)
addEventListener('pointerdown',()=>{
  if(!location.pathname.includes('/detail/'))return
  playback?.removeAttribute('data-sofa-play')
  playback=null
  selectedAt=Date.now()
},true)
addEventListener('keydown',e=>{
  if(!['Enter',' ','ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)||
     e.altKey||e.ctrlKey||e.target.matches?.('input,textarea,select,[contenteditable=true]')||!details())return
  const items=playChoices()
  if(!items.length)return
  const current=items.find(t=>t.node===playback)
  const activate=e.key==='Enter'||e.key===' '
  if(activate&&!current&&selectedAt)return
  e.preventDefault()
  e.stopImmediatePropagation()
  if(activate){
    if(e.repeat||Date.now()-selectedAt<1200)return
    selectedAt=Date.now()
    ;(current||items[0]).node.click()
    return
  }
  if(!current)return highlightPlay(items[0])
  const horizontal=['ArrowLeft','ArrowRight'].includes(e.key)
  const sign=['ArrowUp','ArrowLeft'].includes(e.key)?-1:1
  let next,best=Infinity
  for(const item of items){
    const dx=item.x-current.x,dy=item.y-current.y
    const distance=sign*(horizontal?dx:dy)
    if(distance<25||(horizontal&&Math.abs(dy)>50))continue
    const score=distance+Math.abs(horizontal?dy:dx)*.65
    if(score<best){best=score;next=item}
  }
  if(next)highlightPlay(next)
},true)
