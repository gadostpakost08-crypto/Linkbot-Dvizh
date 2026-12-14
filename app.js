'use strict';
const $ = s => document.querySelector(s);
const preview = window.demo || null;
const tg = window.Telegram?.WebApp;
const view = $('#view'), nav = $('#nav'), dialog = $('#dialog');
const paths = {
  home:'M3 10 12 3l9 7v9a2 2 0 0 1-2 2h-4v-7H9v7H5a2 2 0 0 1-2-2Z',
  heart:'M12 20.8 4 13a5.8 5.8 0 1 1 8-8 5.8 5.8 0 1 1 8 8Z',
  reserve:'M12 3 3.5 6v5c0 5 4 8.6 8.5 10 4.5-1.4 8.5-5 8.5-10V6ZM8.5 12l2.2 2.2 4.8-5',
  admin:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  search:'M18 10.5A7.5 7.5 0 1 1 3 10.5a7.5 7.5 0 0 1 15 0Zm-2.2 5.3L21 21',
  settings:'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Zm7 10a2.5 2.5 0 1 1-5 0 2.5 2.5 0 1 1 5 0Z',
  arrow:'M5 19 19 5M6 5h13v13',
  right:'m9 6 6 6-6 6',
  back:'M20 12H4m7-7-7 7 7 7',
  close:'m6 6 12 12M6 18 18 6',
  support:'M3 14v-2a9 9 0 0 1 18 0v5a4 4 0 0 1-4 4h-4M3 12h3a2 2 0 0 1 2 2v3a1 1 0 0 1-1 1H5a2 2 0 0 1-2-2zM21 12h-3a2 2 0 0 0-2 2v3a1 1 0 0 0 1 1h3',
  case:'M9 7V5c0-1 .6-2 2-2h2c1.4 0 2 1 2 2v2M4 7h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V9q0-2 2-2ZM2 12q10 4 20 0M12 13v3',
  list:'M6 3h12q2 0 2 2v14q0 2-2 2H6q-2 0-2-2V5q0-2 2-2ZM8 8h8M8 12h8M8 16h4',
  link:'M8.5 15.5 15.5 8.5M7 11 4.4 13.6A4.2 4.2 0 0 0 10.4 19.6L13 17M11 7l2.6-2.6a4.2 4.2 0 1 1 6 6L17 13',
  chat:'M21 11.5c0 4.7-4.1 8.5-9 8.5a10 10 0 0 1-4-.8L3 21l1.5-5A8 8 0 0 1 3 11.5a9 8.5 0 0 1 18 0ZM8 12h.2M12 12h.2M16 12h.2',
  plane:'m3 10 18-7-5 18-5-6-4 2 .8-5L3 10Zm4.8 2L17 7l-6 8',
  bot:'M5 7h14q2 0 2 2v9q0 2-2 2H5q-2 0-2-2V9q0-2 2-2ZM12 7V3H9M8 12v2m8-2v2M10 17h4M1 12v3m22-3v3',
  add:'M4 12h16M12 4v16',
  check:'m4 12 5 5L20 6',
  reload:'M3 12a9 9 0 1 1 3 6M3 5v7h7',
  edit:'m4 16 12-12a2.8 2.8 0 0 1 4 4L8 20l-5 1ZM14 6l4 4',
  bell:'M4 17h16l-1.5-3.5V10a6.5 6.5 0 0 0-13 0v3.5zM10 20q2 2 4 0',
  help:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM9.5 9a2.5 2.5 0 1 1 4 2c-1.2.9-1.5 1.4-1.5 2.5M12 17h.1'
};
function icon(name, cls='') {
  return `<svg aria-hidden="true" class="${cls}" viewBox="0 0 24 24"><path d="${paths[name]||paths.link}"/></svg>`;
}
const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const button = (action,html,cls='action')=>`<button type="button" class="${cls}" data-do="${action}">${html}</button>`;
const round = (name,label,act=name)=>`<button class="round" data-do="${act}" aria-label="${label}">${icon(name)}</button>`;
const glyph = (name,red=false)=>`<span class="ico ${red?'red':''}">${icon(name)}</span>`;
const title = (name,extra='')=>`<div class="title"><h2>${name}</h2>${extra}</div>`;
const heading = (name,right='')=>`<div class="topline">${round('back','На главную','home')}<h1>${name}</h1>${right}</div>`;
const empty = (pic,name,txt,cta='')=>`<div class="empty"><i class="art ${pic}"></i><h2>${name}</h2><p>${txt}</p>${cta}</div>`;
const hero = '<div class="hero"><img src="/banner.jpg" width="1923" height="818" alt="ДВИЖ"></div>';
let me={}, admin={}, page='home', tab='stats', pending=false, timer, serial=0;
let editKey='', channelChecks=null, inFlight=false, activeChannels=[];
const favorites=()=>me.items.filter(x=>me.favorites.includes(x.key));
const lookup=k=>me.items?.find(x=>x.key===k);
const number=n=>Number(n||0).toLocaleString('ru-RU');
const buzz=(type='light')=>{try { if(tg?.isVersionAtLeast('6.1')) tg.HapticFeedback.impactOccurred(type) }catch{}};
function toast(text){
  const el=$('#toast');
  el.textContent=text; el.classList.add('show');
  clearTimeout(timer); timer=setTimeout(()=>el.classList.remove('show'),2350);
}
function overlay(name,html){
  $('#modal').innerHTML=`<div class="between"><h2 id="modalHeading">${esc(name)}</h2>${round('close','Закрыть')}</div>${html}`;
  if(!dialog.open) dialog.showModal();
  dialog.scrollTop=0; backButton();
}
function dismiss(){dialog.close();backButton()}
function fail(text){
  const error=$('#modal .error');
  if (dialog.open && error) error.textContent=text;
  else if (dialog.open) overlay('Не получилось',`<p>${esc(text)}</p>`);
  else toast(text);
}
async function request(action,params={}){
  if(preview) return preview.api(action,params);
  if(!tg?.initData) throw Error('Открой ДВИЖ кнопкой в личном чате с ботом.');
  const ctrl=new AbortController(), timeout=setTimeout(()=>ctrl.abort(),action==='export'?55000:22000);
  try{
    const res=await fetch('/api',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({action,...params,init:tg.initData}),signal:ctrl.signal,keepalive:action==='click'});
    const data=await res.json();
    if(!res.ok) throw Error(data.error||'Не удалось загрузить данные.');
    return data;
  }catch(e){
    if(e instanceof TypeError || e.name==='AbortError' || e instanceof SyntaxError) throw Error('Нет связи с ботом. Попробуй ещё раз.');
    throw e;
  }finally{clearTimeout(timeout)}
}
function openLink(target,name){
  if(preview) return overlay(name,`<div class="stack"><p>В этом примере кнопка остаётся в демо. В боте она откроет указанный адрес.</p><div class="panel wrap">${esc(target)}</div>${button('close','Понятно')}</div>`);
  const u=new URL(target);
  if(u.protocol!=='https:') return;
  if(['t.me','telegram.me'].includes(u.hostname)){
    u.hostname='t.me';
    if(tg?.isVersionAtLeast('6.1')) return tg.openTelegramLink(u.href);
  }
  if(tg) tg.openLink(u.href);
  else window.open(u.href,'_blank','noopener');
}
function like(item){
  const chosen=me.favorites.includes(item.key);
  return `<button type="button" class="like ${chosen?'chosen':''}" aria-pressed="${chosen}" aria-label="${chosen?'Убрать из избранного':'В избранное'} · ${esc(item.title)}" data-do="like:${item.key}">${icon('heart')}</button>`;
}
function tile(item){
  const name=item.key==='channel'?'Канал':item.title;
  return `<div class="tile">${button('go:'+item.key,`<i class="art ${item.icon}"></i><b>${esc(name)}</b>${icon('arrow')}`,'launch')}${like(item)}</div>`;
}
function line(item){
  return `<div class="line">${button('go:'+item.key,`${glyph(item.icon)}<span class="fill"><strong>${esc(item.title)}</strong></span>${icon('arrow','arrow')}`,'open')}${like(item)}</div>`;
}
function list(items){return items.length?`<div class="list">${items.map(line).join('')}</div>`:''}
function entry(action,ic,name,sub='',end=icon('right','arrow')){
  return `<div class="line">${button(action,`${glyph(ic)}<span class="fill"><strong>${esc(name)}</strong>${sub?`<small class="clip">${esc(sub)}</small>`:''}</span>${end}`,'entry')}</div>`;
}
function home(){
  const main=me.items.filter(x=>!x.reserve);
  const big=main.filter(x=>(x.key==='channel'||x.key==='chat') && (x.key==='channel'||x.title.length<13));
  const other=main.filter(x=>!big.includes(x));
  const name=String(me.name||'Гость');
  return `<header class="topbar"><div class="face">${esc([...name][0].toUpperCase())}</div>
    <div class="fill welcome"><strong>Привет, ${esc(name)}</strong><small>${icon('reserve')}Подписки подтверждены</small></div>
    <div class="tools">${round('search','Поиск ссылок')}${round('settings','Настройки')}</div></header>
    ${hero}${title('Главное')}
    ${big.length?`<div class="tiles" style="grid-template-columns:repeat(${big.length},minmax(0,1fr))">${big.map(tile).join('')}</div>`:''}
    ${other.length?title('Все разделы')+list(other):''}`;
}
function favPage(){
  const fav=favorites();
  return heading('Избранное',round('search','Поиск ссылок'))+(fav.length?list(fav):
    empty('heart','Любимые ссылки','Нажми на сердечко у нужной ссылки. Она появится здесь и в чате с ботом.',button('home','Выбрать ссылки')));
}
function reserve(){
  return heading('Резерв')+`<div class="empty compact"><i class="art link"></i><p>Если основные ссылки недоступны, воспользуйся запасными.</p></div><div class="spaced">${list(me.items.filter(x=>x.reserve))}</div>`;
}
function settings(){
  overlay('Настройки',`<div class="stack">
    <label class="toggle"><span>Получать рассылку<small>Сообщения от бота в Telegram</small></span><input type="checkbox" id="notify" ${me.muted?'':'checked'}></label>
    <div class="list">${entry('refresh','reload','Обновить ссылки') }${entry('help','help','Как пользоваться')}</div>
    <p class="error"></p></div>`);
}
function search(){
  overlay('Поиск',`<input type="search" autocomplete="off" placeholder="Название раздела" aria-label="Поиск по названию" id="searchBox">
    <div id="results" class="spaced"></div>`);
  $('#searchBox').oninput=match;
  $('#searchBox').focus();match();
}
function match(){
  const q=$('#searchBox').value.toLowerCase().trim();
  const items=me.items.filter(x=>x.title.toLowerCase().includes(q));
  $('#results').innerHTML=list(items)||'<p class="note">Ничего не найдено. Попробуй другое название.</p>';
}
function showNav(){
  const buttons=[['home','Главная'],['heart','Избранное'],['reserve','Резерв']];
  if(me.admin) buttons.push(['admin','Панель']);
  nav.innerHTML=buttons.map(([id,text])=>`<button data-do="${id}" class="navItem ${page===id?'active':''}" aria-current="${page===id?'page':'false'}">
    ${icon(id)}${id==='heart'&&me.items&&favorites().length?`<em>${favorites().length}</em>`:''}${text}</button>`).join('');
}
function render(keep=false){
  const pos=view.scrollTop;
  const html=page==='admin'?adminPage():page==='heart'?favPage():page==='reserve'?reserve():home();
  view.innerHTML=`<div class="${keep?'':'appear'}">${html}</div>`;
  view.scrollTop=keep?pos:0;
  showNav();backButton();
  if(page==='admin'&&tab==='users') loadPeople();
}
function backButton(){
  try{
    if(!tg?.isVersionAtLeast('6.1'))return;
    if(dialog.open||page!=='home')tg.BackButton.show();else tg.BackButton.hide();
  }catch{}
}
async function go(where,force=false){
  const stamp=++serial;
  dismiss();
  if(where!=='admin'&&!me.items)force=true;
  const loading=where==='admin'||force;
  if(loading){view.innerHTML='<div class="loading"><div class="spinner"></div></div>';nav.innerHTML=''}
  try{
    if(where==='admin'){
      const data=await request('admin');
      if(stamp!==serial)return;
      admin=data;me.admin=true;
    }else if(force){
      const data=await request('open');
      if(stamp!==serial)return;
      if(data.locked){
        me={};page='locked';activeChannels=data.channels;
        view.innerHTML=hero+title('Подтверди подписки')+`<div class="list">${activeChannels.map((x,i)=>entry('join:'+i,'plane',x.title,
          {ok:'Подписка есть',missing:'Подпишись на канал',error:'Проверка недоступна'}[x.state],icon(x.state==='ok'?'check':'arrow'))).join('')}</div>
          <div class="spaced">${button('refresh','Проверить ещё раз')}</div>`;
        return;
      }
      me=data;
    }
    page=where;render();
  }catch(e){
    page='error';
    view.innerHTML=hero+empty('link','Доступ к меню',esc(e.message),button('refresh','Повторить')+
      (!preview&&tg?.initData?button('exit','Вернуться в чат','secondary spaced'):''));
    nav.innerHTML='';
  }
}
async function toggleHeart(k){
  if(pending||!lookup(k))return;
  pending=true;
  const enabled=!me.favorites.includes(k);
  try{
    const result=await request('heart',{key:k,enabled});
    me.favorites=result.favorites;buzz();
    if(page!=='admin'&&me.items)render(true);
    if(dialog.open&&$('#searchBox'))match();
    if(!dialog.open)toast(enabled?'В избранном':'Убрано из избранного');
    preview?.redraw();
  }finally{pending=false}
}


