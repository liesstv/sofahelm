// The launcher prepends the selected member's email and a short expiry.
if (email && Date.now()<expires && location.origin==='https://www.amazon.com' &&
    location.pathname==='/ap/signin' && !sessionStorage.getItem('sofaSubmitted')) {
  const input=document.querySelector('input#ap_email[name=email][type=email]')
  const form=input?.form
  const submit=form?.querySelector('#continue[type=submit]')
  const target=form && new URL(form.action)
  if (submit && !submit.disabled && submit.form===form && !submit.hasAttribute('formaction') &&
      target.origin===location.origin && /^\/ap\/signin(\/[0-9-]+)?$/.test(target.pathname) &&
      form.method==='post' && ![...form.querySelectorAll('input[type=password],input[autocomplete=one-time-code]')].some(f=>f.getClientRects().length||f.value) &&
      input.getClientRects().length && submit.getClientRects().length && !input.value) {
    input.value=email
    input.dispatchEvent(new Event('input',{bubbles:true}))
    input.dispatchEvent(new Event('change',{bubbles:true}))
    if (input.value===email && input.checkValidity()) {
      sessionStorage.setItem('sofaSubmitted','1')
      submit.click()
    }
  }
}

// Amazon reuses #continue. Match the sign-in action, never passkey enrollment.
// Only follow this launch's automatic email step. Cancellation stays manual.
if (email && location.origin==='https://www.amazon.com' && location.pathname==='/ap/signin' &&
    sessionStorage.getItem('sofaSubmitted')==='1' && !sessionStorage.getItem('sofaPasskey')) {
  const deadline=Math.min(expires,Date.now()+15000)
  const stop=()=>clearInterval(timer)
  const timer=setInterval(()=>{
    if(Date.now()>=deadline || location.pathname!=='/ap/signin' ||
       sessionStorage.getItem('sofaPasskey'))return stop()
    if(document.hidden)return
    const button=[...document.querySelectorAll('button,input[type=submit],input[type=button],[role=button]')].find(b=>{
      const label=(b.getAttribute('aria-label')||b.innerText||b.value||'').trim().replace(/\s+/g,' ')
      return /^sign in with (a )?passkey$/i.test(label) && !b.matches(':disabled,[aria-disabled=true]') &&
        b.getClientRects().length && getComputedStyle(b).visibility==='visible'
    })
    if(!button)return
    stop()
    sessionStorage.setItem('sofaPasskey','1')
    button.click()
  },250)
  for(const event of ['pointerdown','keydown','pagehide'])window.addEventListener(event,stop,{once:true,capture:true})
}
