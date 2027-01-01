// Only the configured provider receives this helper. Never replace user input.
if (location.origin === issuer && Date.now() < expires) {
  let stable = 0
  let previous, submitted = false
  const timer = setInterval(() => {
    if (Date.now() >= expires || submitted) return clearInterval(timer)
    if (location.pathname !== '/ui/v2/login/loginname') return
    const field = document.querySelector('input[name=loginName][autocomplete=username]')
    if (!field || !field.getClientRects().length) return
    if (field.value && field.value !== account) return clearInterval(timer)
    if (previous !== field) { previous=field; stable=0 }
    if (++stable < 4) return
    if (!field.value) {
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(field,account)
      field.dispatchEvent(new Event('input',{bubbles:true}))
      field.dispatchEvent(new Event('change',{bubbles:true}))
      return
    }
    const submit = [...document.querySelectorAll('button')].find(b =>
      b.innerText.trim()==='Continue' && !b.disabled && b.getClientRects().length)
    if (submit && field.value === account) {
      submitted = true
      submit.click()
    }
  }, 300)
}
