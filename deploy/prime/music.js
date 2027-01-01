const start=Date.now()
const timer=setInterval(()=>{
  if(Date.now()-start>15000 || location.pathname!=='/' || sessionStorage.getItem('sofaMusicLogin'))
    return clearInterval(timer)
  const login=[...document.querySelectorAll('a,button,[role=button]')].find(a=>
    a.getClientRects().length && a.innerText?.trim().toLowerCase()==='sign in')
  if(login){
    clearInterval(timer)
    sessionStorage.setItem('sofaMusicLogin','1')
    login.click()
  }
},500)

// Dismiss only the observed trial offer, never an unnamed parent dialog.
function closeTrial(){
  // The footer offer lives outside the dialog. Require both offer labels
  // in a small bottom container so the player controls remain untouched.
  for(const b of document.querySelectorAll('button[aria-label="Close"],[role=button][aria-label="Close"]')){
    if(b.closest('dialog,[role=dialog]')||!b.getClientRects().length||b.matches(':disabled,[aria-disabled=true]'))continue
    if(b.getBoundingClientRect().top<innerHeight*.75)continue
    for(let box=b.parentElement;box&&box!==document.body;box=box.parentElement){
      const rect=box.getBoundingClientRect()
      if(rect.height>innerHeight*.22||rect.top<innerHeight*.75)break
      const text=box.innerText.replace(/\s+/g,' ')
      if(text.includes('$0.00 for 3 Months')&&/try it free/i.test(text)){
        b.click()
        break
      }
    }
  }
  for(const dialog of document.querySelectorAll('[role="dialog"],dialog[open]')){
    const ids=(dialog.getAttribute('aria-labelledby')||'').split(/\s+/).filter(Boolean)
    const title=ids.map(id=>document.getElementById(id)?.textContent||'').join(' ')||
      dialog.getAttribute('aria-label')||dialog.querySelector('h1,h2,h3,[role=heading]')?.textContent||''
    if(title.trim().replace(/\s+/g,' ')!=='$0.00 for 3 Months')continue
    const close=[...dialog.querySelectorAll('button,[role=button]')].find(b=>
      (b.getAttribute('aria-label')||b.innerText||'').trim()==='Close' &&
      b.closest('[role=dialog],dialog')===dialog && b.getClientRects().length &&
      !b.matches(':disabled,[aria-disabled=true]'))
    if(close)close.click()
  }
}
closeTrial()
let pendingTrialCheck=false
new MutationObserver(()=>{
  if(pendingTrialCheck)return
  pendingTrialCheck=true
  setTimeout(()=>{pendingTrialCheck=false;closeTrial()},400)
}).observe(document.body,{childList:true,subtree:true})
