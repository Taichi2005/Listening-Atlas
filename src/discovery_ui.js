/* Discovery is an offline view of an explicitly bounded evidence snapshot.
   Every external target is made by spotifyLink and activated only by the user. */
const DISC_MODES=[
 ['new','✧','新規発掘','名称が確かで、観測履歴に記録のない候補'],
 ['recent','◉','最近の好みに近い','直近の聴取・保存との関係を重視'],
 ['explore','◇','探索強め','よく聴く名義の外も含めて探索'],
 ['saved','♡','保存したまま未記録','保存・プレイリストで見つけた未記録曲'],
 ['memory','↺','忘れた名曲','既に聴いた曲から久しぶりの再発掘']
];
const DISC_SECONDARY=[
 ['variant','別録音の可能性'],['unknown','名称未確認'],['limited','判定が限定的'],['collection','ローカルリスト']
];
const DISC_MARKS={interest:'気になる',hold:'保留',excluded:'除外'};
const DISC_CAT={new:'履歴に未記録',variant:'同名・別IDの記録あり',unknown:'名称未確認',limited:'観測範囲に制限あり',memory:'既聴・再発掘'};
const DISC_COUNT=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0?fmt(x):'—';
const DISC_ID=x=>typeof x==='string'&&x.length===22&&/^[A-Za-z0-9]{22}$/.test(x);
const DISC_DATE=x=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}(?:$|T)/.test(x)?x.slice(0,10):'未確認';
const DISC_LIST=x=>Array.isArray(x)?x:[];
const DISC_STRING=x=>typeof x==='string'?x:'';
function discoReadMarks(raw,entries){
 const marks=Object.create(null),v=JSON.parse(raw||'{}');
 if(v&&typeof v==='object'&&!Array.isArray(v)){
   for(const [id,m] of Object.entries(v))if(entries.has(id)&&typeof m==='string'&&Object.hasOwn(DISC_MARKS,m))marks[id]=m;
 }
 return marks;
}
function discoveryState(){
 if(state.discovery)return state.discovery;
 const d=D.discovery&&D.discovery.schema===1?D.discovery:{}, entries=new Map(), modes=new Map();
 for(const c of [...DISC_LIST(d.candidates),...DISC_LIST(d.rediscover)]){
   if(c&&DISC_ID(c.id)&&!entries.has(c.id))entries.set(c.id,c);
 }
 for(const m of DISC_LIST(d.modes)){
   if(!m||typeof m.id!=='string')continue;
   modes.set(m.id,{...m,order:[...new Set(DISC_LIST(m.order).filter(id=>entries.has(id)))]});
 }
 const scope=typeof D.discoveryScope==='string'&&/^[0-9a-f]{32}$/.test(D.discoveryScope)?'atlas-discovery-v1:'+D.discoveryScope:null;
 let marks=Object.create(null),storage=!!scope;
 try{
   if(scope){
     marks=discoReadMarks(localStorage.getItem(scope),entries);
   }
 }catch{storage=false}
 state.discovery={d,entries,modes,scope,storage,marks,mode:'new',sort:'recommended',status:'active',q:'',page:0,feedback:''};
 return state.discovery;
}
function discoSummary(){
 const s=discoveryState(),x=s.d.summary||{},ct=k=>s.modes.get(k)?.order.length||0;
 return '<div class="disco-summary" aria-label="発掘候補の概要">'+
  [['確認対象',DISC_COUNT(x.candidateTotal),'推薦・保存等の曲ID（重複除外）'],
   ['名称確認済み・未記録',DISC_COUNT(x.strictNamed??ct('new')),'履歴の記録と同名の照合を反映'],
   ['名称未確認・競合',DISC_COUNT(ct('unknown')),'わからない曲名は推測しない'],
   ['再発掘（表示上位）',DISC_COUNT(ct('memory')),typeof x.rediscoverTotal==='number'&&x.rediscoverTotal>ct('memory')?'該当 '+fmt(x.rediscoverTotal)+' 曲から上位を表示':'既に聴いた曲・新規候補とは別']].map(([k,v,n])=>
   '<div class="disco-stat"><span>'+E(k)+'</span><strong>'+E(v)+'</strong><small>'+E(n)+'</small></div>').join('')+'</div>';
}
function discoveryHome(){
 const s=discoveryState(),n=s.modes.get('new')?.order.length||0,m=s.modes.get('memory')?.order.length||0;
 if(!s.entries.size)return '';
 return '<section class="disco-home-link" aria-label="音楽を発掘"><div><p class="kicker">YOUR NEXT DISCOVERY</p><h2>次に聴きたい曲を探す</h2><p>記録から見つけた名称確認済み候補 '+fmt(n)+' 曲・既聴の再発掘 '+fmt(m)+' 曲。</p></div><button data-nav="discovery">音楽を発掘 →</button></section>';
}
function discoProfileLabel(){return typeof D.profile==='string'?D.profile:typeof D.profile?.label==='string'?D.profile.label:'このレポート';}
function discoMode(s,id){return s.modes.get(id)||{id,order:[],note:''}}
function discoMarksCount(s){return Object.values(s.marks).filter(v=>Object.hasOwn(DISC_MARKS,v)).length}
function discoModeButtons(s){
 const html=DISC_MODES.map(([id,icon,label,desc])=>{
   const n=discoMode(s,id).order.length;
   return '<button type="button" class="disco-mode" data-disco-mode="'+id+'" aria-pressed="'+(s.mode===id)+'"><span class="disco-mode-top"><span class="disco-icon" aria-hidden="true">'+icon+'</span><span class="disco-mode-count">'+fmt(n)+'<small> 曲</small></span></span><strong>'+E(label)+'</strong><span class="disco-mode-desc">'+E(desc)+'</span></button>'
 }).join('');
 const extra=DISC_SECONDARY.map(([id,label])=>'<button type="button" data-disco-mode="'+id+'" aria-pressed="'+(s.mode===id)+'">'+E(label)+' <span class="disco-small-count">'+fmt(id==='collection'?discoMarksCount(s):discoMode(s,id).order.length)+'</span></button>').join('');
 return '<section class="section disco-choose"><div class="disco-heading"><div><p class="kicker">CHOOSE YOUR MOOD</p><h2>どんな曲に出会いたい？</h2></div><span class="disco-local-label">オフライン · ルールベース<br><small>'+E(discoProfileLabel())+'</small></span></div><div class="disco-mode-grid" role="group" aria-label="発掘モード">'+html+'</div><div class="disco-extra" role="group" aria-label="別枠とローカルリスト"><span>別枠・リスト</span>'+extra+'</div></section>';
}
function discoCoverage(s){
 const x=s.d.summary||{},coverage=x.coverage||{},labels={extended:'長期聴取履歴',standard:'通常聴取履歴',raw:'技術ログの音声記録',recommendations:'Spotify推薦ログ'};
 let rows=[];
 for(const [key,label] of Object.entries(labels)){
  const c=coverage[key];if(!c)continue;
  if(key==='recommendations'&&typeof c==='object'){
    for(const k of ['Daylist','DJ','Release Radar']){
      const a=c[k];if(!a||typeof a!=='object')continue;
      rows.push([label+'：'+k,a.first&&a.last?DISC_DATE(a.first)+' ～ '+DISC_DATE(a.last)+' UTC':'期間未確認',DISC_COUNT(a.events)+' イベント / '+DISC_COUNT(a.tracks)+' 曲']);
    }continue;
  }

  if(typeof c==='string'){rows.push([label,c,'—']);continue}
  if(typeof c!=='object')continue;
  const range=c.first&&c.last?DISC_DATE(c.first)+' ～ '+DISC_DATE(c.last)+' UTC':'期間未確認';
  const n=c.rows??c.events??c.records??c.raw??c.count??c.uris;
  rows.push([label,range,DISC_COUNT(n)+' 行'+(typeof c.positive==='number'?' / 正の記録 '+DISC_COUNT(c.positive)+' 件':'')+(typeof c.files==='number'?' / '+DISC_COUNT(c.files)+' 分割':'')+(c.invalidFiles?' / 読取不能等 '+DISC_COUNT(c.invalidFiles)+' 分割':'')]);
 }
 const defs=DISC_LIST(s.d.definitions).filter(v=>typeof v==='string');
 return '<details class="disco-ledger"><summary><span><strong>出典・候補の絞り方</strong><small>記録の期間、照合の分母、未知・同名別録音について</small></span><span aria-hidden="true">＋</span></summary><div class="disco-ledger-inner">'+
  '<div class="disco-coverage-nums">'+[
   ['曲IDの照合対象',x.candidateTotal],['曲IDが記録にない',x.unrecorded],['同名・別IDの記録あり',x.variants],['名称未確認',x.unknownNames],['名称の競合',x.conflicts],['判定制限',x.limited],['別表示・分類矛盾のURIを保守除外',x.displayAliasExcluded],['ID記録あり',x.seenAny]
  ].map(([label,v])=>'<div><b>'+E(label)+'</b><strong>'+E(DISC_COUNT(v))+'</strong></div>').join('')+'</div>'+
  (rows.length?simpleTable(['資料','観測範囲','記録数（出典別）'],rows):'')+
  '<p class="note">基準日：'+E(DISC_DATE(x.anchorDate))+' UTC。照合対象はダウンロードしたデータ内のみ。欠測・未収録は「聴いていない」ことの証明ではありません。</p>'+
  (defs.length?'<ul class="disco-definition">'+defs.map(v=>'<li>'+E(v)+'</li>').join('')+'</ul>':'')+
  warn(DISC_LIST(s.d.warnings).filter(v=>typeof v==='string'))+'</div></details>';
}
function discoEvaluationSummary(e){
 if(e.available!==true)return '比較に必要な観測範囲を確認';
 const parse=x=>{const m=typeof x==='string'&&x.match(/^\s*([\d,]+)\s*\/\s*([\d,]+)/);return m?[Number(m[1].replace(/,/g,'')),Number(m[2].replace(/,/g,''))]:null};
 const comparisons=DISC_LIST(e.results).slice(0,2).map(r=>[parse(r.model),parse(r.baseline)]).filter(([a,b])=>a&&b&&a[1]>0&&a[1]===b[1]).map(([a,b])=>Math.sign(a[0]-b[0]));
 const prefix='有効 '+DISC_COUNT(e.samples)+' 週 · ';
 if(comparisons.length!==2)return prefix+'過去時点の候補と比較';
 if(comparisons.every(v=>v<0))return prefix+'週・曲の拾い上げは比較順を下回る';
 if(comparisons.every(v=>v===0))return prefix+'週・曲の拾い上げは比較順と同数';
 if(comparisons.every(v=>v>0))return prefix+'週・曲の拾い上げは比較順を上回る';
 return prefix+'指標によって比較順との差が異なる';
}
function discoEvaluation(){
 const e=D.discoveryEvaluation||{},rows=DISC_LIST(e.results).filter(r=>r&&typeof r.label==='string');
 return '<details class="disco-ledger disco-eval"><summary><span><strong>推薦順の簡易検証</strong><small>'+E(discoEvaluationSummary(e))+'</small></span><span aria-hidden="true">＋</span></summary><div class="disco-ledger-inner">'+
   (e.available===true?'<div class="disco-eval-overview"><div><span>有効な評価窓</span><strong>'+E(DISC_COUNT(e.samples))+'</strong></div><div><span>評価期間</span><b>'+E(e.period||'未確認')+'</b></div><div><span>比較順</span><b>'+E(e.baseline||'未確認')+'</b></div></div>'+simpleTable(['指標（分子 / 分母）','発掘ルール','比較順'],rows.map(r=>[r.label,r.model??'—',r.baseline??'—'])):'<div class="empty">'+E(e.reason||'比較に必要な推薦・時刻付き聴取記録が不足しています。')+'</div>')+
   '<p class="note">'+E(e.note||'過去のログだけから候補を作り、その後の観測された聴取と比較する簡易検証です。推薦によって聴いたという因果や将来の的中を保証しません。')+'</p><p class="note">名称未確認IDも含む、当時の推薦ID順の代理検証です。現在の名称確認済みモードそのものの精度ではありません。拾えた曲が少ない場合、わずかな差だけで優劣は確定できません。</p></div></details>';
}
function discoRows(s){
 let ids=s.mode==='collection'?[...s.entries.keys()].filter(id=>Object.hasOwn(s.marks,id)):discoMode(s,s.mode).order;
 let rows=ids.map((id,i)=>({c:s.entries.get(id),rank:i+1})).filter(r=>r.c);
 const q=clean(s.q);
 rows=rows.filter(({c})=>{
   const v=s.marks[c.id]||'';
   if(s.status==='active'&&v==='excluded'||Object.hasOwn(DISC_MARKS,s.status)&&s.status!==v)return false;
   if(q&&!clean([DISC_STRING(c.title),DISC_STRING(c.artist),...DISC_LIST(c.sources).map(DISC_STRING),...(c.nameStatus==='known'?[]:['名称未確認'])].join(' ')).includes(q))return false;
   return true;
 });
 const ev=r=>r.c.evidence||{},num=(v)=>typeof v==='number'&&Number.isFinite(v)?v:-1;
 const date=c=>DISC_STRING(c.last);
 const by={
  recent:(a,b)=>date(b.c).localeCompare(date(a.c)),
  events:(a,b)=>num(ev(b).recDays)-num(ev(a).recDays),
  frequency:(a,b)=>num(ev(b).recEvents)-num(ev(a).recEvents),
  affinity:(a,b)=>(ev(b).artistStatsAvailable===true&&ev(b).artistKnown===true?num(ev(b).artistRecent90):-1)-(ev(a).artistStatsAvailable===true&&ev(a).artistKnown===true?num(ev(a).artistRecent90):-1),
  title:(a,b)=>(DISC_STRING(a.c.title)||'名称未確認').localeCompare(DISC_STRING(b.c.title)||'名称未確認','ja')||DISC_STRING(a.c.artist).localeCompare(DISC_STRING(b.c.artist),'ja'),
  listened:(a,b)=>DISC_STRING(ev(b).lastPlayed).localeCompare(DISC_STRING(ev(a).lastPlayed))
 };
 if(Object.hasOwn(by,s.sort))rows.sort((a,b)=>by[s.sort](a,b)||a.rank-b.rank);
 return rows;
}
function discoScore(c,mode){
 const n=c.scoreByMode?.[mode];
 return typeof n==='number'&&Number.isFinite(n)?n.toLocaleString('ja-JP',{maximumFractionDigits:1}):null;
}
function discoScoreParts(c,mode){
 const parts=c.evidence?.scoreParts?.[mode];
 if(!parts||typeof parts!=='object')return [];
 const labels={recency:'提示の新しさ',repeat:'繰り返しの記録',sources:'推薦の出典数',affinity:'名義の聴取との関係',cooccurrence:'Daylistの共掲載',saved:'保存一覧',playlist:'プレイリスト',novelty:'探索の幅',skipPenalty:'明示スキップによる減点',elapsed:'経過日数'};
 return Object.entries(labels).filter(([k])=>typeof parts[k]==='number'&&Number.isFinite(parts[k])).map(([k,label])=>[label,(parts[k]>0?'+':'')+parts[k].toLocaleString('ja-JP',{maximumFractionDigits:2})+' 点']);
}
function discoDetailRows(c,mode){
 const x=c.evidence||{},artist=n=>x.artistKnown===true&&x.artistStatsAvailable===true?DISC_COUNT(n)+' 件':'未観測',skip=x.artistSkip,skipText=skip&&typeof skip.skips==='number'&&typeof skip.known==='number'&&skip.known>0?fmt(skip.skips)+' / '+fmt(skip.known)+' 件（明示フラグありの行だけ）':'未観測';
 const contexts=DISC_LIST(x.daylistContexts).map(a=>typeof a==='string'?a:Array.isArray(a)&&typeof a[0]==='string'?a[0]+(typeof a[1]==='number'?' ('+fmt(a[1])+')':''):a&&typeof a.label==='string'?a.label+(typeof a.events==='number'?' ('+fmt(a.events)+' 件)':''):a&&typeof a.term==='string'?a.term+(typeof a.count==='number'?' ('+fmt(a.count)+')':''):'').filter(Boolean).slice(0,12);
 return [
  ['候補の資料',DISC_LIST(c.sources).filter(v=>typeof v==='string').join('、')||'不明'],
  ['候補の提示日（UTC）',DISC_DATE(c.first)+' ～ '+DISC_DATE(c.last)],
  ['推薦の記録日数 / イベント数',DISC_COUNT(x.recDays)+' 日 / '+DISC_COUNT(x.recEvents)+' 件'],
  ['名義の直近30日・90日の正の記録',artist(x.artistRecent30)+' / '+artist(x.artistRecent90)],
  ['名義の全期間の正の記録',artist(x.artistAll)],
  ['名義の明示スキップ',skipText],
  ['現在の保存 / プレイリスト',x.saved===true?'保存一覧にあり / '+DISC_COUNT(x.playlistCount)+' リスト':x.saved===false?(L.libOK?'保存一覧との一致なし':'保存一覧未収録・読取不能')+' / '+DISC_COUNT(x.playlistCount)+' リスト':'保存情報未確認 / '+DISC_COUNT(x.playlistCount)+' リスト'],
  ['曲ID・名称の照合',DISC_CAT[c.category]||'判定制限'],
  ['Daylistの共掲載',typeof x.peerGroups==='number'?DISC_COUNT(x.peerGroups)+' / '+DISC_COUNT(x.peerTotal)+' 生成（採用した30秒以上の記録との照合）':'未観測'],
  ...(discoScore(c,mode)!==null?[['ルール内の優先度',discoScore(c,mode)+' / 100 点（確率ではありません）']]:[]),
  ...(c.category==='memory'?[['曲の正の履歴 / 観測行',DISC_COUNT(x.historyPositive)+' / '+DISC_COUNT(x.historyTotal)+' 件'],['曲の最初 / 最後の記録（UTC）',DISC_DATE(x.firstPlayed)+' / '+DISC_DATE(x.lastPlayed)]]:[]),
  ...(contexts.length?[['Daylistの文脈（曲自体のジャンルではない）',contexts.join('、')]]:[])
 ];
}
function discoQuickReasons(c,mode){
 const x=c.evidence||{},a=x.artistKnown===true&&x.artistStatsAvailable===true;
 const rec=x.recDays>0?'推薦 '+fmt(x.recDays)+' 日・'+fmt(x.recEvents)+' イベントに登場':x.recEvents>0?'推薦イベントに記録（日付未確認）':'';
 const aff=a?(x.artistAll>0?'同じ名義：直近90日 '+fmt(x.artistRecent90)+' 件の正の記録':'採用履歴で同じ名義の正の記録なし'):'';
 const peer=x.peerGroups>0?'30秒以上の記録のある曲とDaylist '+fmt(x.peerGroups)+' 回の共掲載':'';
 const saved=[x.saved===true?'保存一覧に収録':'',x.playlistCount>0?'プレイリスト '+fmt(x.playlistCount)+' 件に収録':''].filter(Boolean).join('・');
 const fallback=DISC_LIST(c.reasons).filter(v=>typeof v==='string'&&v.trim());
 let pref=mode==='memory'?['最後の正の記録 '+DISC_DATE(x.lastPlayed),'正の記録 '+DISC_COUNT(x.historyPositive)+' 件']:
   c.category==='variant'?['同じ曲名・名義の既存記録あり（別ID）',rec,saved]:
   c.category==='unknown'?['名称の根拠が不足・競合',rec,saved]:
   c.category==='limited'?['長期の曲ID照合などに制限あり',rec,saved]:
   mode==='recent'?[aff,peer,rec,saved]:
   mode==='explore'?[aff,peer,rec,saved]:
   mode==='saved'?[saved,aff,rec,peer]:[rec,aff,peer,saved];
 return [...new Set([...pref,...fallback].filter(Boolean))].slice(0,2);
}
function discoFactList(rows){return '<dl class="disco-facts">'+rows.map(([k,v])=>'<div><dt>'+E(k)+'</dt><dd>'+E(v)+'</dd></div>').join('')+'</dl>'}
function showDiscoDetail(id){
 const s=discoveryState(),c=s.entries.get(id);if(!c)return;
 const known=c.nameStatus==='known'&&typeof c.title==='string'&&typeof c.artist==='string';
 const title=known?c.title:'名称未確認の曲ページ',artist=known?c.artist:'曲名・名義を確定できません';
 const mode=s.mode==='collection'?c.category:s.mode,score=discoScore(c,mode),parts=discoScoreParts(c,mode);
 const reasons=DISC_LIST(c.reasons).filter(r=>typeof r==='string');
 $('#detailBody').innerHTML='<div class="disco-modal-head"><p class="kicker">DISCOVERY EVIDENCE ・ '+E(discoProfileLabel())+'</p><h2 id="dialogTitle">'+spotifyLink(c.id,known?c.title:'',known?c.artist:'',title,'tracklink','record')+'</h2><p class="sub">'+E(artist)+'</p><div class="disco-modal-meta"><span class="disco-cat">'+E(DISC_CAT[c.category]||'判定制限')+'</span>'+(score!==null?'<strong>優先度 '+E(score)+' / 100 点</strong>':'')+'<small>モード：'+E(discoLabel(s))+' · ルール内の点数であり確率ではありません</small></div></div>'+
 '<div class="disco-modal-grid"><section class="disco-modal-panel"><h3>なぜこの候補？</h3>'+(reasons.length?'<ul class="disco-definition">'+reasons.map(v=>'<li>'+E(v)+'</li>').join('')+'</ul>':empty('根拠の記録が不足しています。'))+
 '<p class="note">未記録はダウンロードされた観測範囲での判定です。別録音・名称の欠測やログ外の聴取は判断できません。</p>'+
 (parts.length?'<details class="disco-score-breakdown"><summary>優先度の点数内訳</summary>'+discoFactList(parts)+'<p class="note">加減点の合計を0〜100点に制限。発掘順では名義の偏りを抑える調整も行います。</p></details>':'')+'</section>'+
 '<section class="disco-modal-panel"><h3>照合した観測事実</h3>'+discoFactList(discoDetailRows(c,mode))+'</section></div>';
 detail.classList.add('disco-dialog');detail.showModal();$('#closeDialog').focus();
}
detail.addEventListener('close',()=>detail.classList.remove('disco-dialog'));
function discoCard(s,row){
 const c=row.c,x=c.evidence||{},mark=s.marks[c.id]||'',known=c.nameStatus==='known'&&typeof c.title==='string'&&c.title.trim()&&typeof c.artist==='string'&&c.artist.trim();
 const title=known?c.title:'名称未確認の曲ページ';
 const artist=known?c.artist:c.nameStatus==='conflict'?'名前の照合結果が競合':'曲名・アーティストの確かな記録がありません';
 const reasons=discoQuickReasons(c,s.mode==='collection'?c.category:s.mode);
 const sources=DISC_LIST(c.sources).filter(r=>typeof r==='string').slice(0,7);
 const scoreMode=s.mode==='collection'?c.category:s.mode,score=discoScore(c,scoreMode),memory=c.category==='memory',meta=memory?[
  ['正の記録',DISC_COUNT(x.historyPositive)+' 件'],['最後の記録',DISC_DATE(x.lastPlayed)]
 ]:[
  ['推薦に現れた日',DISC_COUNT(x.recDays)+' 日'],['名義の直近90日',x.artistKnown===true&&x.artistStatsAvailable===true?DISC_COUNT(x.artistRecent90)+' 件':'未観測']
 ];
 return '<article class="disco-card '+(mark?'has-mark':'')+(mark==='excluded'?' is-excluded':'')+'" data-disco-card="'+E(c.id)+'">'+
   '<div class="disco-card-top"><span class="disco-rank">#'+String(row.rank).padStart(2,'0')+'</span><span class="disco-cat cat-'+(Object.hasOwn(DISC_CAT,c.category)?c.category:'limited')+'">'+E(DISC_CAT[c.category]||'判定制限')+'</span>'+(mark?'<span class="disco-mark-label">'+E(DISC_MARKS[mark])+'</span>':'')+(score!==null?'<span class="disco-score" title="モード内のルール点・確率ではありません">'+'<small>優先度 </small>'+E(score)+'<small> 点</small></span>':'')+'</div>'+
   '<h3>'+spotifyLink(c.id,known?c.title:'',known?c.artist:'',title,'tracklink disco-track','record')+'</h3><p class="disco-artist">'+E(artist)+'</p>'+
   '<div class="disco-source-chips">'+(sources.length?sources.map(v=>'<span class="chip">'+E(v)+'</span>').join(''):'<span class="chip">出典未確認</span>')+'</div>'+
   '<div class="disco-reasons"><span class="disco-caption">なぜこの候補？</span>'+(reasons.length?'<ul>'+reasons.slice(0,2).map(v=>'<li>'+E(v)+'</li>').join('')+'</ul>':'<p>判定に使える根拠が限られています。</p>')+'</div>'+
   '<div class="disco-mini">'+meta.map(([k,v])=>'<div><span>'+E(k)+'</span><b>'+E(v)+'</b></div>').join('')+'</div>'+
   '<button type="button" class="disco-detail-btn" data-disco-detail="'+E(c.id)+'">根拠を詳しく見る →</button>'+
   '<div class="disco-actions" role="group" aria-label="'+E(title+' のローカル状態')+'">'+Object.entries(DISC_MARKS).map(([v,label])=>'<button type="button" data-disco-mark="'+v+'" data-track="'+E(c.id)+'" aria-pressed="'+(mark===v)+'" title="'+E(label+'（もう一度押すと解除）')+'">'+(mark===v?'✓ ':'')+E(label)+'</button>').join('')+'</div></article>';
}
function discoLabel(s){
 const found=DISC_MODES.find(m=>m[0]===s.mode);return found?found[2]:DISC_SECONDARY.find(x=>x[0]===s.mode)?.[1]||'発掘候補';
}
function discoveryPage(){
 const s=discoveryState(),rows=discoRows(s),size=12,pages=Math.ceil(rows.length/size);
 s.page=Math.max(0,Math.min(s.page,Math.max(0,pages-1)));
 const m=discoMode(s,s.mode),note=s.mode==='collection'?'このレポート内だけの気になる曲、保留、除外を一覧にします。':m.note||'候補がない場合、他のモードや提供データを確認してください。';
 const total=s.mode==='collection'?discoMarksCount(s):m.order.length,cap=s.mode==='memory'&&typeof s.d.summary?.rediscoverTotal==='number'&&s.d.summary.rediscoverTotal>total?' / 該当 '+fmt(s.d.summary.rediscoverTotal)+' 曲から上位表示':'';
 const prior=s.page*size,batch=rows.slice(prior,prior+size);
 const pager='<div class="disco-pager"><button type="button" data-disco-step="-1"'+(s.page===0?' disabled':'')+'>前へ</button><span>'+E(rows.length?fmt(prior+1)+'–'+fmt(prior+batch.length)+' / '+fmt(rows.length):'0 件')+' · '+E(pages?(s.page+1)+' / '+pages+' ページ':'0 ページ')+'</span><button type="button" data-disco-step="1"'+(s.page+1>=pages?' disabled':'')+'>次へ</button></div>';
 const sortOpts=[['recommended','発掘順（名義の偏りを抑制）'],['recent','候補の最終提示日'],['events','推薦の日数'],['frequency','推薦イベント数'],['affinity','名義の直近90日'],['title','曲名順'],['listened','既聴の最終記録']];
 const markOpts=[['active','除外以外'],['interest','気になる'],['hold','保留'],['excluded','除外のみ'],['all','すべて']];
 const stored=s.storage?'このレポートにだけ保存':'保存不可：この画面内のみ';
 return '<div class="disco-intro"><div><p class="kicker">PERSONAL DISCOVERY · LOCAL ONLY</p><h2>ログの奥に眠る、次の1曲。</h2><p>Spotifyから届いた推薦・ライブラリと聴取記録を突き合わせ、まだ記録にない候補や、久しぶりの曲を探します。AI音源・外部API・Spotifyの設定変更は使いません。</p></div><div class="disco-source-note"><strong>未記録 ≠ 未聴</strong><small>収録期間内で確認した結果です。情報のない曲名やジャンルは推測しません。</small><button type="button" data-nav="recommendations" class="disco-source-button">推薦ログの根拠 →</button></div></div>'+
   discoSummary()+(s.d.summary?.available===false?warn(DISC_LIST(s.d.warnings).filter(v=>typeof v==='string')):s.d.summary?.longHistoryAvailable===false?'<div class="warn">長期履歴の曲IDが不足しているため、未記録の確証を得られない候補は「判定が限定的」へ分けています。観測されていないことだけで未聴とは断定しません。</div>':'')+discoModeButtons(s)+
   '<section class="section disco-results"><div class="disco-heading"><div><p class="kicker">YOUR DISCOVERY LIST</p><h2>'+E(discoLabel(s))+' <span class="disco-result-count">'+fmt(total)+' 曲'+E(cap)+'</span></h2><p class="note">'+E(note)+'</p></div><div class="disco-storage"><span aria-hidden="true">●</span> '+E(stored)+'<small>Spotifyの保存や履歴は変更しません</small><small>'+E(discoProfileLabel())+'</small></div></div>'+
   '<div class="disco-controls controls"><label>曲・名義を検索<input id="disco-q" type="search" maxlength="120" placeholder="曲名 / アーティスト / 出典" value="'+E(s.q)+'"></label><label>表示順<select id="disco-sort">'+sortOpts.map(([v,l])=>option(v,l,s.sort)).join('')+'</select></label><label>ローカル状態<select id="disco-status">'+markOpts.map(([v,l])=>option(v,l,s.status)).join('')+'</select></label><button type="button" data-disco-clear>絞り込みを解除</button></div>'+
   '<div class="disco-result-strip" aria-live="polite"><span>'+fmt(rows.length)+' 曲を表示対象に選択 · '+fmt(total)+' 曲中</span><span>'+E(s.feedback||'各曲の名前はSpotifyアプリへのリンク、WebはHTTPSリンク')+'</span></div>'+
   (batch.length?'<div class="disco-grid">'+batch.map(row=>discoCard(s,row)).join('')+'</div>':empty(s.entries.size?'この条件の候補はありません。別モード・絞り込み・名称未確認の別枠を確認してください。':'発掘に使える曲IDの資料が未収録です。長期履歴、アカウント情報、技術ログを同じ人のZIPから取り込むと、照合の根拠が増えます。'))+
   pager+'</section>'+discoCoverage(s)+discoEvaluation();
}
function discoReturnFocus(selector,fallback='#disco-status'){
 const node=document.querySelector(selector)||document.querySelector(fallback);
 node?.focus({preventScroll:true});
}
function discoPersist(s,id){
 if(!s.scope){s.storage=false;return}
 // Merge only the user's edited track into the latest local collection.
 // This avoids losing unrelated changes in another window of the same report.
 try{
  const latest=discoReadMarks(localStorage.getItem(s.scope),s.entries);
  if(Object.hasOwn(s.marks,id))latest[id]=s.marks[id];else delete latest[id];
  localStorage.setItem(s.scope,JSON.stringify(latest));s.marks=latest;s.storage=true;
 }catch{s.storage=false}
}
window.addEventListener('storage',e=>{
 const s=state.discovery;if(!s?.scope||e.key!==s.scope)return;
 try{s.marks=discoReadMarks(e.newValue,s.entries);s.storage=true;
     if(state.page==='discovery'){s.feedback='同じレポートのローカル状態を更新しました';paint()}}
 catch{s.storage=false}
});
document.addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b||state.page!=='discovery')return;
 const s=discoveryState();
 if(b.dataset.discoMode){
   const id=b.dataset.discoMode;if(!DISC_MODES.some(x=>x[0]===id)&&!DISC_SECONDARY.some(x=>x[0]===id))return;
   s.mode=id;s.page=0;s.sort='recommended';s.status=id==='collection'?'all':'active';s.feedback='';paint();discoReturnFocus('[data-disco-mode="'+id+'"]');return;
 }
 if(b.dataset.discoDetail){showDiscoDetail(b.dataset.discoDetail);return}
 if(b.dataset.discoMark){
   const k=b.dataset.discoMark,id=b.dataset.track;
   if(!Object.hasOwn(DISC_MARKS,k)||!DISC_ID(id)||!s.entries.has(id))return;
   const was=s.marks[id]===k;
   if(was)delete s.marks[id];else s.marks[id]=k;
   discoPersist(s,id);s.feedback=was?DISC_MARKS[k]+'を解除しました':DISC_MARKS[k]+'に追加しました';if(!s.storage)s.feedback+='（この画面内のみ）';
   paint();discoReturnFocus('[data-disco-mark="'+k+'"][data-track="'+id+'"]');return;
 }
 if(b.hasAttribute('data-disco-clear')){s.q='';s.sort='recommended';s.status=s.mode==='collection'?'all':'active';s.page=0;s.feedback='';paint();discoReturnFocus('#disco-q');return}
 if(b.dataset.discoStep){
   const d=Number(b.dataset.discoStep);if(![-1,1].includes(d))return;s.page+=d;s.feedback='';paint();document.querySelector('.disco-results')?.scrollIntoView({block:'start'});discoReturnFocus('[data-disco-step="'+d+'"]:not([disabled])','[data-disco-step]:not([disabled])');
 }
});
document.addEventListener('change',e=>{
 if(state.page!=='discovery')return;const id=e.target.id,s=discoveryState();
 if(id==='disco-sort'||id==='disco-status'){
  s[id==='disco-sort'?'sort':'status']=e.target.value;s.page=0;s.feedback='';paint();discoReturnFocus('#'+id);
 }
});
function discoSearch(t){
 if(t.id!=='disco-q'||state.page!=='discovery')return;const s=discoveryState();
 const pos=t.selectionStart;s.q=t.value.slice(0,120);s.page=0;s.feedback='';paint();const n=document.querySelector('#disco-q');n?.focus({preventScroll:true});try{n?.setSelectionRange(pos,pos)}catch{}
}
document.addEventListener('input',e=>{if(!e.isComposing)discoSearch(e.target)});
document.addEventListener('compositionend',e=>discoSearch(e.target));
setHead();paint();
