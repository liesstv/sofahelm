// Scope automatic sign-in to the public home page. Amazon owns the actual login.
let focused
function reset(){
  focused?.removeAttribute('data-sofa-title')
  focused=null
}
function cards(){
  const seen=new Set()
  const result=[]
  for(const a of document.querySelectorAll('article a[href*="/detail/"]')){
    const box=a.getBoundingClientRect()
    const article=a.closest('article')
    if(seen.has(article)||box.width<115||box.width>innerWidth*.35||box.height<75||
       !a.checkVisibility({visibilityProperty:true,opacityProperty:true}))continue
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
  a.focus({preventScroll:true})
  a.scrollIntoView({block:'nearest',inline:'nearest'})
}
function obstructed(){
  return [...document.querySelectorAll('[role=dialog],dialog[open]')].some(d=>d.getClientRects().length)||
    [...document.querySelectorAll('video')].some(v=>!v.paused&&v.getBoundingClientRect().height>innerHeight*.8)
}
const start=Date.now()
const check=setInterval(()=>{
  if(Date.now()-start>13000||location.pathname!=='/'||focused)return clearInterval(check)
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
  if(obstructed())return
  const items=cards()
  const first=items.find(t=>t.x>0&&t.x<innerWidth&&t.y>0&&items.some(other=>other.x>t.x+40&&Math.abs(other.y-t.y)<35))
  if(first){choose(first.a);clearInterval(check)}
},400)
addEventListener('pointerdown',()=>{clearInterval(check);reset()},true)
addEventListener('keydown',e=>{
  if(e.altKey||e.ctrlKey||e.target.matches('input,textarea,select,[contenteditable=true]')||
     location.pathname.includes('/detail/')||obstructed())return
  if(e.key==='Enter'&&focused?.isConnected&&document.activeElement===focused){
    e.preventDefault();e.stopImmediatePropagation();const item=focused;reset();item.click();return
  }
  if(!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key))return
  const list=cards()
  const current=list.find(t=>t.a===focused)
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
  e.preventDefault();e.stopImmediatePropagation()
  if(next)choose(next.a)
},true)
