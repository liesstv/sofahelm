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
