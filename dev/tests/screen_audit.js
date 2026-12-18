// 화면 기준 5줄(CLAUDE.md 규칙 12) 중 기계로 셀 수 있는 세 가지를 지금 보이는 화면에서 센다.
//  small     : 보이는 글자 중 계산된 글자 크기가 12px 미만
//  unnamed   : 단추(button · [role=button] · a[href])인데 보이는 글자도 aria-label 도 없음
//  titleOnly : title 에만 있고 화면 글자 · aria-label 에는 없는 정보(마우스를 올려야만 보임)
// 브라우저 시험(test_screen_standard_browser.py)과 탭 캡처 도구(dev/tools/screen_capture.py)가 같이 쓴다.
(() => {
  const vis = el => {
    if (!el.isConnected) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    const cs = getComputedStyle(el);
    return cs.visibility !== 'hidden' && cs.display !== 'none' && parseFloat(cs.opacity || '1') > 0.05;
  };
  const where = el => {
    const parts = [];
    for (let e = el; e && e !== document.body && parts.length < 3; e = e.parentElement) {
      let s = e.tagName.toLowerCase();
      const fk = e.getAttribute && e.getAttribute('data-fk');
      if (fk) { s += `[data-fk="${fk}"]`; parts.unshift(s); break; }
      if (e.className && typeof e.className === 'string') s += '.' + e.className.trim().split(/\s+/)[0];
      parts.unshift(s);
    }
    return parts.join(' > ');
  };
  const clip = s => (s || '').replace(/\s+/g, ' ').trim().slice(0, 60);
  const small = [], unnamed = [], titleOnly = [];
  const seen = new Set();
  // 1) 작은 글자 — 글자를 직접 가진 요소만(부모 크기는 자식이 덮을 수 있다)
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
    acceptNode: n => /\S/.test(n.nodeValue) ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_REJECT });
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const el = n.parentElement;
    if (!el || seen.has(el) || el.closest('script,style,noscript,[aria-hidden="true"]')) continue;
    seen.add(el);
    if (!vis(el)) continue;
    const px = parseFloat(getComputedStyle(el).fontSize);
    if (px < 12) small.push({ px: Math.round(px * 10) / 10, text: clip(el.textContent), where: where(el) });
  }
  // 2) 이름 없는 단추
  for (const el of document.querySelectorAll('button,[role="button"],a[href]')) {
    if (!vis(el)) continue;
    const name = clip(el.innerText) || clip(el.getAttribute('aria-label')) ||
      clip([...el.querySelectorAll('img[alt]')].map(i => i.alt).join(' '));
    const lb = el.getAttribute('aria-labelledby');
    const byId = lb ? clip(lb.split(/\s+/).map(id => (document.getElementById(id) || {}).textContent || '').join(' ')) : '';
    if (!name && !byId) unnamed.push({ title: clip(el.getAttribute('title')), where: where(el) });
  }
  // 3) title 에만 있는 정보
  const norm = s => (s || '').replace(/\s+/g, '').toLowerCase();
  for (const el of document.querySelectorAll('[title]')) {
    const t = el.getAttribute('title');
    if (!t || !t.trim() || !vis(el)) continue;
    const shown = norm(el.innerText) + norm(el.getAttribute('aria-label'));
    const tt = norm(t);
    if (tt && !shown.includes(tt)) titleOnly.push({ title: clip(t), text: clip(el.innerText), where: where(el) });
  }
  return { small, unnamed, titleOnly };
})()
