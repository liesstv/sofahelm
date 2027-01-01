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
