/* Изолированные тесты шаблонов и переходов, без сетевого доступа и браузера. */
const vm = require('node:vm');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const read = name=>fs.readFileSync(path.resolve(__dirname,'..',name),'utf8');
const readSrc = process.argv[2] ? fs.readFileSync(process.argv[2],'utf8').match(/<script>([\s\S]+?)<\/script>/)[1] :
    read('demo/preview.js')+'\n'+read('web/app.js');
const elements={};
function element(selector){
  if(!elements[selector])elements[selector]={
    innerHTML:'',value:'',classList:{add(){},remove(){}},scrollTop:0,
    addEventListener(){},showModal(){this.open=true},close(){this.open=false},focus(){}
  };
  return elements[selector];
}
const doc={querySelector:element,addEventListener(){},body:element('body')};
const ctx=vm.createContext({window:{},document:doc,console,URL,URLSearchParams,structuredClone,
  location:{search:''},setTimeout:()=>0,clearTimeout(){},assert});
async function run(){
 vm.runInContext(readSrc,ctx);
 await new Promise(resolve=>setImmediate(resolve));
 const check=src=>vm.runInContext(src,ctx);
 const html=selector=>element(selector).innerHTML;
 const press=(action)=>check('act({dataset:{do:'+JSON.stringify(action)+'}})');
 assert.match(html('#view'),/Luciano/);
 assert.match(html('#chatInner'),/Открыть ДВИЖ/);
 assert.match(html('#view'),/Отзывы/);
 await press('like:chat');
 await press('heart');
 assert.match(html('#view'),/Убрать из избранного · Чат/);
 await press('reserve');
 assert.match(html('#view'),/Резервный чат/);
 await press('search');
 element('#searchBox').value='опер';
 check('match()');
 assert.match(html('#results'),/Оператор/);
 assert.doesNotMatch(html('#results'),/Отзывы/);
 await press('close');
 await press('admin');
 assert.match(html('#view'),/Динамика/);
 await press('range:30');
 await press('metric:unique');
 assert.match(html('#view'),/Уникальные пользователи/);
 await press('tab:users');
 await check('loadPeople()');
 assert.match(html('#peopleRows'),/9000100001/);
 await press('user:9000100001');
 assert.match(html('#modal'),/Telegram ID/);
 await press('close');
 await check('term="demo_1000";loadPeople()');
 assert.match(html('#peopleRows'),/Найдено · 1/);
 await press('export');
 assert.match(html('#modal'),/Экспорт в CSV/);
 await press('close');
 await press('tab:buttons');
 await press('edit:chat');
 assert.match(html('#modal'),/Изменить кнопку/);
 await check('mutate("change",{key:"chat",url:"@mychat",title:"Отдел <тест>",active:true,reserve:false})');
 await press('home');
 assert.match(html('#view'),/Отдел &lt;тест&gt;/);
 assert.match(html('#chatInner'),/Отдел &lt;тест&gt;/);
 await press('admin');
 await press('tab:checks');
 await press('diagnose');
 assert.match(html('#view'),/Бот назначен/);
 await press('tab:post');
 assert.match(html('#view'),/Активны 7 дней/);
 await press('askHalt:6');
 await press('halt:6');
 assert.match(html('#view'),/Остановлена/);
 await check('mutate("draft",{text:"Тестовая публикация"})');
 assert.match(html('#chatInner'),/Тестовая публикация/);
 assert.match(html('#modal'),/Черновик готов/);
 console.log('OK: главная, избранное, резерв, поиск, статистика, кнопки, диагностика, черновик, графики, пользователи, профили, поиск по username, CSV, остановка очереди.');
}
run().catch(e=>{console.error(String(e).slice(0,480),e.stack?.split('\n').slice(-4));process.exitCode=1});
