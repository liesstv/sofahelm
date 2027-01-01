// Only dismiss a release notice, never an emulator, save or permission prompt.
const scan = setInterval(() => {
  const button = document.querySelector('.r-new-version .r-new-version__dismiss')
  if (button) {
    button.click()
    clearInterval(scan)
    return
  }
  for (const dialog of document.querySelectorAll('[role=dialog],.v-dialog')) {
    if (!/new version (of romm )?(is )?available|romm v?\d+\.\d+\.\d+ (is )?available/i.test(dialog.innerText)) continue
    const dismiss = [...dialog.querySelectorAll('button')].find(b => /^(dismiss|later|not now)$/i.test(b.innerText.trim()))
    if (dismiss) {
      dismiss.click()
      clearInterval(scan)
      return
    }
  }
}, 1200)
setTimeout(() => clearInterval(scan), 60000)
