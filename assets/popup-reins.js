/* 팝업 지도: 일어선 지역 조각 꼭대기의 썰매에서 루돌프들이 고삐를 끌고 오른쪽 카드 줄(x=726)까지 간다.
   좌표는 포스터 무대(1300×830)의 픽셀 = 시안 region_mock3 좌표. */
(() => {
  const ns = 'http://www.w3.org/2000/svg';
  const RX = 726, RY = 208;                 // 카드 줄 쪽 고삐 세로줄이 시작하는 곳
  const PARK = [397, 369];                  // 고른 지역이 없을 때도 시안 자리(강원 위 마을 하늘)에 썰매를 띄운다
  // 시안의 루돌프 네 마리: 고삐 길이 비율, 고삐 위로 뜬 높이, 크기
  const DEER = [[.207, 11.3, 46, -14], [.463, -4.7, 46, -30], [.718, -8.2, 46, -36], [.941, -3.4, 40, -6]];
  let queued = false;
  function draw() {
    queued = false;
    const page = document.querySelector('.winter-page');
    const list = document.querySelector('.trail-list');
    if (!page) return;
    let svg = page.querySelector(':scope > .popup-reins');
    let sleigh = page.querySelector(':scope > .popup-sleigh');
    if (!svg) {
      svg = document.createElementNS(ns, 'svg'); svg.classList.add('popup-reins'); svg.setAttribute('aria-hidden', 'true');
      svg.setAttribute('viewBox', '0 0 1300 900'); page.appendChild(svg);
      sleigh = document.createElement('img'); sleigh.className = 'popup-sleigh'; sleigh.src = '/assets/paper-sleigh.svg'; sleigh.alt = ''; sleigh.setAttribute('aria-hidden', 'true'); page.appendChild(sleigh);
    }
    svg.replaceChildren();
    if (!list || getComputedStyle(svg).display === 'none') return;
    // 썰매 자리: 일어선 조각 중 가장 오른쪽 조각의 꼭대기
    const home = document.querySelector('.region-piece[aria-label^="강원 "]');
    let [ax, ay] = home ? [parseFloat(home.dataset.anchorX), parseFloat(home.dataset.anchorY)] : PARK, best = -1;
    document.querySelectorAll('.piece-wrap.standing .region-piece').forEach(b => {
      const x = parseFloat(b.dataset.anchorX), y = parseFloat(b.dataset.anchorY);
      if (x > best) { best = x; ax = x; ay = y; }
    });
    const left = ax - 52, top = ay - 47;
    sleigh.style.left = left + 'px'; sleigh.style.top = top + 'px';
    const sx = left + 128, sy = top + 18;     // 썰매 앞 루돌프의 코
    // 마지막으로 보이는 카드의 가지줄까지 세로줄을 내린다
    const P = page.getBoundingClientRect(), L = list.getBoundingClientRect();
    let end = RY + 20;
    list.querySelectorAll('.trail-row').forEach(r => {
      const R = r.getBoundingClientRect(), y = R.top - P.top + 35;
      if (R.top >= L.top - 1 && R.bottom <= L.bottom + 1) end = Math.max(end, y);
    });
    const head = `M${sx} ${sy} C${sx + 74} ${sy - 8} ${Math.max(sx + 90, 600)} ${280 + (sy - 352) * .4} 650 236 Q684 206 ${RX} ${RY}`;
    const d = `${head} L${RX} ${end + 11}`;
    for (const [width, dash, op] of [[2.4, '', .6], [3.2, '1 7', 1]]) {
      const p = document.createElementNS(ns, 'path');
      p.setAttribute('d', d); p.setAttribute('fill', 'none'); p.setAttribute('stroke', '#c99a3b'); p.setAttribute('stroke-width', width);
      p.setAttribute('stroke-linecap', 'round'); p.setAttribute('opacity', op); if (dash) p.setAttribute('stroke-dasharray', dash);
      svg.appendChild(p);
    }
    const guide = document.createElementNS(ns, 'path'); guide.setAttribute('d', head); guide.setAttribute('fill', 'none');
    svg.appendChild(guide);
    const total = guide.getTotalLength();
    for (const [f, lift, w, angle] of DEER) {
      const a = guide.getPointAtLength(total * f);
      const h = w * 42 / 46, deer = document.createElementNS(ns, 'image');
      deer.setAttribute('href', '/assets/paper-reindeer.svg'); deer.setAttribute('width', w); deer.setAttribute('height', h);
      deer.setAttribute('transform', `translate(${a.x},${a.y - lift}) rotate(${angle}) translate(${-w / 2},${w < 46 ? -28 : -30})`);
      svg.appendChild(deer);
    }
    guide.remove();
  }
  function schedule() { if (!queued) { queued = true; requestAnimationFrame(draw); } }
  new MutationObserver(records => {
    if (records.every(r => r.target.closest && r.target.closest('.popup-reins'))) return;
    schedule();
  }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
  document.addEventListener('scroll', e => { if (e.target.classList && e.target.classList.contains('trail-list')) schedule(); }, true);
  addEventListener('resize', schedule);
})();
