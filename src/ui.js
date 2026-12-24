'use strict';
const $=s=>document.querySelector(s), D=JSON.parse($('#dataset').textContent), L=D.listen, fmt=n=>Number(n||0).toLocaleString('ja-JP'), E=x=>String(x??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])), div=(a,b)=>b?Math.round(1000*a/b)/10:null, pct=(a,b)=>b?div(a,b)+'%':'—', hr=n=>Number((n/36e5).toFixed(1)).toLocaleString('ja-JP')+' 時間', duration=n=>n==null?'—':n>=36e5?hr(n):n>=60000?(n/60000).toLocaleString('ja-JP',{maximumFractionDigits:1})+' 分':(n/1000).toLocaleString('ja-JP',{maximumFractionDigits:1})+' 秒';
const cfg={home:['01 / LISTENING OVERVIEW','聴取の概要','よく聴いた曲と、そこから見える傾向。'],ranking:['02 / TRACK EXPLORER','曲ランキング','お気に入りを、時間・回数・再聴日数・保存という異なる証拠から探せます。'],taste:['03 / TASTE PROFILE','嗜好・ジャンル','聴取実績から見た特徴と、Spotify公式の年次集計を分けて表示します。'],recommendations:['04 / DISCOVERY','レコメンド','提示・生成された候補と、実際の聴取や保存を混同せずに比較します。'],technical:['05 / PLAYBACK LAB','技術ログ','再生環境や品質を、記録されたイベントの範囲で読み解きます。'],guide:['06 / FIELD NOTES','資料と定義','どの記録を使い、何が分からないかを確認できます。']};
const S=L.source||{}, extended=S.primary==='extended', allDates=L.dates, minDay=allDates[0]||'', maxDay=allDates.at(-1)||'', years=[...new Set(allDates.map(d=>d.slice(0,4)))].reverse(), state={page:'home',start:minDay,end:maxDay,period:'all',q:'',sort:'ms',scope:'all',only:'',p:0,sec:{},activeSections:{}};
const body=$('#content'), range=$('#range'), detail=$('#detail');
let theme='system';try{const t=localStorage.getItem('atlas-theme');if(['system','dark','light'].includes(t))theme=t}catch{}
function applyTheme(t){theme=t;const root=document.documentElement;if(t==='system')delete root.dataset.theme;else root.dataset.theme=t;$('#theme').value=t;try{localStorage.setItem('atlas-theme',t)}catch{}}
applyTheme(theme);$('#theme').addEventListener('change',e=>applyTheme(e.target.value));
if(D.profile){const label=typeof D.profile==='string'?D.profile:D.profile.label;$('#profile').textContent=label+' ／ 今回選択されたデータだけを集計';if(D.profile.warnings)$('#profile').innerHTML+='<div class="note">'+D.profile.warnings.map(E).join('<br>')+'</div>'}
function spotifyLink(id,title,artist,caption,cls='tracklink'){
 const exact=typeof id==='string'&&/^[A-Za-z0-9]{22}$/.test(id);
 if(!exact&&(!title||!artist))return E(caption||title||'曲名未収録');
 const href=exact?'https://open.spotify.com/track/'+id:'https://open.spotify.com/search/'+encodeURIComponent(title+' '+artist);
 const label=exact?'Spotify 曲ページ（記録のIDから）':'Spotify で曲名・名義を検索（曲ID未確認）';
 return '<a class="'+cls+'" href="'+E(href)+'" target="_blank" rel="noopener noreferrer" title="'+E(label)+'" aria-label="'+E((caption||title||'曲名未収録')+' — '+label)+'">'+E(caption||title||'曲名未収録')+' ↗</a><span class="linkbadge">'+(exact?'曲ページ':'検索')+'</span>';
}
function tracklink(r,caption,cls){const html=spotifyLink(r.trackId,r.title,r.artist,caption,cls);return r.trackId&&r.idSource!=='extended'?html.replaceAll('Spotify 曲ページ（記録のIDから）','Spotify 曲ページ（曲名と名義が一意に照合。履歴の録音と同一とは限りません）'):html}

