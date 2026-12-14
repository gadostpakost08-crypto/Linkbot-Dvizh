
window.demo=(()=>{
  let ui, screen='main', confirmed=[false,false], form=null, feedback='', draft='', fixed=null;
  const state={name:'Luciano',admin:true,muted:false,favorites:[],items:[]};
  const source=[
    ['channel','Основной канал','plane','main',false,true],
    ['backup','Резервный канал','plane','reserve',true,true],
    ['chat','Чат','chat','chat'], ['operator','Оператор','support','support'],
    ['work','Работа','case','jobs'], ['extra','Отзывы','link','reviews'],
    ['backchat','Резервный чат','chat','backup_chat',true]
  ].map(([key,title,icon,path,reserve=false,fixed=false])=>({key,title,icon,url:'https://demo.example/'+path,active:true,reserve,fixed}));
  let buttons=structuredClone(source);
  const links={channel:251,chat:167,operator:94,work:51,extra:35,backup:27,backchat:6};
  const week=[83,114,106,88,176,132,161].map((starts,i)=>{
    const date=new Date(Date.now()+5*3600000-(6-i)*86400000);
    return {day:date.toISOString().slice(0,10),starts,clicks:[70,78,100,66,119,87,111][i]};
  });
  const stats={users:2481,active:424,opened:2136,starts:7564,verified:2270,audience:2296,links,week,job:{id:5,sent:2244,failed:9,skipped:2}};

  const now=Math.floor(Date.now()/1000), day=86400;
  const samples=['Алина','Арман','Данияр','Карина','Марк','Дана','Артур','Алия','София','Ильяс','Мария','Кирилл','Никита','Асем','Евгений','Анна'];
  const records=Array.from({length:2481},(_,i)=>{
    const recency=i<424?i*200:i<1468?(1+(i-424)/175)*day:i<2110?(7+(i-1468)/28)*day:(31+(i-2110)/6)*day;
    const seen=now-Math.floor(recency);
    const opened=i%7!==3,apps=opened?i%8:0,clicks=apps?apps*2:0;
    return {id:9000100001+i,username:i%6===5?'':'demo_'+(1000+i),first_name:samples[i%samples.length],last_name:'',language:i%5?'ru':'kk',
      premium:i%4===0,first_seen:i%55===10?null:seen-(i%8===0?600:day*(i%42+1)),last_seen:seen,
      starts:1+i%5,days:1+i%3,unlocked:opened,blocked:i%25===15,optout:i%21===19,
      captcha:opened||i%2===0,menus:opened?i%4+1:0,apps,clicks,links:clicks?{channel:apps,chat:apps}:{},
      ch1:opened?'ok':'missing',ch2:opened?'ok':'missing',checked_at:seen,source:['Без метки','instagram','telegram'][i%3],delivery:{sent:i%4},favorites:opened?i%3:0};
  });
  const criteria={all:()=>true,day:u=>u.last_seen>=now-day,week:u=>u.last_seen>=now-7*day,month:u=>u.last_seen>=now-30*day,
    new:u=>u.first_seen>=now-7*day,quiet:u=>u.last_seen<now-30*day,opened:u=>u.unlocked,waiting:u=>!u.unlocked,
    muted:u=>u.optout,blocked:u=>u.blocked,premium:u=>u.premium,ready:u=>!u.optout&&!u.blocked,both:u=>u.ch1==='ok'&&u.ch2==='ok'};
  const count=fn=>records.filter(fn).length;
  const segments=[['all','Все подписчики'],['week','Активны 7 дней'],['new','Новые за 7 дней'],['opened','Открывали меню'],['waiting','Без входа'],['quiet','Неактивны 30 дней']].map(([key,title])=>({key,title,count:count(u=>criteria.ready(u)&&criteria[key](u))}));
  const hist=[{id:6,created:now-120,segment:'week',sent:625,pending:716,failed:9,unknown:1},{...stats.job,finished:true,segment:'all',created:now-4*day}];
  const month=Array.from({length:23},(_,i)=>({day:new Date((now-(29-i)*day+18000)*1000).toISOString().slice(0,10),starts:142+i*37%184,clicks:81+i*21%100,unique:99+i*9%75,new:40+i%12})).concat(week);
  week.forEach((v,i)=>{v.starts+=400;v.unique=[308,403,351,295,466,417,424][i];v.new=31+i%6});
  const by=(field,title)=>({title,users:count(u=>u[field]===title),opened:count(u=>u[field]===title&&u.unlocked)});
  Object.assign(stats,{month,links30:Object.fromEntries(Object.entries(links).map(([k,v])=>[k,v*4])),
    new24:count(u=>u.first_seen>now-day),new7:count(criteria.new),new30:count(u=>u.first_seen>now-30*day),
    active7:count(criteria.week),active30:count(criteria.month),returning7:count(u=>criteria.week(u)&&u.first_seen&&u.first_seen<now-7*day),
    audience:count(criteria.ready),muted:count(criteria.muted),blocked:count(criteria.blocked),premium:count(criteria.premium),
    both:count(criteria.both),channel1:count(criteria.both),channel2:count(criteria.both),errors:0,checked:records.length,
    legacy:count(u=>!u.first_seen),apps:records.reduce((n,x)=>n+x.apps,0),starts:records.reduce((n,x)=>n+x.starts,0),
    opened:count(criteria.opened),verified:count(u=>u.captcha),app_users:count(u=>u.apps),click_users:count(u=>u.clicks),
    sources:['Без метки','instagram','telegram'].map(t=>by('source',t)),languages:['ru','kk'].map(t=>by('language',t))});

  const items=()=>buttons.filter(b=>b.active);
  async function api(action,p){
    if(action==='people'){
      const term=(p.search||'').trim().toLowerCase().replace(/^@/,'');
      const list=records.filter(x=>criteria[p.group||'all'](x)&&(!term||String(x.id)===term||(!/^\d+$/.test(term)&&(x.username+' '+x.first_name).toLowerCase().includes(term))));
      const pages=Math.max(1,Math.ceil(list.length/8)),page=Math.min(pages-1,Math.max(0,p.page||0));
      return {page,pages,total:list.length,rows:list.slice(page*8,(page+1)*8)};
    }
    if(action==='profile')return records.find(x=>x.id===p.uid);
    if(action==='export')return {ok:true};
    if(action==='halt'){const j=hist.find(v=>v.id===p.job);j.skipped=j.pending;j.pending=0;j.stopped=true;}
    if(action==='open')return {...state,items:items(),favorites:[...state.favorites]};
    if(action==='heart'){
      state.favorites=state.favorites.filter(k=>k!==p.key);if(p.enabled)state.favorites.push(p.key);
      return {favorites:[...state.favorites]};
    }
    if(action==='notify'){state.muted=!p.enabled;redraw();return {muted:state.muted}}
    if(action==='click'){links[p.key]=(links[p.key]||0)+1;stats.links30[p.key]=(stats.links30[p.key]||0)+1;week[6].clicks++;return {}}
    if(action==='diagnose')return {channels:[{title:'Основной канал',name:'ДВИЖ · Демо',id:'',issues:[]},{title:'Резервный канал',name:'Резерв · Демо',id:'',issues:[]}]};
    if(action==='change'){
      if(!p.title||!p.url)throw Error('Заполни название и ссылку.');
      if(/^@[A-Za-z0-9_]{1,32}$/.test(p.url))p.url='https://t.me/'+p.url.slice(1);
      if(/^(t.me|telegram.me)\//.test(p.url))p.url='https://'+p.url;
      try{const u=new URL(p.url);if(u.protocol!=='https:'||!u.hostname.includes('.')||u.username||u.password||/\s/.test(p.url))throw Error()}catch{throw Error('Нужен адрес https://… или @username.')}
      const old=buttons.find(b=>b.key===p.key);
      if(!old&&buttons.filter(b=>b.key.startsWith('new_')).length>=12)throw Error('Уже есть 12 дополнительных кнопок.');
      if(old)Object.assign(old,p,{changed:true});else buttons.push({...p,key:'new_'+Date.now(),icon:'link'});
    }
    if(action==='reset'){
      const orig=source.find(b=>b.key===p.key);
      if(orig)buttons[buttons.findIndex(b=>b.key===p.key)]={...orig};else buttons=buttons.filter(b=>b.key!==p.key);
    }
    if(action==='draft'){
      if(!p.text.trim())throw Error('Введи текст.');
      draft=p.text+'\n\nАудитория · '+(segments.find(x=>x.key===p.segment)?.title||'Все подписчики');screen='draft';redraw();
    }
    return {buttons,stats,segments,history:hist};
  }
  function showChat(){document.body.classList.add('chatFocus');document.querySelector('#chatInner').scrollTop=0}
  function showApp(){document.body.classList.remove('chatFocus')}
  function challenge(retry=false){
    screen='captcha';
    let a,b;
    do{a=4+Math.floor(Math.random()*9);b=1+Math.floor(Math.random()*4)}while(form?.a===a&&form?.b===b);
    const answer=a+b;
    const answers=[answer-2,answer,answer+1,answer+3];
    for(let i=3;i>0;i--){const j=Math.floor(Math.random()*(i+1));[answers[i],answers[j]]=[answers[j],answers[i]]}
    form={a,b,answer,answers,retry};
  }
  function redraw(){
    if(!ui)return;
    const {esc}=ui;
    const btn=(name,action,style='')=>`<button data-chat="${action}" class="${style}">${esc(name)}</button>`;
    const row=(...values)=>`<div class="chatrow">${values.join('')}</div>`;
    const main=row(btn('‹   В главное меню','main'));
    function linkrows(group,edit=false){
      const rows=[];
      for(const x of group){
        const marked=state.favorites.includes(x.key);
        const label=(edit?(marked?'♥  ':'♡  '):'')+x.title;
        const el=btn(label,(edit?'toggle:':'go:')+x.key,edit&&marked?'hot':'');
        const prev=rows.at(-1);
        if(prev&&prev.els.length===1&&prev.short&&label.length<=15) prev.els.push(el);
        else rows.push({short:label.length<=15,els:[el]});
      }
      return rows.map(v=>row(...v.els)).join('');
    }
    let html='',title='',body='';
    switch(screen){
      case 'captcha':
        title='Вход в ДВИЖ     1 / 2';body=(form.retry?'Попробуй ещё раз':'Выбери ответ')+'  ·  '+form.a+' + '+form.b+' = ?';
        html=row(...form.answers.map(a=>btn(a,'answer:'+a)));break;
      case 'join':
        title='Подписки     2 / 2';body=['Основной канал','Резервный канал'].map((n,i)=>n+' · '+(confirmed[i]?'подписка есть':'подпишись')).join('\n');
        html=['Основной канал','Резервный канал'].map((n,i)=>row(btn((confirmed[i]?'✓  ':'')+n,'join:'+i,confirmed[i]?'green':''))).join('')+row(btn('Проверить подписки','verify','hot'));break;
      case 'saved':
        title='Избранное';body=state.favorites.length?'Твои быстрые ссылки.':'Сохрани здесь ссылки, которыми пользуешься чаще всего.';
        html=linkrows(items().filter(x=>state.favorites.includes(x.key)))+row(btn('Изменить избранное','select','hot'))+main;break;
      case 'select':
        title='Избранное';body='Отметь нужные ссылки. Изменения сохраняются сразу.';
        html=linkrows(items(),true)+row(btn('Готово','saved'));break;
      case 'reserve':
        title='Резерв';body='Запасные ссылки на случай, если основные не открываются.';
        html=linkrows(items().filter(x=>x.reserve))+main;break;
      case 'settings':
        title='Уведомления';body=state.muted?'Рассылка выключена.':'Рассылка включена.';
        html=row(btn(state.muted?'Включить':'Выключить','mute'))+main;break;
      case 'draft':
        title='Черновик · Демо';body=draft;html=row(btn('Тест отправки','fake','hot'),btn('Отмена','main'));break;
      case 'sent':
        title='Тест завершён';body='Сообщения никому не отправлены.';html=main;break;
      case 'success':
      case 'main':
      default:
        title='ДВИЖ   /   Все ссылки';body='Обе подписки подтверждены.';
        html=row(btn('Открыть ДВИЖ   ↗','app','hot'))+linkrows(items().filter(x=>!x.reserve))+
          row(btn('♡  Избранное','saved'),btn('Резерв','reserve'))+row(btn('Уведомления','settings'))+row(btn('Управление','admin'));
    }
    document.querySelector('#chatInner').innerHTML=`<div class="summary"><div class="chatphoto"></div><div class="bubble"><b>${esc(title)}</b><div>${esc(body)}</div></div></div><div class="keys">${html}</div><p class="feedback">${esc(feedback)}</p>`;
    feedback='';
  }
  async function press(str){
    const [act,k]=str.split(':');
    switch(act){
      case 'start':confirmed=[false,false];challenge();break;
      case 'answer':if(Number(k)===form.answer){screen='join';feedback='В демо нажми на оба канала.'}else challenge(true);break;
      case 'join':confirmed[Number(k)]=!confirmed[Number(k)];break;
      case 'verify':if(confirmed.every(Boolean))screen='main';else feedback='Нужны обе подписки.';break;
      case 'admin':showApp();ui.go('admin');break;
      case 'app':showApp();ui.refresh();break;
      case 'go':{const x=buttons.find(x=>x.key===k);ui.openLink(x.url,x.title);break}
      case 'toggle':await api('heart',{key:k,enabled:!state.favorites.includes(k)});await ui.refresh();break;
      case 'mute':state.muted=!state.muted;await ui.refresh();break;
      case 'fake':screen='sent';break;
      default:screen=act;
    }
    redraw();
  }
  function init(helpers){
    ui=helpers;
    document.addEventListener('click',e=>{
      const target=e.target.closest('[data-chat]');
      if(target)press(target.dataset.chat);
    });
    document.querySelector('#switchChat').onclick=showChat;
    document.querySelector('#switchApp').onclick=showApp;
    redraw();
  }
  return {api,init,redraw,showChat};
})();
