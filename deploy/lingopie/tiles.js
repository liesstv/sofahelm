// Lingopie renders show cards as non-focusable sections.
let chosen
let lastArrow=0
function clearTile() {
  chosen?.removeAttribute('data-sofa-focus')
  chosen = null
}
addEventListener('pointerdown', clearTile, true)
addEventListener('popstate', clearTile)
addEventListener('keydown', e => {
  if (!location.pathname.startsWith('/app/catalog') || e.altKey || e.ctrlKey ||
      e.target.matches('input,textarea,select,[contenteditable=true]')) return
  const dialog = document.querySelector('[role=dialog]:not([aria-hidden=true]),dialog[open]')
  if (dialog?.getClientRects().length) return
  if (['Enter',' '].includes(e.key) && chosen?.isConnected) {
    e.preventDefault()
    e.stopImmediatePropagation()
    const tile = chosen
    clearTile()
    const target = tile.querySelector('img.thumbnail,.movie__top-inner,.content-movie') || tile
    for (const event of ['mouseover','mouseenter','pointerover','pointerenter']) {
      tile.dispatchEvent(new MouseEvent(event,{bubbles:true,view:window}))
    }
    setTimeout(()=>{
      if (!tile.isConnected) return
      const r=tile.getBoundingClientRect()
      const init={bubbles:true,cancelable:true,view:window,clientX:r.left+r.width/2,clientY:r.top+r.height/2}
      for(const type of ['mousedown','mouseup','click']) target.dispatchEvent(new MouseEvent(type,init))
    },400)
    return
  }
  if (!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key)) return
  if (e.repeat&&performance.now()-lastArrow<115){e.preventDefault();return}
  lastArrow=performance.now()
  const tiles = Array.from(document.querySelectorAll('.swiper-slide .movie, .swiper-slide .content, header button, .header button'))
    .map(node => {
      const r = node.getBoundingClientRect()
      return {node, x:r.left+r.width/2, y:r.top+r.height/2, top:r.top, card:node.matches('.movie,.content')}
    })
    .filter(t => t.x > 0 && t.x < innerWidth && t.y > 0 && t.node.getClientRects().length &&
      t.node.checkVisibility({visibilityProperty:true,opacityProperty:true}))
  const current = tiles.find(t => t.node === chosen)
  let next = tiles.find(t => t.card && t.y < innerHeight)
  if (current) {
    const horizontal = ['ArrowLeft','ArrowRight'].includes(e.key)
    const sign = ['ArrowLeft','ArrowUp'].includes(e.key) ? -1 : 1
    let best = Infinity
    next = null
    for (const t of tiles) {
      const dx = t.x-current.x, dy = t.top-current.top
      const distance = sign*(horizontal ? dx : dy)
      if (distance < 10 || (horizontal && Math.abs(dy)>35)) continue
      const score = distance + Math.abs(horizontal ? dy : dx)*0.45
      if (score < best) { best=score; next=t }
    }
    if (!next && horizontal && current.card) {
      const row=current.node.closest('.swiper,.swiper-container')
      row?.parentElement?.querySelector(sign>0?'.swiper-button-next':'.swiper-button-prev')?.click()
    }
  }
  if (!current && !next) return
  e.preventDefault()
  e.stopImmediatePropagation()
  if (!next) return
  clearTile()
  chosen=next.node
  chosen.tabIndex=-1
  chosen.setAttribute('data-sofa-focus','')
  chosen.focus({preventScroll:true})
  const bounds=chosen.getBoundingClientRect()
  if(bounds.top<75||bounds.bottom>innerHeight||bounds.left<0||bounds.right>innerWidth)chosen.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})
}, true)


function closeSurvey(){
  const survey=document.querySelector('.NPSPopup .NPSWrapper')
  if (survey?.querySelector('.NPSPopupTitle')?.textContent.toLowerCase().includes('likely are you to recommend')) {
    survey.querySelector('.NPSClose')?.click()
  }
}
new MutationObserver(closeSurvey).observe(document.body,{childList:true,subtree:true})
closeSurvey()