function option(v,t,x){return '<option value="'+E(v)+'"'+(v===x?' selected':'')+'>'+E(t)+'</option>'}
function empty(t){return '<div class="empty">'+E(t)+'</div>'}
function warn(list){return (list||[]).map(t=>'<div class="warn">'+E(t)+'</div>').join('')}
function box(t,n,b,k=''){return '<section class="section">'+(k?'<p class="kicker">'+E(k)+'</p>':'')+'<h2>'+E(t)+'</h2>'+(n?'<p class="note">'+E(n)+'</p>':'')+b+'</section>'}
function tile(k,v,n){return '<div class="tile"><b>'+E(k)+'</b><strong>'+E(v)+'</strong><small>'+E(n)+'</small></div>'}
function metrics(arr){return '<div class="metrics">'+arr.map(t=>tile(...t)).join('')+'</div>'}
function simpleTable(head,rows,links=null,linkcol=1){return rows.length?'<div class="tablewrap"><table><thead><tr>'+head.map(x=>'<th scope="col">'+E(x)+'</th>').join('')+'</tr></thead><tbody>'+rows.map((row,ri)=>'<tr>'+row.map((x,i)=>'<td>'+((links&&i===linkcol&&links[ri])?spotifyLink(links[ri],x,row[linkcol+1],x):E(x))+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>':empty('この条件に該当するデータはありません。')}
function evidence(t,d,tag='実績'){return '<div class="evidence"><span class="chip'+(tag==='年次資料'?' other':'')+'">'+E(tag)+'</span><b>'+E(t)+'</b><small>'+E(d)+'</small></div>'}
function bars(rows,format=duration){const max=Math.max(1,...rows.map(x=>x[1]));return rows.length?'<div class="bars">'+rows.map(([k,v])=>'<div class="barrow"><span>'+E(k)+'</span><div class="track" aria-hidden="true"><div class="fill" style="width:'+Math.min(100,100*v/max).toFixed(2)+'%"></div></div><span>'+E(format(v))+'</span></div>').join('')+'</div>':empty('表示できる記録はありません。')}
function clean(s){return String(s).normalize('NFKC').toLocaleLowerCase('ja-JP').trim()}
function setHead(){const [k,t,n]=cfg[state.page];$('#eyebrow').textContent=k;$('#title').textContent=t;$('#sub').textContent=n;document.querySelectorAll('[data-page]').forEach(b=>{if(b.dataset.page===state.page)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});range.hidden=!['home','ranking','taste'].includes(state.page);range.innerHTML='<label>聴取期間 <select id="period">'+[['all','全期間'],['30','直近30日'],['90','直近90日'],...years.map(y=>['year:'+y,y+' 年']),['custom','期間を指定']].map(([v,t])=>option(v,t,state.period)).join('')+'</select></label><label>開始 <input type="date" id="from" aria-label="開始日" value="'+E(state.start)+'"></label><label>終了 <input type="date" id="to" aria-label="終了日" value="'+E(state.end)+'"></label><span class="hint">日本時間（JST） · 直近＝主要履歴の最終日から</span>'}
function navigate(p){if(!Object.hasOwn(cfg,p))return;state.page=p;setHead();paint();window.scrollTo({top:0});}

function sourceDate(s){return typeof s==='string'?s.replace('T',' ').replace(/\+09:00$/,''):'—'}
function sourceRange(x){return x?.first&&x?.last?sourceDate(x.first)+' ～ '+sourceDate(x.last)+' JST':'記録なし'}
function sourceInfo(page){
 if(!S.primary)return '';
 const a=S.standard||{},x=S.extended||{},active=extended?x:a,other=a.outside||{};
 const title=extended?'長期ストリーミング履歴':'アカウント情報・通常履歴',has=Boolean(active.first&&active.last);
 const short=page==='ranking'||page==='taste';
 const note=extended?'音楽の全期間集計・ランキングは長期履歴のみ。通常履歴や技術ログは加算しません。':S.primary==='standard'?'通常の音楽履歴のみ。長期ストリーミング履歴ZIPを追加すると、より長い期間を分析できます。':'有効な音楽履歴の入力がありません。年次資料・推薦・技術ログとは区別します。';
 let result='<section class="section coverage-strip" aria-label="主要履歴と観測範囲"><div class="coverage-title"><span class="chip">'+(extended?'長期履歴を使用':S.primary==='standard'?'通常履歴を使用':'音楽履歴未収録')+'</span><strong>'+E(has?title+' · '+sourceRange(active):'有効な音楽の終了日時が未確認')+'</strong></div><p class="note">'+E(note)+'</p>';
 if(extended&&!short&&Number(a.files)>0){
  result+='<div class="coverage-secondary"><strong>通常履歴は別資料</strong><p>'+E(sourceRange(a))+' · '+fmt(a.raw)+' 入力行（主要集計には未加算）</p>';
  if(other.rows)result+='<span>長期の観測範囲外：'+fmt(other.rows)+' 行 · 正の履歴 '+fmt(other.positive)+' 件 · '+E(duration(other.ms))+' ／ '+E(sourceRange(other))+'</span>';
  else result+='<span>長期の観測範囲外と確認できた通常履歴はありません。</span>';
  result+='<small>通常履歴の時刻は分精度。同じ境界分は範囲外と判定しません。期間違い・重複があるため合算しません。</small></div>';
 }
 return result+'</section>';
}
function annual(a){
 const y={};for(const [month,ms] of Object.entries(a.months)){const year=month.slice(0,4);y[year]=(y[year]||0)+ms}
 return box('年別の聴取時間','選択期間内の正の音楽聴取時間（終了日時の日本時間）。最初と最後の年は部分年の場合があります。',bars(Object.entries(y).map(([year,ms])=>[year+' 年',ms])),'YEAR BY YEAR');
}
function behaviorPanel(a){
 const b=a.behavior;if(!extended||!b||!b.n)return '';
 const flags=[['スキップ','skipped'],['シャッフル','shuffle'],['オフライン','offline'],['プライベートセッション','incognito']];
 const rows=flags.map(([label,key])=>{const v=b[key];return [label,v[1]?fmt(v[0])+' / '+fmt(v[1]):'未収録',pct(v[0],v[1]),fmt(Math.max(0,b.n-v[1]))+' 行']});
 const reasonNames={trackdone:'曲の終了',fwdbtn:'次へ',backbtn:'前へ',endplay:'再生終了',clickrow:'行を選択',playbtn:'再生ボタン',appload:'アプリ起動',remote:'リモート操作',trackerror:'トラックエラー','unexpected-exit':'予期しない終了','unexpected-exit-while-paused':'停止中の予期しない終了',logout:'ログアウト',popup:'ポップアップ',uriopen:'URIを開く',autoplay:'自動再生',clickplay:'再生を選択',clickside:'サイド項目を選択',error:'エラー',restart:'再開',changepage:'ページ変更',other:'その他'};
 function reasons(key){const obj=b[key]||{},den=Object.values(obj).reduce((x,y)=>x+y,0);const entries=Object.entries(obj).sort((x,y)=>y[1]-x[1]||x[0].localeCompare(y[0]));return '<p class="note">記録あり '+fmt(den)+' / '+fmt(b.n)+' 行（不明 '+fmt(Math.max(0,b.n-den))+'）</p>'+simpleTable(['ログ上の理由（分類）','記録数','記録ありの比率'],entries.map(([k,n])=>[reasonNames[k]||'その他',fmt(n),pct(n,den)]))}
 return box('再生時の記録','長期履歴の選択期間内の有効な音楽行（0msを含む '+fmt(b.n)+' 行）。各項目は true/false の値が存在する行のみを分母とします。スキップはログのフラグであり、嫌いな曲・完走率を表すものではありません。',simpleTable(['観測項目','true / 記録あり','観測比率','不明'],rows)+'<details><summary>再生を開始・終了した理由（記録がある行のみ）</summary><div class="grid"><section><h3>開始理由</h3>'+reasons('start')+'</section><section><h3>終了理由</h3>'+reasons('end')+'</section></div></details>','PLAYBACK BEHAVIOR');
}

function aggregate(){
 const a={rows:0,pos:0,ms:0,q30:0,unknown:0,unknownMs:0,zero:0,ndays:0,tracks:[],artists:[],months:{},hours:Array(24).fill(0),wd:Array(7).fill(0),ids:new Map()};
 const start=state.start||minDay, end=state.end||maxDay; a.first=start;a.last=end; a.reversed=Boolean(start&&end&&end<start);
 const include=allDates.map(d=>(!start||d>=start)&&(!end||d<=end));
 for(let i=0;i<allDates.length;i++){if(!include[i])continue;const [r,p,ms,q,u,um,z,h]=L.days[i],dt=allDates[i];a.rows+=r;a.pos+=p;a.ms+=ms;a.q30+=q;a.unknown+=u;a.unknownMs+=um;a.zero+=z;if(p)a.ndays++;const m=dt.slice(0,7);a.months[m]=(a.months[m]||0)+ms;a.wd[new Date(dt+'T00:00:00Z').getUTCDay()]+=ms;h.forEach((x,j)=>a.hours[j]+=x)}
 const artists=new Map;
 if(extended&&Array.isArray(L.behavior?.days)){const b={n:0,skipped:[0,0],shuffle:[0,0],offline:[0,0],incognito:[0,0],start:Object.create(null),end:Object.create(null)};L.behavior.days.forEach((v,i)=>{if(!include[i]||!v)return;b.n+=v.n||0;for(const k of ['skipped','shuffle','offline','incognito']){b[k][0]+=v[k]?.[0]||0;b[k][1]+=v[k]?.[1]||0}for(const k of ['start','end'])for(const [reason,n] of Object.entries(v[k]||{}))b[k][reason]=(b[k][reason]||0)+n});a.behavior=b}
 L.tracks.forEach(([artist,title,saved,lists,uris,log,trackId,idSource],id)=>{let ms=0,ct=0,q30=0,days=0,fs='',ls='',mm={};for(const [i,c,q,v] of log){if(!include[i])continue;const d=allDates[i];ms+=v;ct+=c;q30+=q;days++;if(!fs)fs=d;ls=d;const m=d.slice(0,7);mm[m]=(mm[m]||0)+v}const r={id,artist,title,saved,lists,uris,trackId,idSource,ms,ct,q30,days,repeat:Math.max(0,days-1),fs,ls,mm};a.tracks.push(r);a.ids.set(id,r);if(ms){let ar=artists.get(artist)||{artist,ms:0,ct:0,songs:0};ar.ms+=ms;ar.ct+=ct;ar.songs++;artists.set(artist,ar)}});
 a.ranked=a.tracks.filter(r=>r.ms>0).sort(compare('ms'));a.artists=[...artists.values()].sort((x,y)=>y.ms-x.ms||x.artist.localeCompare(y.artist,'ja'));return a}
function compare(v){return (a,b)=>(b[v]-a[v])||(b.ms-a.ms)||(b.ct-a.ct)||a.artist.localeCompare(b.artist,'ja')||a.title.localeCompare(b.title,'ja')||a.id-b.id}
let agg=aggregate();function update(){agg=aggregate();state.p=0;setHead();paint()}
function rankList(rows){return rows.length?rows.map((r,i)=>'<div class="pickrow"><span class="num">'+String(i+1).padStart(2,'0')+'</span><div>'+tracklink(r,r.title,'tracklink trackrowlink')+'<small>'+E(r.artist)+' · <button class="textbtn" data-detail="'+r.id+'">詳細</button></small></div><span class="stat">'+E(duration(r.ms))+'</span></div>').join(''):empty('期間内に曲を特定できる正の聴取実績はありません。')}
function facts(a){if(!a.pos)return empty('この期間に正の聴取実績はありません。');const art=a.artists[0],rep=a.ranked.filter(r=>r.days>1),saved=a.ranked.filter(r=>r.saved);return (art?evidence(art.artist+' が最多',duration(art.ms)+'、期間内の総聴取時間の '+pct(art.ms,a.ms)+'。曲名とアーティスト名が判明した記録から順位付け。'):'')+evidence('複数日に聴いた曲 '+fmt(rep.length)+' 曲',fmt(a.ranked.length)+' 曲のうち、正の履歴が別日にある曲。セッション数や好きの自己申告ではありません。')+(L.libOK?evidence('保存曲に使った時間 '+pct(saved.reduce((n,r)=>n+r.ms,0),a.ms),extended?'履歴と保存リストの曲URI一致。IDなし同士は曲名と名義で別枠照合。未保存が「嫌い」という意味ではありません。':'現在の保存リストとの曲名・アーティスト名一致。未保存が「嫌い」という意味ではありません。','保存と照合'):evidence('保存曲の照合は未集計','YourLibrary.json を読み取れないため保存率は表示しません。','資料不足'))}
function home(a){const lead=a.ranked[0],hero=lead?'<section class="hero"><div class="heroTop"><p class="kicker">ON REPEAT / 時間で見る１位</p><span class="ribbon">聴取実績</span></div><h2>'+tracklink(lead,lead.title)+'</h2><p class="artist">'+E(lead.artist)+'</p><p class="meta">'+E(duration(lead.ms))+' &nbsp; · &nbsp; '+fmt(lead.ct)+' 件の正の履歴 &nbsp; · &nbsp; '+fmt(lead.days)+' 日</p><button data-detail="'+lead.id+'">この曲の根拠を見る →</button></section>':empty('期間内に曲を特定できる履歴がありません。');return hero+metrics([['音楽を聴いた時間',duration(a.ms),extended?'正の ms_played の合計':'正の msPlayed の合計'],['聴取記録',fmt(a.pos)+' 件','再生時間が0より大きい行'],['聴いた曲',fmt(a.ranked.length)+' 曲',extended?'記録曲URIを優先して区別':'曲名＋アーティスト名で区別'],['聴いた日',fmt(a.ndays)+' 日','終了日に正の記録あり']])+'<div class="grid">'+box('よく聴いた曲','合計聴取時間の上位5曲。曲名から明細へ。',rankList(a.ranked.slice(0,5))+'<button class="textbtn" data-nav="ranking">すべての曲を調べる →</button>','TRACK INDEX')+box('数字から見る好み','選択期間の観測値に基づく手がかりです。',facts(a)+'<button class="textbtn" data-nav="taste">アーティスト・ジャンルを見る →</button>','TASTE NOTES')+'</div>'+annual(a)+box('月別の聴取時間','選択した日本時間の日付範囲の合計。最初・最後の月は、月の一部だけの場合があります。',Object.keys(a.months).length>18?'<details><summary>全 '+fmt(Object.keys(a.months).length)+' か月を表示</summary>'+bars(Object.entries(a.months))+'</details>':bars(Object.entries(a.months)),'LISTENING RHYTHM')+behaviorPanel(a)}
const choices=[['ms','合計聴取時間'],['ct','正の履歴件数'],['q30','30秒以上の件数'],['repeat','再聴日数（初日を除く）']];
function ranking(a){
 const q=clean(state.q), set=a.tracks.filter(r=>(state.scope==='library'?r.saved:state.scope==='savedPlayed'?r.saved&&r.ms:state.scope==='repeat'?r.days>1:r.ms>0)&&(!q||clean(r.title+' '+r.artist).includes(q))).sort(compare(state.sort));
 const num=30;state.p=Math.max(0,Math.min(state.p,Math.ceil(set.length/num)-1));const first=state.p*num,rows=set.slice(first,first+num);const buttons=pager('rank',state.p,set.length,num);
 return box('お気に入りを探す','曲名リンクはSpotifyへ。曲IDの一致が確定しないものは検索リンクと明示し、詳細は別ボタンで表示します。「お気に入り度」の合成点は使いません。聴く時間が長い曲、別日にも戻る曲、明示的に保存した曲は異なるためです。','<div class="controls"><label>曲名・アーティスト<input type="search" id="q" value="'+E(state.q)+'" placeholder="キーワードで検索"></label><label>対象<select id="scope">'+[['all','聴取実績のある曲'],['repeat','複数日に聴いた曲'],...(L.libOK?[['savedPlayed','保存済み＋期間内聴取'],['library','保存曲すべて（未聴取も含む）']]:[])].map(([v,t])=>option(v,t,state.scope)).join('')+'</select></label><label>並べ替え（降順）<select id="sort">'+choices.map(([v,t])=>option(v,t,state.sort)).join('')+'</select></label><button data-clear>条件を解除</button></div><p class="note" aria-live="polite">'+fmt(set.length)+' 曲 ／ '+E(choices.find(x=>x[0]===state.sort)[1])+'順。同値は聴取時間・正の件数などで整列します。聴取詳細ボタンで集計の根拠を表示。</p>'+(rows.length?'<div class="tablewrap"><table><thead><tr>'+['順','曲 / アーティスト','聴取時間','正の履歴','30秒以上','再聴日数','保存'].map(t=>'<th>'+t+'</th>').join('')+'</tr></thead><tbody>'+rows.map((r,j)=>'<tr><td class="n">'+(first+j+1)+'</td><td>'+tracklink(r,r.title,'tracklink trackrowlink')+'<br><small>'+E(r.artist)+'</small><br><button class="textbtn" data-detail="'+r.id+'">聴取詳細</button></td><td class="n">'+E(duration(r.ms))+'</td><td class="n">'+fmt(r.ct)+' 件</td><td class="n">'+fmt(r.q30)+' 件</td><td class="n">'+fmt(r.repeat)+' 日</td><td>'+(!L.libOK?'不明':r.saved?'<span class="chip">保存済</span>':'未照合')+'</td></tr>').join('')+'</tbody></table></div>'+buttons:empty('該当する曲がありません。期間・対象・キーワードを変更してください。')),'RANKING EXPLORER')}
function pager(id,p,n,size){return '<div class="pager"><button data-pager="'+E(id)+'" data-step="-1"'+(p===0?' disabled':'')+'>前へ</button><span>'+(n?p+1:0)+' / '+Math.ceil(n/size)+' ページ</span><button data-pager="'+E(id)+'" data-step="1"'+((p+1)*size>=n?' disabled':'')+'>次へ</button></div>'}



function genreReferences(){
 const refs=Array.isArray(D.genreReferences)?D.genreReferences:(D.genreReference?[D.genreReference]:[]);
 return refs.filter(r=>r&&Array.isArray(r.genres)&&r.genres.length===5).slice().sort((a,b)=>(b.year||0)-(a.year||0));
}
function alignedGenreReference(w){
 return genreReferences().find(r=>r.yearConfirmed&&r.alignment==='aligned'&&String(r.year)===String(w.year))||null;
}
function genreRows(w){
 const supplied=alignedGenreReference(w);
 const known=w.genres.filter(([g,source])=>g&&['official','daylist'].includes(source)).length;
 const displayKnown=supplied?w.genres.length:known;
 const notes={
   official:['名称あり','Wrappedの名称そのもの'],
   daylist:['同一IDで照合','Wrappedの概念IDとDaylistの名称が一意に一致'],
   conflict:['名称未確認（表記の競合）','同一IDに複数の名称候補があるため特定しません'],
   id_only:['Spotifyデータに名称なし（IDのみ）','ローカル資料で同一IDの名称を解決できません'],
   missing:['Spotifyデータに名称なし','名称・識別子が未収録'],
   unknown:['Spotifyデータに名称なし（IDのみ）','ローカル資料で同一IDの名称を解決できません']
 };
 const legend='<div class="genre-summary"><span class="chip">名称を確認できた順位 '+fmt(displayKnown)+' / '+fmt(w.genres.length)+'</span>'+
 (supplied?'<span class="chip">既存ログ照合 '+fmt(known)+'</span><span class="chip other">公式画面で補完 '+fmt(w.genres.length-known)+'</span>':'<span class="chip other">名称を確認できない順位 '+fmt(w.genres.length-known)+'</span>')+'</div>';
 const rows=w.genres.map(([g,source,count],i)=>{
   const pair=notes[source]||notes.missing;
   let proof=pair[1]+(source==='daylist'?'（一致 '+fmt(count)+' 件、競合なし）':source==='conflict'?'（対応 '+fmt(count)+' 件、名称の競合あり）':'');
   let name=g||pair[0],badge=g?pair[0]:'';
   if(supplied){
     name=supplied.genres[i];
     if(g){badge='公式画面＋'+pair[0];proof='本人提供の同年公式画面と順位が整合。元ログ名称：'+g+'。'+proof;}
     else{badge='公式画面で補完';proof='本人提供の同年Wrapped公式画面の順位・表示名で確認。元JSONには概念IDのみ。';}
   }
   return '<tr class="'+(g||supplied?'genre-ok':'genre-unknown')+'"><td class="n">'+(i+1)+' 位</td><td><strong>'+E(name)+'</strong>'+(badge?'<br><span class="chip'+(supplied&&!g?' other':'')+'">'+E(badge)+'</span>':'')+'</td><td>'+E(proof)+'</td></tr>';
 }).join('');
 const table=w.genres.length?'<div class="tablewrap"><table class="genre-table"><thead><tr><th scope="col">公式順位</th><th scope="col">ジャンル名／状態</th><th scope="col">名称の根拠</th></tr></thead><tbody>'+rows+'</tbody></table></div>':empty('公式順位の一覧がエクスポートにありません。');
 const explanation=supplied?
 '<div class="genre-explain"><b>公式画面による本人の順位の補完</b><p class="note">ユーザーが'+E(w.year)+'年と確認したSpotify Wrapped画面と同年のログを照合。既存の'+E(supplied.anchorRanks.map(n=>n+'位').join('・'))+'の名称と整合しています。画像自体には概念IDがないため、補完対象の元ログ5件の概念ID配列を固定し、再集計時に一致を検証します。元のJSONは変更せず、画面で確認できた表示名をこの年の本人の順位のみに補完しています。別の利用者や他年の概念ID辞書には使用しません。</p></div>':
 displayKnown<w.genres.length?'<div class="genre-explain"><b>名称が表示されない理由</b><p class="note">Spotifyのエクスポートには名称ではなく内部概念IDだけが入る場合があります。ジャンルの未設定やアプリの集計エラーではありません。推測して名称を付けず、公式順位の位置を保持しています。当時のWrapped画面またはSpotify公式から概念IDに対応する名称の回答が得られれば、出典を明記して補完できます。'+((L.daylistEvidence?.files||[]).length?'':' Daylistログが未提供の場合、名称を照合できる範囲は限られます。')+'</p></div>':'';
 const source='<details><summary>名称照合の根拠</summary><p class="note">Spotify提供の技術ログ定義書 ReadMeFirst_TechnicalLogInformation.pdf（DaylistGeneratedの項目定義。2026年12月版では181–182頁）では、concepts が概念URI、terms が対応するローカライズ語です。同じ記録・同じ項目・同じ配列位置で見つかった、同一概念IDの全候補名が一意な場合のみ採用しています。件数は配列中の対応回数で、聴取回数ではありません。別の時期のDaylistの文言であり、その年のWrapped画面での表示名や翻訳が同一だったことを保証するものではありません。</p></details>';
 return legend+table+explanation+source;
}
function suppliedGenrePanel(){
 return genreReferences().filter(r=>r.alignment!=='aligned').map(r=>{
 const year=Number.isInteger(r.year)?r.year:null;
 const head=year?(r.yearConfirmed?'Wrapped '+year+'｜ユーザー提供画面':year+' Wrapped と整合｜ユーザー提供画面'):'ユーザー提供画面｜年未確認';
 const notice=r.yearConfirmed?'ユーザーにより画面の年を確認済み。':'添付画像自体には年がなく、年は確認待ちです。';
 const conflict=['different_ids','different_length','conflict','unverified'].includes(r.alignment)?' 同年ログとの厳密な整合が確認できないため、画像の順位はログに補完せず別に表示します。':'';
 return '<section class="section genre-ref"><p class="kicker">SUPPLIED RANKING / 画面の実名</p><h2>'+E(head)+'</h2><p class="note">添付された「あなたのトップジャンル」の表示順・名称を転記したものです。Spotifyのエクスポートとは別の資料として取り扱います。</p><div class="genre-summary"><span class="chip">5 / 5 名称あり</span><span class="chip other">'+E(r.yearConfirmed?'年確認済み':'年確認待ち')+'</span></div>'+simpleTable(['順位','画面に表示されたジャンル名'],r.genres.map((name,i)=>[(i+1)+' 位',name]))+'<div class="genre-explain"><b>Wrapped集計との区別</b><p class="note">'+E(notice+conflict)+' 名前のないエクスポート概念IDとこの画像の順位は対応付けていません。本人提供の情報はこの個人版だけに保存しています。</p></div></section>';
 }).join('');
}
function genrePanel(){
 if(!L.wrapped.length)return box('公式ジャンル','年次ファイルがない場合、曲名からジャンルを補完しません。',empty('年次資料なし。'),'ANNUAL EVIDENCE');
 return L.wrapped.map(w=>box('Wrapped '+w.year+'｜公式のジャンル順位','Spotifyの年次データに記録された順位を、そのまま掲載します。名称は元の表記、同一概念IDの一意な照合結果、または同年の公式画面で厳密に確認した本人の表示名です。上の期間フィルターの対象外です。',
 genreRows(w)+'<p class="note">Spotify記録の総ジャンル数：'+(w.total==null?'未提供':fmt(w.total))+'。推薦理由の頻度で公式順位を入れ替えていません。</p>'+
 (w.tempo!=null?evidence('年次の重み付き平均テンポ：約 '+w.tempo.toFixed(1)+' BPM','Wrapped '+w.year+' の weightedMsAvgTempo。個別曲のBPMを示すものではありません。','年次資料'):'')+
 '<details><summary>Wrapped の上位曲と今回のランキングの違い</summary><p class="note">下表はWrappedの配列順と、そこに収録された件数・時間。ローカルのライブラリまたはプレイリストから、一意に曲名を確認できたIDだけ名前を表示します。年次集計と今回の履歴は対象期間・集計規則が異なります。</p>'+simpleTable(['順','曲','名義','収録件数','収録時間'],w.tracks.map(([rank,art,tr,n,ms])=>[rank,tr,art||'—',n==null?'—':fmt(n),duration(ms)]),w.tracks.map(r=>r[5]))+'</details>','ANNUAL EVIDENCE')).join('');
}
function recommendationGenrePanel(){
 const d=L.daylistEvidence||{events:0,reasons:[],files:[]};
 const note='Daylistの推薦理由に使われた実名ラベルです。ジャンルのほかムードや活動名なども混在します。Wrappedの公式順位や実際に聴いた曲のジャンル順位とは異なる参考指標です。';
 return box('Daylistでよく使われる選曲理由（参考）',note,d.events&&d.reasons.length?'<div class="genre-summary"><span class="chip">生成 '+fmt(d.events)+' 件を観測</span></div>'+simpleTable(['参考順','推薦理由（ログの実名ラベル）','出現した生成記録','全生成記録に占める割合'],d.reasons.map(([term,n],i)=>[i+1,term,fmt(n)+' 件',pct(n,d.events)]))+'<p class="note">1生成内の同じラベルは1回。出典：'+E(d.files.join('、'))+'。上位12語。同率は名称順。割合の合計は100%になりません。</p><button class="textbtn" data-nav="recommendations">その他の推薦傾向を調べる →</button>':empty('Daylistの推薦理由を確認できるログはありません。'),'RECOMMENDATION CONTEXT');
}
function taste(a){
 const ar=a.artists.slice(0,12), totalTop=ar.slice(0,5).reduce((n,x)=>n+x.ms,0), rr=a.ranked.filter(r=>r.days>1), rc=rr.reduce((n,r)=>n+r.ms,0);
 const wd=['日','月','火','水','木','金','土'],hours=[0,4,8,12,16,20].map(i=>[String(i).padStart(2,'0')+'～'+String(i+3).padStart(2,'0')+'時',a.hours.slice(i,i+4).reduce((s,x)=>s+x,0)]);
 const habits=metrics([['聴いたアーティスト',fmt(a.artists.length)+' 組','曲・名義が判明した正の履歴'],['上位5組の時間比率',pct(totalTop,a.ms),'分母：全正の音楽聴取時間'],['再訪した曲の時間比率',pct(rc,a.ms),'期間内に複数日聴いた曲']])+box('よく聴いたアーティスト','名義は履歴の表記どおり。共同名義や別名義は、推測で同一人物にまとめません。',bars(ar.map(x=>[x.artist,x.ms])),'ARTIST LANDSCAPE')+'<div class="grid">'+box('時間帯ごとの聴取量','終了時刻を日本時間（JST）に換算した4時間帯別。標準endTimeはSpotify公式仕様のUTC、長期tsは時差付きの日時を使用。',bars(hours),'HOUR OF DAY')+box('曜日別の聴取量','正の再生時間を終了日の曜日に集計。曜日の出現回数で割った平均値ではありません。',bars(wd.map((v,i)=>[v+'曜日',a.wd[i]])),'WEEKLY RHYTHM')+'</div>';
 return suppliedGenrePanel()+genrePanel()+recommendationGenrePanel()+(L.files.length?habits+behaviorPanel(a):empty('音楽の聴取履歴が未提供または読取不能のため、聴取実績は集計していません。0時間という意味ではありません。'));
}
function feature(id){
 const z=D[id], sections=z.sections||[], active=Math.min(state.activeSections[id]||0,Math.max(0,sections.length-1)), s=sections[active], key=id+':'+active;
 const ncols=s?.columns?.length||0;const query=state.sec[key+'q']||'', src=s?.rows||[],indexed=src.map((r,i)=>({r,i})).filter(x=>!query||clean(x.r.join(' ')).includes(clean(query))),rows=indexed.map(x=>x.r), size=25, p=Math.min(state.sec[key]||0,Math.max(0,Math.ceil(rows.length/size)-1));state.sec[key]=p;
 const selector='<div class="controls"><label>調べたい項目<select id="sectionChoice">'+sections.map((x,i)=>option(String(i),x.title||('項目 '+(i+1)),String(active))).join('')+'</select></label><label>表内検索<input id="fq" type="search" value="'+E(query)+'" placeholder="この表を絞り込む"></label></div>';
 return metrics((z.cards||[]).map(c=>[c.label,c.value,c.detail]))+(s?box('記録を読み解く',id==='technical'?'数値の単位・分母・対象期間は各表の注記を確認してください。セクションごとに対象イベントが異なります。':'推薦の生成だけで再生したとは判断できません。選んだ表ごとの定義・照合条件を確認してください。',selector+'<div class="section-top"><h3>'+E(s.title)+'</h3><span class="chip">'+fmt(rows.length)+' 行</span></div><p class="note">'+E(s.note||'')+'</p>'+simpleTable(s.columns||[],rows.slice(p*size,(p+1)*size),s.trackLinks?indexed.slice(p*size,(p+1)*size).map(x=>s.trackLinks[x.i]):null)+pager(key,p,rows.length,size),id==='technical'?'TECHNICAL OBSERVATIONS':'RECOMMENDATION OBSERVATIONS'):empty('読み取れる資料がありません。'))+warn(z.warnings)
}
function guide(){const q=L.quality, w=L.warnings;return sourceInfo('guide')+box('使ったデータ','元データは変更しません。以下は音楽履歴として集計した分割ファイルと、読み取った入力行数です。',simpleTable(['出典','入力行数'],L.files.map(([n,c])=>[n,fmt(c)]))+metrics([['入力した履歴行',fmt(q.raw)+' 件',extended?'長期Audioファイルの入力行。音楽以外・不明を別項目で区別':'通常音楽ファイルの入力行'],...(extended?[['音楽以外',fmt(q.nonMusic)+' 件','ポッドキャスト・オーディオブック等、音楽としては未集計'],['分類できない行',fmt(q.unclassified)+' 件','曲・音楽の証拠が不足。推定で加算しません'],['同一分割の除外',fmt(q.duplicateFiles)+' ファイル','分割ファイルの完全な重複だけ。正当な繰り返しは保持'],['期間が重なる別内容の分割',fmt(S.extended?.overlappingFiles)+' ファイル','重複再生と断定できないため行は保持']]:[]),['再生時間ゼロ',fmt(q.zero)+' 件','正の履歴・順位の対象外'],['日時・時間等が不正',fmt(q.invalid)+' 件','マイナス・欠測などを除外'],['特定できない正の履歴',fmt(q.unknown)+' 件','総量に含むが曲順位には入れない']])+warn(w),'SOURCE LEDGER')+
 box('指標の読み方','',[
 ['正の履歴件数','msPlayed（通常）または ms_played（長期）が正の音楽行数。完走回数やSpotify公式のストリーム数ではありません。30秒以上は別集計。スキップは長期の観測済みフラグのみ使用し、曲の長さや未記録値は推測しません。'],
 ['聴取時間・再聴日数','記録の再生時間を合計し、終了日時を日本時間（JST）に換算して日付で分類。1日内の繰り返しは件数に、異なる日への再訪は「聴取日数−1」に反映されます。同時刻・同名の行は別イベントの可能性があり、機械的に削除しません。'],
 ['保存・プレイリスト','YourLibraryの現時点のスナップショットとPlaylistファイル。長期は同一曲URIの一致を優先し、同名でも異なるIDは混ぜません。IDなし同士だけは名前・名義で別枠照合します。通常は曲名とアーティスト名の厳密一致のみで、異版を区別できない場合があります。過去の保存日時は判定していません。'],
 ['ジャンル・テンポ・キー','公式Wrappedにある年次順位と平均テンポのみ。ジャンル名称は確認できたものだけ。使用した資料では個別曲のBPM、キー、音響特性の一覧も、ジャンル別の全曲再生時間も確認できないので推定しません。'],
 ['履歴の出典と期間','長期音声履歴がある場合は長期だけを主要集計に使い、通常履歴は重複加算しません。完全に長期観測範囲外の通常履歴も別資料です。動画・ポッドキャスト・オーディオブックと分類不能の行は音楽として足しません。異なる集計対象・期間を混同しません。'],
  ['推薦と技術ログ','Daylist生成、DJ提供、ファイル選択等は、音楽履歴の再生回数に足しません。推薦と実績の対応が見つかっても、推薦が再生の原因とは限りません。技術ログは観測対象・時刻・取得期間が異なり、実際の品質を保証しません。'],
 ['プライバシーと更新','ブラウザーに読み込むのはローカル集計版のみ。外部API・音源・トラッカー・アカウント連携なし。Spotifyへのリンクは利用者が明示的にクリックしたときだけ外部ページを開きます。曲IDが分からない場合は曲名と名義を検索サービスへ送ります。HTMLには個人の曲名・集計値が入るので共有しないでください。新しいZIPを分析するときは起動EXEのプロファイル管理画面で別のプロファイルを作成します。']
 ].map(([t,n])=>'<details><summary>'+E(t)+'</summary><p class="note">'+E(n)+'</p></details>').join(''),'METHODOLOGY')+
 box('収録範囲と更新','全体のカバレッジは音楽履歴の有効な終了日時から算出。推薦と技術は各表に個別の出典があります。',simpleTable(['項目','内容'],[['主要音楽履歴の観測期間（日本時間）',minDay?minDay+' ～ '+maxDay:'未確認'],['保存ライブラリ',L.libOK?fmt(L.savedRows)+' 入力行 ／ '+fmt(L.saved)+(extended?' 保存曲':' 曲名・名義組'):'未収録／読取不能'],['生成日時（端末時刻）',D.built]]),'COVERAGE')}
function paint(){const a=agg,p=state.page;let b='';if(['home','taste','ranking'].includes(p)&&(a.reversed||(!state.start||!state.end)&&minDay))b=empty('開始日と終了日を両方指定し、開始日を終了日以前にしてください。');else b=p==='home'?home(a):p==='ranking'?ranking(a):p==='taste'?taste(a):p==='guide'?guide():feature(p);if(!L.files.length&&p==='home')b=empty('音楽の聴取履歴が未提供・読取不能です。0時間という意味ではありません。提供されたレコメンド・技術ログや年次資料を確認できます。');body.innerHTML=(['home','ranking','taste'].includes(p)?sourceInfo(p)+warn(L.warnings):'')+b;}
function showDetail(id,opener){const r=agg.ids.get(id);if(!r)return;const totalSec=Math.floor(r.ms/1000);const exact=Math.floor(totalSec/3600)+' 時間 '+Math.floor(totalSec%3600/60)+' 分 '+(totalSec%60)+' 秒';const labels=[['聴取時間（秒未満切り捨て）',exact],['対象期間',(state.start||'—')+' ～ '+(state.end||'—')],['最初／最後の記録（選択期間内）',r.fs?r.fs+' ／ '+r.ls:'該当なし'],['聴取日数／再聴日数',fmt(r.days)+' 日 ／ '+fmt(r.repeat)+' 日'],['30秒以上の正の履歴',fmt(r.q30)+' 件'],['現在の保存リストとの照合',L.libOK?(r.saved?'保存済として一致':'一致なし'):'未収録・読取不能'],['収録プレイリストとの一致',fmt(r.lists)+(extended?' リスト（曲URIを優先。IDなし同士は名前と名義）':' リスト（名前と名義の一致）')],['曲IDの根拠',r.idSource==='extended'?'長期履歴の曲URI（記録のID）':r.trackId?'ライブラリ・プレイリストの照合':'曲ID未確認（検索）']]; $('#detailBody').innerHTML='<p class="kicker">TRACK EVIDENCE</p><h2 id="dialogTitle">'+E(r.title)+'</h2><p class="sub">'+E(r.artist)+'</p><p style="margin:8px 0">'+tracklink(r,r.trackId?'曲ページを開く':'Spotifyで検索')+'</p>'+metrics([['聴取時間',duration(r.ms),'正の履歴の合計'],['正の履歴',fmt(r.ct)+' 件','完走回数ではありません']])+simpleTable(['根拠','観測内容'],labels)+'<h3 style="margin:14px 0 6px">月ごとの時間</h3>'+bars(Object.entries(r.mm))+'<p class="note">'+E(extended?'出典：長期 Streaming_History_Audio_*、YourLibrary、Playlist*。記録の曲URIがある場合、同名でも異なるIDは別曲として扱います。ID不明は別枠で検索します。':'出典：StreamingHistory_music_*、YourLibrary、Playlist*。履歴に曲IDはなく、同名・同名義の別録音を区別できない場合があります。')+'</p>';detail.showModal();$('#closeDialog').focus()}
document.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;if(b.dataset.page||b.dataset.nav){navigate(b.dataset.page||b.dataset.nav);return}if(b.id==='closeDialog'){detail.close();return}if(b.dataset.detail!==undefined){showDetail(Number(b.dataset.detail),b);return}if(b.dataset.clear!==undefined){Object.assign(state,{q:'',sort:'ms',scope:'all',p:0});paint();return}if(b.dataset.pager){const step=Number(b.dataset.step),k=b.dataset.pager;if(k==='rank')state.p+=step;else state.sec[k]+=step;paint();body.querySelector('[data-pager="'+CSS.escape(k)+'"]:not([disabled])')?.focus();return}});
detail.addEventListener('click',e=>{if(e.target!==detail)return;const r=detail.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)detail.close()});
document.addEventListener('change',e=>{const t=e.target,v=t.value;if(t.id==='period'){state.period=v;if(v==='all'){state.start=minDay;state.end=maxDay}else if(v==='custom'){setHead();$('#from').focus();return}else if(v.startsWith('year:')&&years.includes(v.slice(5))){const y=v.slice(5);state.start=[y+'-01-01',minDay].sort().at(-1);state.end=[y+'-12-31',maxDay].sort()[0]}else if(maxDay){const d=new Date(maxDay+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-Number(v)+1);state.start=[d.toISOString().slice(0,10),minDay].sort().at(-1);state.end=maxDay}update()}else if(t.id==='from'||t.id==='to'){state.period='custom';state[t.id==='from'?'start':'end']=v;update()}else if(t.id==='sort'||t.id==='scope'){state[t.id]=v;state.p=0;paint();$('#'+t.id)?.focus()}else if(t.id==='sectionChoice'){state.activeSections[state.page]=Number(v);paint();$('#sectionChoice').focus()}});
function searchInput(t){const id=t.id, pos=t.selectionStart;if(id==='q'){state.q=t.value;state.p=0}else if(id==='fq'){const k=state.page+':'+(state.activeSections[state.page]||0);state.sec[k+'q']=t.value;state.sec[k]=0}else return;paint();const n=$('#'+id);n.focus();try{n.setSelectionRange(pos,pos)}catch{}}
document.addEventListener('input',e=>{if(!e.isComposing)searchInput(e.target)});document.addEventListener('compositionend',e=>{if(e.target.id==='q'||e.target.id==='fq')searchInput(e.target)});
setHead();paint();

