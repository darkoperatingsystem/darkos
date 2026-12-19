(function(){
document.querySelectorAll('pre').forEach(function(p){
 var b=document.createElement('button');b.className='copy';b.type='button';b.textContent='copy';
 b.onclick=function(){var t=p.querySelector('code').innerText;
  (navigator.clipboard?navigator.clipboard.writeText(t):Promise.reject()).then(function(){b.textContent='copied'},function(){
   var r=document.createRange();r.selectNodeContents(p.querySelector('code'));var s=getSelection();s.removeAllRanges();s.addRange(r);b.textContent='selected'});
  setTimeout(function(){b.textContent='copy'},1500)};
 p.appendChild(b)});
var g=document.getElementById('gallery');if(!g)return;
var cards=[].slice.call(g.querySelectorAll('[data-cat]')),q=document.getElementById('q'),cat='all';
function apply(){var s=(q.value||'').toLowerCase();cards.forEach(function(c){
 c.hidden=!((cat==='all'||c.dataset.cat===cat)&&(c.textContent.toLowerCase().indexOf(s)>-1))})}
q.oninput=apply;
document.querySelectorAll('.filters button').forEach(function(b){b.onclick=function(){
 cat=b.dataset.cat;document.querySelectorAll('.filters button').forEach(function(x){x.setAttribute('aria-pressed',x===b)});apply()}});
var d=document.getElementById('zoom');
if(d&&d.showModal)g.addEventListener('click',function(e){var i=e.target.closest('img[data-zoom]');if(!i)return;
 d.querySelector('img').src=i.src;d.querySelector('img').alt=i.alt;d.querySelector('p').textContent=i.alt;d.showModal()});
if(d)d.addEventListener('click',function(){d.close()});
})();
