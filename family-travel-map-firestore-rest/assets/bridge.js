// 僅封裝瀏覽器專屬 API：Google Maps、GPS、Firebase 唯讀登入與匯入。
window.travel = (() => {
  let authFailed=false, map, Marker, markers=[], dot, config, queue=[], sdk, auth, db, info, mode='roadmap';
  const send=(type,data={})=>queue.push({type,...data});
  const drain=()=>queue.splice(0);
  const loadMaps=key=>new Promise((resolve,reject)=>{
    if(window.google?.maps?.importLibrary){resolve();return;}
    window.travelMapsReady=resolve;
    window.gm_authFailure=()=>{authFailed=true;send('map_error',{message:'Google Maps 授權失敗。請使用 Chrome 開啟 http://localhost:8788，並在 Console 查看 Google Maps API error 的完整代碼。目前網址：'+location.origin});reject(new Error('Google Maps authorization failed'));};
    const s=document.createElement('script'); s.src='https://maps.googleapis.com/maps/api/js?key='+encodeURIComponent(key)+'&v=weekly&language=zh-TW&region=TW&loading=async&callback=travelMapsReady'; s.referrerPolicy='strict-origin-when-cross-origin'; s.onerror=()=>reject(new Error('無法下載 Google Maps SDK，請檢查網路或瀏覽器阻擋設定'));document.head.append(s);
  });
  async function init(c){config=c; await loadMaps(c.key); await build(c.combo);}
  async function build(combo){
    if(authFailed)throw new Error('Google Maps 尚未授權');
    const {Map,InfoWindow}=await google.maps.importLibrary('maps');
    ({AdvancedMarkerElement:Marker}=await google.maps.importLibrary('marker'));
    const center=map?.getCenter()?.toJSON()||{lat:23.5,lng:121},zoom=map?.getZoom()??5;
    markers.forEach(m=>m.map=null);markers=[];if(dot)dot.map=null;
    map=new Map(document.getElementById('travel-map'),{center,zoom,mapId:config.ids[combo],mapTypeId:mode,mapTypeControl:false,clickableIcons:false,streetViewControl:true,fullscreenControl:true});
    info=new InfoWindow();map.addListener('click',e=>send('map_click',e.latLng.toJSON()));
    if(lastPos)showDot(lastPos);
  }
  let lastPos;
  function showDot(p){if(dot)dot.map=null;const el=document.createElement('div');el.style.cssText='width:16px;height:16px;border-radius:50%;background:#4D9DE0;border:3px solid white;box-shadow:0 0 0 5px #4D9DE044';dot=new Marker({map,position:p,content:el});}
  function locate(zoom=14){
    const fail=message=>send('error',{message});
    if(authFailed||!map){fail('請先完成 Google Maps 授權，再使用定位。');return;}
    if(!window.isSecureContext||!navigator.geolocation){fail('定位需要安全網頁及瀏覽器支援，請使用 Chrome 開啟 localhost。');return;}
    navigator.geolocation.getCurrentPosition(p=>{
      if(authFailed||!map)return;
      lastPos={lat:p.coords.latitude,lng:p.coords.longitude};map.panTo(lastPos);map.setZoom(zoom);showDot(lastPos);
    },e=>fail(({1:'定位權限被拒絕：請在 Chrome 網站設定及 macOS 定位服務允許 Chrome。',2:'目前無法取得位置：請確認 Wi-Fi 與 macOS 定位服務已開啟。',3:'定位逾時：請稍後再按定位按鈕。'})[e.code]||'定位失敗，保留目前地圖視野。'),{enableHighAccuracy:false,timeout:20000,maximumAge:60000});
  }
  function setType(t){mode=t;map?.setMapTypeId(t);}
  function render(rows,colors){if(!map)return; markers.forEach(m=>m.map=null);markers=[];for(const p of rows){if(!Number.isFinite(p.lat)||!Number.isFinite(p.lng))continue;const el=document.createElement('div');const photo=p.status==='visited'&&p.photos?.[0]?.url;el.style.cssText=`width:${photo?44:20}px;height:${photo?44:20}px;border:3px solid white;border-radius:50%;overflow:hidden;box-shadow:0 2px 6px #3336;background:${colors[p.status]||'#aaa'};transform:translateY(50%)`;if(photo){const im=document.createElement('img');im.src=photo;im.style.cssText='width:100%;height:100%;object-fit:cover';el.append(im);}const marker=new Marker({map,position:{lat:p.lat,lng:p.lng},content:el,title:p.name,gmpClickable:true});marker.addListener('click',()=>send('marker',{id:p.id}));markers.push(marker);}}
  function focus(p){map?.panTo({lat:p.lat,lng:p.lng});map?.setZoom(12);}
  async function importLogin(){
    try{if(!auth){const base='https://www.gstatic.com/firebasejs/10.7.1/';const a=await import(base+'firebase-app.js');sdk=await import(base+'firebase-auth.js');const f=await import(base+'firebase-firestore.js');const app=a.initializeApp(config.firebase,'travel-readonly');auth=sdk.getAuth(app);db=f.getFirestore(app);window.travelFirestore=f;}
    // Popup may require browser permission. Firestore rules enforce family whitelist.
    const result=await sdk.signInWithPopup(auth,new sdk.GoogleAuthProvider());const f=window.travelFirestore;const snap=await f.getDocs(f.collection(db,'places'));const rows=snap.docs.map(d=>{const p=d.data();for(const k of ['createdAt','updatedAt'])if(p[k]?.toDate)p[k]=p[k].toDate().toISOString();return {...p,id:d.id};});send('import',{rows,email:result.user.email});
    }catch(e){send('error',{message:'匯入失敗：'+e.message});}finally{if(auth)await sdk.signOut(auth).catch(()=>{});}
  }
  let cloudAuth, cloudSdk;
  async function cloudLogin(firebase){
    try {
      if(!cloudAuth){const base='https://www.gstatic.com/firebasejs/10.7.1/';const a=await import(base+'firebase-app.js');cloudSdk=await import(base+'firebase-auth.js');cloudAuth=cloudSdk.getAuth(a.initializeApp(firebase,'travel-cloud'));await cloudSdk.setPersistence(cloudAuth,cloudSdk.inMemoryPersistence);}
      await cloudSdk.signInWithPopup(cloudAuth,new cloudSdk.GoogleAuthProvider());send('cloud_login');
    }catch(e){send('error',{message:'雲端登入失敗：'+e.message});}
  }
  async function cloudIdentity(){const u=cloudAuth?.currentUser;if(!u)throw new Error('請登入');return {token:await u.getIdToken(),uid:u.uid,email:u.email};}
  async function cloudLogout(){if(cloudAuth)await cloudSdk.signOut(cloudAuth);}
  return {init,build,render,focus,locate,setType,drain,importLogin,cloudLogin,cloudIdentity,cloudLogout};
})();