let range=7, metric='starts', peopleData=null, peoplePage=0, group='all', term='', serialPeople=0;
const groups={all:'Все пользователи',day:'Активны за 24 часа',week:'Активны за 7 дней',month:'Активны за 30 дней',new:'Новые за 7 дней',quiet:'Неактивны 30 дней',opened:'Открывали меню',waiting:'Пока без входа',both:'Обе подписки подтверждены',ready:'Доступны для рассылки',muted:'Отписались',blocked:'Заблокировали бота',premium:'Telegram Premium'};
const dt=t=>t?new Intl.DateTimeFormat('ru-RU',{timeZone:'Asia/Almaty',day:'2-digit',month:'2-digit',year:'2-digit',hour:'2-digit',minute:'2-digit'}).format(new Date(t*1000)):'Нет данных';
const fullname=u=>[u.first_name,u.last_name].filter(Boolean).join(' ')||(u.username?'@'+u.username:'Без имени');
const statusOf=u=>u.blocked?'Бот заблокирован':u.optout?'Рассылка выключена':u.unlocked?'Меню открыто':'Ожидает входа';
const percentage=(value,total)=>total?(Math.round(value*1000/total)/10).toLocaleString('ru-RU')+'%':'—';
const smallStats=rows=>`<div class="list measures">${rows.map(([k,v])=>`<div class="between"><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join('')}</div>`;
function statsPanel(){
  const s=admin.stats, series=range===7?s.week:s.month, top=Math.max(1,...series.map(d=>d[metric]||0));
  const sum=series.reduce((a,b)=>a+(b[metric]||0),0);
  const metrics=[['Пользователи',s.users],['Новые за 24 ч',s.new24],['Активны за 24 ч',s.active],['Открыли меню',percentage(s.opened,s.users)]];
  const rank=Object.entries((range===7?s.links:s.links30)||{}).sort((a,b)=>b[1]-a[1]);
  const chartFields={starts:'Запуски',unique:'Активные',new:'Новые',clicks:'Нажатия'};
  const records=series.map((d,i)=>`<div class="col" title="${d.day} · ${d[metric]}">
    ${range===7?`<span>${number(d[metric])}</span>`:''}<div class="bar" style="height:${86*(d[metric]||0)/top}px"></div>
    ${range===7?`<small>${d.day.slice(8)}.${d.day.slice(5,7)}</small>`:''}</div>`).join('');
  const labels=range===7?'':`<div class="between"><small>${series[0].day.slice(8)}.${series[0].day.slice(5,7)}</small><small>Сегодня</small></div>`;
  return `<div class="grid">${metrics.map(([k,n])=>`<div class="metric"><small>${k}</small><strong>${typeof n==='number'?number(n):n}</strong></div>`).join('')}</div>
    <div class="panel spaced"><div class="between"><h3>Динамика</h3><div class="period">${[7,30].map(d=>button('range:'+d,d+' дн.',d===range?'active':'')).join('')}</div></div>
    <div class="tabbar smalltabs">${Object.entries(chartFields).map(([k,n])=>button('metric:'+k,n,metric===k?'active':'')).join('')}</div>
    <div class="chart ${range===30?'many':''}">${records}</div>${labels}
    <small class="spaced">${metric==='unique'?'Уникальные пользователи за каждый день':'Всего за период · '+number(sum)}</small></div>
    ${title('Аудитория',button('tab:users','Все пользователи'+icon('right'),'tiny'))}
    <div class="list"><div class="trends">${['Период','Активны','Новые','24 часа',s.active,s.new24,'7 дней',s.active7,s.new7,'30 дней',s.active30,s.new30].map(x=>`<span>${typeof x==='number'?number(x):x}</span>`).join('')}</div></div>
    <p class="note">Вернулись за 7 дней · ${number(s.returning7)}</p>
    ${title('Вход в меню')}
    <div class="panel stack">${[['Все пользователи',s.users],['Прошли капчу',s.verified],['Открыли меню',s.opened],['Запускали Mini App',s.app_users],['Нажимали на ссылки',s.click_users]].map(([label,n])=>`<div><div class="between"><span>${label}</span><b>${number(n)}</b></div><div class="meter"><i style="width:${s.users?100*n/s.users:0}%"></i></div></div>`).join('')}</div>
    ${title('Последние проверки')+smallStats([['Проверены',number(s.checked)],['Основной канал',number(s.channel1)],['Резервный канал',number(s.channel2)],['Оба канала',number(s.both)],['С ошибкой',number(s.errors)]])}
    ${title('Рассылка')+smallStats([['Можно отправить',number(s.audience)],['Отписались',number(s.muted)],['Заблокировали бота',number(s.blocked)]])}
    ${title('Нажатия за '+range+' дней')}
    ${rank.length?smallStats(rank.map(([k,n])=>[admin.buttons.find(x=>x.key===k)?.title||'Удалённая ссылка',number(n)])):'<p>Пока нет нажатий.</p>'}
    <p class="note">Учитываются нажатия в Mini App. Прямые URL-кнопки в чате сюда не входят.</p>
    ${title('Источники входа')}
    ${s.sources?.length?smallStats(s.sources.map(x=>[x.title,number(x.users)+' · '+percentage(x.opened,x.users)])):'<p>Пока нет данных.</p>'}
    <p class="note">Пользователи и доля открывших меню по первой метке /start.</p>
    ${title('Профили')+smallStats([['Telegram Premium',number(s.premium)],['Запуски /start',number(s.starts)],['Запуски Mini App',number(s.apps)],['Без даты первого визита',number(s.legacy)]])}
    ${s.languages?.length?title('Языки Telegram')+smallStats(s.languages.map(x=>[x.title,number(x.users)])):''}`;
}
function usersPanel(){
  return `<form id="userForm" class="stack"><div class="row"><input type="search" aria-label="Поиск пользователей" name="query" placeholder="ID, @username или имя" value="${esc(term)}" maxlength="80">
  <button class="round" aria-label="Найти">${icon('search')}</button></div>
  <select name="group" id="groupSelect" aria-label="Фильтр пользователей">${Object.entries(groups).map(([k,n])=>`<option value="${k}" ${group===k?'selected':''}>${n}</option>`).join('')}</select>
  </form><div id="peopleRows" class="spaced"><p>Загружаю пользователей…</p></div>`;
}
async function loadPeople(){
  const stamp=++serialPeople;
  peopleData=null;
  const root=$('#peopleRows');
  if(!root)return;
  root.innerHTML='<p>Загружаю пользователей…</p>';
  try{
    const found=await request('people',{search:term,group,page:peoplePage});
    if(stamp!==serialPeople||root.isConnected===false)return;
    peopleData=found;peoplePage=found.page;
    const rows=found.rows.map(x=>`<div class="line">${button('user:'+x.id,`<span class="userpic">${esc([...fullname(x)][0]?.toUpperCase()||'•')}</span>
      <span class="fill"><b class="clip">${esc(fullname(x))}</b><small class="clip">${x.username?'@'+esc(x.username)+' · ':''}ID ${x.id}</small>
      <small class="clip">${statusOf(x)} · ${dt(x.last_seen)}</small></span>${icon('right','arrow')}`,'entry')}</div>`).join('');
    root.innerHTML=`<div class="between"><h3>Найдено · ${number(found.total)}</h3>${found.total?button('export','Выгрузить CSV','tiny redText'):''}</div>
    ${rows?`<div class="list spaced">${rows}</div>`:`<p class="note">Попробуй другой запрос или фильтр.</p>`}
    ${found.pages>1?`<div class="between spaced">${peoplePage?round('back','Предыдущая страница','pg:prev'):'<i></i>'}<p>${peoplePage+1} / ${found.pages}</p>${peoplePage+1<found.pages?round('right','Следующая страница','pg:next'):'<i></i>'}</div>`:''}`;
  }catch(e){root.innerHTML=`<p class="error">${esc(e.message)}</p>`}
}
async function showPerson(uid){
  const u=await request('profile',{uid});
  const checks={ok:'Подписан',missing:'Нет подписки',error:'Ошибка'};
  const personLinks=Object.entries(u.links||{}).map(([k,n])=>[admin.buttons.find(b=>b.key===k)?.title||'Удалённая ссылка',number(n)]);
  overlay('Профиль',`<div class="stack"><div class="row"><span class="face">${esc([...fullname(u)][0]?.toUpperCase()||'•')}</span>
    <div class="fill"><h3 class="wrap">${esc(fullname(u))}</h3><small>${u.username?'@'+esc(u.username):'Без username'}</small></div></div>
    <div class="userId"><small>Telegram ID</small><b>${u.id}</b></div>
    ${smallStats([['Первый визит',dt(u.first_seen)],['Последний визит',dt(u.last_seen)],['Источник',u.source||'—'],['Язык',u.language||'—'],['Premium',u.premium==null?'—':u.premium?'Да':'Нет']])}
    ${smallStats([['Запуски /start',u.starts],['Активные дни',u.days],['Показы меню',u.menus],['Mini App',u.apps],['Нажатия',u.clicks],['В избранном',u.favorites]])}
    ${smallStats([['Прошёл капчу',u.captcha?'Да':'Нет'],['Был в меню',u.unlocked?'Да':'Нет'],['Последняя проверка',dt(u.checked_at)],['Основной канал',checks[u.ch1]||'—'],['Резервный канал',checks[u.ch2]||'—']])}
    ${smallStats([['Рассылка',u.blocked?'Бот заблокирован':u.optout?'Выключена':'Включена'],['Доставлено',u.delivery?.sent||0],['Ошибки',u.delivery?.failed||0],['Без ответа',u.delivery?.unknown||0]])}
    ${personLinks.length?'<h3>Нажатия в приложении</h3>'+smallStats(personLinks):''}<small>Время по Алматы. Счётчики активности по дням ведутся с установки обновления.</small></div>`);
}
function askExport(){
  if(!peopleData?.total)return;
  overlay('Экспорт в CSV',`<div class="stack"><p>${esc(groups[group])} · ${number(peopleData.total)} записей. В выгрузку войдут все страницы текущей выборки.</p>
  <p>${preview?'Демонстрация на условных профилях. Файл в Telegram не отправляется.':'В файле есть Telegram ID и имена. Бот пришлёт его только в твой личный чат.'}</p>
  <p class="error"></p>${button('sendExport',preview?'Проверить выгрузку':'Получить CSV в чате')}</div>`);
}
async function sendExport(target){
  if(!peopleData)return;
  target.disabled=true;target.textContent='Готовлю выборку…';
  try{
    await request('export',{group,search:term,confirm:true});
    overlay('Готово',`<p>${preview?'Демо · Отобрано записей — '+peopleData.total+'. Реальные данные не отправлялись.':'Файл отправлен в твой чат с ботом.'}</p>`);
  }finally{target.disabled=false;target.textContent='Получить CSV в чате'}
}
function postPanel(){
  const s=admin.stats, segments=admin.segments||[{key:'all',title:'Все',count:s.audience}];
  const jobs=admin.history||[];
  return `<div class="stack"><form class="stack" id="postForm">
    <label>Аудитория<select id="segment" name="segment">${segments.map(x=>`<option value="${x.key}">${esc(x.title)} · ${number(x.count)}</option>`).join('')}</select></label>
    <p>Бот исключит тех, кто отписался или заблокировал его. Для фото и видео открой /post в чате.</p>
    <label>Сообщение<textarea name="text" required maxlength="3500" placeholder="Напиши текст для подписчиков"></textarea></label>
    <button class="action">Создать черновик в чате</button><small>Отправку нужно подтвердить в чате с ботом.</small></form>
    <h3 class="spaced">Последние рассылки</h3>
    ${jobs.map(j=>{
      const total=['sent','pending','sending','failed','skipped','unknown'].reduce((t,k)=>t+(j[k]||0),0);
      const left=(j.pending||0)+(j.sending||0);
      return `<div class="panel"><div class="between"><b>№${j.id} · ${esc(segments.find(x=>x.key===j.segment)?.title||'Все')}</b><small>${j.stopped?'Остановлена':j.finished?'Завершена':'В работе'}</small></div>
      <p>${dt(j.created)} · ${number(total)} чел.</p><div class="meter"><i style="width:${100*(total-left)/Math.max(total,1)}%"></i></div>
      <p>Доставлено · ${number(j.sent)}   /   В очереди · ${number(left)}<br>Ошибки · ${number(j.failed)}   /   Пропущено · ${number(j.skipped)}<br>Без подтверждения · ${number(j.unknown)}</p>
      ${j.pending&&!j.stopped?button('askHalt:'+j.id,'Остановить','secondary spaced'):''}</div>`;
    }).join('')||'<p>Отправок пока не было.</p>'}</div>`;
}

function buttonsPanel(){
  const editables=admin.buttons.filter(x=>!x.fixed);
  return `<div class="stack">${button('edit:',icon('add')+'Добавить кнопку')}
    <div class="list">${editables.map(x=>entry('edit:'+x.key,x.icon,x.title,(x.active?(x.reserve?'Резерв':'Главная'):'Скрыта')+
      (x.url?' · '+x.url.replace('https://',''):' · Без ссылки'),icon('edit','arrow'))).join('')}</div>
    <p>Новые настройки появятся в обоих меню при следующем открытии. Обязательные каналы меняются в Railway.</p></div>`;
}
function checksPanel(){
  return `<div class="stack">${channelChecks?channelChecks.map(c=>`<div class="panel"><div class="row">${glyph(c.issues.length?'help':'reserve',true)}
    <div class="fill"><strong>${esc(c.title)}</strong><small>${esc(c.name||'')} ${esc(c.id||'')}</small></div></div>
    ${c.issues.length?c.issues.map(t=>`<p class="redText">${esc(t)}</p>`).join(''):'<p>Бот назначен администратором.</p>'}</div>`).join(''):''}
    ${button('diagnose',icon('reload')+(channelChecks?'Проверить заново':'Проверить оба канала'))}
    <p>Проверяются ID, доступ бота и настройки. Срок действия приватных приглашений проверь с другого аккаунта.</p></div>`;
}
function adminPage(){
  const tabs=[['stats','Обзор'],['users','База'],['buttons','Кнопки'],['checks','Каналы'],['post','Рассылка']];
  return heading('Управление',round('reload','Обновить','admin'))+
    (preview?'<p style="margin:-9px 0 11px">Демо · Тестовые данные</p>':'')+
    `<div class="tabbar">${tabs.map(([id,n])=>button('tab:'+id,n,tab===id?'active':'')).join('')}</div>`+
    ({stats:statsPanel,users:usersPanel,buttons:buttonsPanel,checks:checksPanel,post:postPanel})[tab]();
}
function edit(key){
  editKey=key;
  const item=admin.buttons.find(x=>x.key===key)||{};
  const custom=key.startsWith('new_');
  overlay(key?'Изменить кнопку':'Новая кнопка',`<form class="stack" id="editForm">
   <label>Название<input name="title" type="text" required maxlength="26" placeholder="Например, События" value="${esc(item.title)}"></label>
   <label>Ссылка<input name="url" type="text" autocomplete="off" spellcheck="false" autocapitalize="off" required maxlength="1024" placeholder="https://… или @username" value="${esc(item.url)}"></label>
   <label>Раздел<select name="reserve"><option value="0">Главная</option><option value="1" ${item.reserve?'selected':''}>Резерв</option></select></label>
   <label class="toggle">Показывать кнопку<input type="checkbox" name="active" ${!item.url||item.active?'checked':''}></label>
   <p class="error"></p><button class="action">Сохранить</button>
   ${custom||item.changed?button('askReset',custom?'Удалить кнопку':'Вернуть из Variables','secondary'):''}</form>`);
}
async function mutate(action,values){
  if(inFlight)return;
  inFlight=true;
  try{
    admin=await request(action,values);
    if(action==='draft'){
      render(true);
      overlay('Черновик готов',`<div class="stack"><p>${preview?'Это демонстрация. Черновик виден в разделе «Чат». Сообщения никому не отправлены.':'Открой чат с ботом. Рассылка начнётся только после твоего подтверждения.'}</p>
         ${preview?button('toChat','Перейти в чат'):button('exit','Вернуться в чат')}</div>`);
    }else{
      dismiss();
      me.items=null;
      render(true);
      preview?.redraw();
      toast('Кнопки обновлены');
    }
  }finally{inFlight=false}
}
async function act(target){
  const [action,key]=target.dataset.do.split(':');
  switch(action){
    case 'admin':case 'home':case 'reserve':case 'heart':
      buzz();return go(action);
    case 'exit':return tg?.close();
    case 'close':return dismiss();
    case 'settings':return settings();
    case 'help':return overlay('Как пользоваться',`<div class="stack"><p>Коснись названия, чтобы открыть ссылку. Нажми сердечко, чтобы добавить её в избранное.</p><p>В «Резерве» есть запасные ссылки. Для повторной проверки подписок открой /menu в чате.</p>${button('close','Готово')}</div>`);
    case 'search':return search();
    case 'like':return toggleHeart(key);
    case 'go':{
      const item=lookup(key);if(!item)return;
      buzz();
      request('click',{key}).catch(()=>{});
      return openLink(item.url,item.title);
    }
    case 'join':{
      const c=activeChannels[Number(key)];
      return c?.url?openLink(c.url,c.title):toast('Ссылка пока недоступна');
    }
    case 'refresh':return go('home',true);
    case 'tab':tab=key;render();return;
    case 'range':range=Number(key);return render(true);
    case 'metric':metric=key;return render(true);
    case 'pg':peoplePage+=key==='next'?1:-1;view.scrollTop=0;return loadPeople();
    case 'user':return showPerson(Number(key));
    case 'export':return askExport();
    case 'sendExport':return sendExport(target);
    case 'askHalt':return overlay('Остановить рассылку №'+key+'?', '<div class="stack"><p>Уже отправленные сообщения останутся у получателей.</p><p class="error"></p>'+button('halt:'+key,'Остановить')+button('close','Отмена','secondary')+'</div>');
    case 'halt':
      target.disabled=true;
      try{admin=await request('halt',{job:Number(key),confirm:true});dismiss();render(true);toast('Очередь остановлена')}finally{target.disabled=false}
      return;
    case 'diagnose':
      target.disabled=true;target.textContent='Проверяю…';
      try{channelChecks=(await request('diagnose')).channels}finally{render(true)}
      return;
    case 'edit':return edit(key);
    case 'askReset':return overlay(editKey.startsWith('new_')?'Удалить кнопку?':'Вернуть настройки?',`<div class="stack"><p>Изменения затронут оба меню.</p><p class="error"></p>
        ${button('reset','Подтвердить')+button('close','Отмена','secondary')}</div>`);
    case 'reset':return mutate('reset',{key:editKey});
    case 'toChat':dismiss();return preview?.showChat();
  }
}
document.addEventListener('click',event=>{
  const target=event.target.closest('button[data-do]');
  if(target)act(target).catch(e=>fail(e.message));
  if(event.target===dialog)dismiss();
});
dialog.addEventListener('close',backButton);
document.addEventListener('change',async e=>{
  if(e.target.id==='groupSelect'){
    group=e.target.value;term=e.target.form.elements.query.value.trim();peoplePage=0;return loadPeople();
  }
  if(e.target.id!=='notify')return;
  const input=e.target;input.disabled=true;
  try{me.muted=(await request('notify',{enabled:input.checked})).muted;dismiss();toast(me.muted?'Рассылка выключена':'Рассылка включена')}
  catch(err){input.checked=!input.checked;fail(err.message)}
  finally{input.disabled=false}
});
document.addEventListener('submit',async e=>{
  e.preventDefault();
  const data=new FormData(e.target);
  const submit=e.submitter;
  if(submit)submit.disabled=true;
  try{
    if(e.target.id==='postForm')await mutate('draft',{text:data.get('text'),segment:data.get('segment')});
    if(e.target.id==='userForm'){group=data.get('group');term=data.get('query').trim();peoplePage=0;await loadPeople()}
    if(e.target.id==='editForm')await mutate('change',{key:editKey,title:data.get('title').trim(),url:data.get('url').trim(),reserve:data.get('reserve')==='1',active:data.has('active')});
  }catch(err){fail(err.message)}
  finally{if(submit)submit.disabled=false}
});
if(tg){
  tg.ready();tg.expand();
  if(tg.isVersionAtLeast('6.1')){
    tg.BackButton.onClick(()=>dialog.open?dismiss():go('home'));
    if(tg.isVersionAtLeast('6.9'))tg.setHeaderColor('#0b0b0e');
    tg.setBackgroundColor('#0b0b0e');
  }
  if(tg.isVersionAtLeast('7.10'))tg.setBottomBarColor?.('#111115');
}
if(preview) preview.init({go,icon,esc,refresh:()=>go('home',true),openLink});
go(new URLSearchParams(location.search).get('tab')==='admin'?'admin':'home',true);
