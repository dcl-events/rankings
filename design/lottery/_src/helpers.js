const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
window.AV=(x,cls='')=>x.av?`<img class="avimg ${cls}" src="${x.av}" alt="" loading="lazy">`:`<span class="avimg avfb ${cls}">${esc([...x.name][0])}</span>`;
