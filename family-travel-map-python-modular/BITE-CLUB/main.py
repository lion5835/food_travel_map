"""家庭旅行地圖：NiceGUI Python 介面，Google Maps 瀏覽器橋接。"""
import json, asyncio, re, os
from pathlib import Path
from datetime import date
from nicegui import ui, app, run
from fastapi import Request
from map_view import MapView
import auth, theme, cloud_media
from dotenv import load_dotenv
from config import MAP_KEY, MAP_IDS, FIREBASE, PRESETS, LAYERS, STATUS, COLORS
from database import Store
from firestore_rest import Firestore
from media import MEDIA, photo, video, MAX_PHOTO, MAX_VIDEO
import food_app
BASE=Path(__file__).resolve().parent
load_dotenv(BASE/'.env')
auth.register(app)
store=Store()
app.add_static_files('/travel-assets', BASE/'assets')
app.add_static_files('/local-media', MEDIA)

@ui.page('/')
async def page(request: Request):
    sid=request.cookies.get(auth.COOKIE)
    login_mode=auth.consume_mode(sid)
    ui.add_head_html('<meta name="referrer" content="strict-origin-when-cross-origin"><script src="/travel-assets/bridge.js?v=4"></script>')
    theme.apply()
    map_view=MapView()
    state={'preset':'回憶','combos':dict(PRESETS),'ready':False,'edit':None,'photos':[],'videos':[],'busy':0,'generation':0,'cloud':False,'rows':[],'refreshing':False,'writing':False,'epoch':0}
    filters={k:True for k in STATUS}
    async def on_preset(e): await change_preset(e.value)
    def layer_handler(i):
        async def handler(e): await change_layer(i,e.value)
        return handler
    async def on_save(): await save()
    async def on_delete(): await delete()
    async def on_leave(): await leave_cloud()
    async def on_refresh(): await refresh_cloud()
    with ui.header().classes('items-center justify-between bg-white text-gray-900 shadow-sm'):
        ui.label('🌏 家庭旅行地圖').classes('text-xl font-bold')
        with ui.row().classes('items-center gap-2'):
            mode_label=ui.label('本機獨立版').classes('text-xs text-green-700')
            cloud_btn=ui.button('雲端共享模式',on_click=lambda: cloud_dialog.open()).props('outline dense no-caps')
            local_btn=ui.button('返回本機',on_click=on_leave).props('outline dense no-caps')
            local_btn.set_visibility(False)
            refresh_btn=ui.button('更新雲端資料',on_click=on_refresh).props('outline dense no-caps')
            refresh_btn.set_visibility(False)
            import_btn=ui.button('Google 登入／匯入副本',on_click=lambda: import_dialog.open()).props('outline dense no-caps')
    with ui.dialog() as cloud_dialog, ui.card().classes('w-96'):
        ui.label('切換至正式雲端資料庫').classes('text-lg font-bold')
        ui.label('登入後將直接讀寫原站 places 集合。新增、修改、刪除會影響所有成員與原站。開發測試請使用本機模式。')
        ui.button('了解，登入雲端',on_click=lambda: ui.navigate.to('/oauth/start/cloud'))
        ui.button('取消',on_click=cloud_dialog.close).props('flat')
    with ui.dialog() as import_dialog, ui.card().classes('w-96'):
        ui.label('從原站匯入唯讀副本').classes('text-lg font-bold')
        ui.label('登入原本的 Google 帳號，只讀取景點並複製到本機。照片與影片沿用原網址；不會更新、刪除或同步回正式站。')
        ui.button('確認登入並匯入',on_click=lambda: ui.navigate.to('/oauth/start/import'))
        ui.button('取消',on_click=import_dialog.close).props('flat')
    with ui.element('div').classes('travel-layout'):
        with ui.column().classes('travel-sidebar gap-2'):
            with ui.row().classes('gap-1 items-center'):
                checks={k:ui.checkbox(v,value=True,on_change=lambda e,k=k: change_filter(k,e.value)).props('dense') for k,v in STATUS.items()}
                all_btn=ui.button('全部隱藏',on_click=lambda: toggle_all()).props('flat dense')
            ui.label('點地圖任一處即可新增地點').classes('text-xs text-gray-500')
            map_notice=ui.label('地圖載入中…').classes('text-xs text-amber-800 whitespace-pre-wrap')
            ui.separator()
            listing=ui.column().classes('w-full gap-1')
        with ui.element('div').classes('travel-main'):
            ui.element('div').props('id=travel-map').style('position:absolute;inset:0')
            with ui.element('div').classes('map-tools'):
                ui.select({'roadmap':'地圖','satellite':'衛星檢視'},value='roadmap',on_change=lambda e: map_view.set_type(e.value)).props('dense outlined options-dense').classes('w-32')
                with ui.row().classes('items-center gap-1'):
                    preset=ui.select(list(PRESETS),value='回憶',on_change=on_preset).props('dense outlined').classes('w-24')
                    with ui.button('圖層',icon='layers').props('flat dense'):
                        with ui.menu():
                            layer_checks=[ui.checkbox(label,value=False,on_change=layer_handler(i)) for i,label in enumerate(LAYERS)]
                    ui.button(icon='my_location',on_click=lambda:map_view.locate(16)).props('flat dense round').tooltip('定位')
    with ui.dialog() as detail, ui.card().classes('w-full max-w-md'):
        detail_body=ui.column().classes('w-full')
    with ui.dialog() as editor, ui.card().classes('w-full max-w-md').style('max-height:90vh;overflow-y:auto'):
        title=ui.label('新增地點').classes('text-lg font-bold')
        name=ui.input('名稱').classes('w-full')
        status=ui.select(STATUS,value='wishlist',label='狀態').classes('w-full')
        when=ui.input('日期').props('type=date').classes('w-full')
        rating=ui.select({0:'未評分',**{i:'⭐'*i for i in range(1,6)}},value=0,label='評分').classes('w-full')
        notes=ui.textarea('筆記').classes('w-full')
        preview=ui.column().classes('w-full')
        photo_upload=ui.upload(label='照片（自動壓縮）',multiple=True,auto_upload=True,max_file_size=MAX_PHOTO).props('accept=image/*').classes('w-full')
        video_upload=ui.upload(label='影片（每支最多 200 MB）',multiple=True,auto_upload=True,max_file_size=MAX_VIDEO).props('accept=video/*').classes('w-full')
        youtube=ui.input('YouTube 影片連結').classes('w-full')
        with ui.row():
            save_btn=ui.button('儲存',on_click=on_save)
            delete_btn=ui.button('刪除',color='negative',on_click=lambda: confirm_delete.open())
            ui.button('取消',on_click=editor.close).props('flat')
    with ui.dialog() as confirm_delete, ui.card():
        delete_notice=ui.label('確定刪除本機景點？原站資料不受影響。')
        ui.button('確認刪除',color='negative',on_click=on_delete)
        ui.button('取消',on_click=confirm_delete.close).props('flat')

    def rows_all(): return state['rows'] if state['cloud'] else store.all()
    async def cloud_client():
        identity=await run.io_bound(auth.identity,sid)
        return Firestore(FIREBASE['projectId'],identity['token']),identity
    async def refresh_cloud(quiet=False):
        if not state['cloud'] or state['refreshing'] or state['writing']: return
        epoch=state['epoch'];state['refreshing']=True
        try:
            api,_=await cloud_client();rows=await run.io_bound(api.all)
            if state['cloud'] and epoch==state['epoch'] and rows!=state['rows']:
                state['rows']=rows;render()
        except Exception as ex:
            if not quiet: ui.notify(str(ex),type='negative')
            if state['cloud'] and epoch==state['epoch']: mode_label.set_text('雲端連線異常（資料可能不是最新）')
        else:
            if state['cloud'] and epoch==state['epoch']: mode_label.set_text('雲端共享模式｜正式資料')
        finally: state['refreshing']=False
    async def leave_cloud():
        if state['writing'] or state['busy']: return
        state['epoch']+=1;state['cloud']=False;state['rows']=[];editor.close();detail.close();confirm_delete.close()
        mode_label.set_text('本機獨立版');cloud_btn.set_visibility(True);local_btn.set_visibility(False);refresh_btn.set_visibility(False);render()
        try: auth.logout(sid)
        except Exception: pass
    async def enter_cloud():
        if state['writing'] or state['cloud'] or state['busy']: return
        try:
            api,identity=await cloud_client();rows=await run.io_bound(api.all)
            editor.close();detail.close();confirm_delete.close();state['epoch']+=1;state['cloud']=True;state['rows']=rows
            mode_label.set_text('雲端共享模式｜正式資料');cloud_btn.set_visibility(False);local_btn.set_visibility(True);refresh_btn.set_visibility(True);render();ui.notify('已連接雲端：'+identity['email'])
        except Exception as ex:
            ui.notify(str(ex),type='negative')
            try: auth.logout(sid)
            except Exception: pass
    def visible(): return sorted((p for p in rows_all() if filters.get(p.get('status'))),key=lambda p:p.get('name',''))
    def render():
        rows=visible(); listing.clear()
        with listing:
            if not rows: ui.label('尚無地點，點地圖新增。').classes('text-gray-500 text-sm')
            for p in rows:
                with ui.row().classes('w-full items-center cursor-pointer hover:bg-gray-100 p-2 rounded').on('click',lambda e,p=p: show_detail(p)):
                    ui.element('span').style(f'background:{COLORS[p["status"]]};width:10px;height:10px;border-radius:50%')
                    with ui.column().classes('gap-0'):
                        ui.label(p['name']).classes('font-medium')
                        ui.label(p.get('visitedDate') or '').classes('text-xs text-gray-500')
        all_btn.set_text('全部隱藏' if any(filters.values()) else '全部顯示')
        for k,c in checks.items(): c.set_text(f'{STATUS[k]} ({sum(p.get("status")==k for p in rows_all())})')
        if state['ready']: map_view.render(rows,COLORS)
    def change_filter(k,v): filters[k]=v;render()
    def toggle_all():
        target=not any(filters.values())
        for k,c in checks.items(): filters[k]=target;c.set_value(target)
        render()
    async def apply_combo():
        if state['ready']:
            try: await map_view.build(state['combos'][state['preset']]);render()
            except Exception as e: ui.notify(str(e),type='negative')
    async def change_preset(v):
        state['preset']=v
        for i,c in enumerate(layer_checks): c.set_value(state['combos'][v][i]=='1')
        await apply_combo()
        # 定位僅在使用者點擊定位按鈕時啟動。
    async def change_layer(i,v):
        key=state['preset']; combo=state['combos'][key]; new=combo[:i]+str(int(v))+combo[i+1:]
        if new!=combo: state['combos'][key]=new;await apply_combo()
    def show_detail(p):
        if state['ready']: map_view.focus(p)
        detail_body.clear()
        with detail_body:
            ui.label(p['name']).classes('text-xl font-bold')
            ui.label(STATUS.get(p.get('status'),''))
            ui.label(p.get('visitedDate') or '')
            ui.label('⭐'*int(p.get('rating') or 0))
            ui.label(p.get('notes') or '').classes('whitespace-pre-wrap')
            with ui.row().classes('flex-wrap'):
                for ph in p.get('photos',[]):
                    url=ph.get('url',''); ui.image(url).classes('w-24 h-24').on('click',lambda e,url=url: ui.navigate.to(url,new_tab=True))
            for v in p.get('videos',[]): ui.video(v['url']).classes('w-full')
            match=re.search(r'(?:youtu\.be/|youtube\.com/(?:watch\?v=|embed/|shorts/|live/))([\w-]{11})',p.get('videoUrl') or '')
            if match: ui.html(f'<iframe width="100%" height="200" src="https://www.youtube.com/embed/{match[1]}" allowfullscreen></iframe>',sanitize=False)
            if p.get('createdByEmail'): ui.label('由 '+p['createdByEmail']+' 建立').classes('text-xs text-gray-500')
            ui.button('編輯',on_click=lambda:(detail.close(),open_editor(p)))
            ui.button('關閉',on_click=detail.close).props('flat')
        detail.open()
    def open_editor(p):
        if state['writing'] or state['busy']: return
        state['generation']+=1;state['edit']=dict(p);state['edit_cloud']=state['cloud'];
        photo_upload.set_visibility(True);video_upload.set_visibility(True);delete_notice.set_text('確定刪除正式雲端景點？所有成員都會受到影響。媒體檔案本身不會刪除。' if state['cloud'] else '確定刪除本機景點？原站資料不受影響。');
        state['photos']=list(p.get('photos',[]));state['videos']=list(p.get('videos',[]))
        title.set_text('編輯地點' if p.get('id') else '新增地點');name.set_value(p.get('name',''));status.set_value(p.get('status','wishlist'));when.set_value(p.get('visitedDate') or '');rating.set_value(p.get('rating') or 0);notes.set_value(p.get('notes') or '');youtube.set_value(p.get('videoUrl') or '');delete_btn.set_visibility(bool(p.get('id')));photo_upload.reset();video_upload.reset();render_preview();editor.open()
    def render_preview():
        preview.clear()
        with preview:
            for key in ('photos','videos'):
                for item in list(state[key]):
                    with ui.row().classes('items-center'):
                        if key=='photos': ui.image(item['url']).classes('w-16 h-16')
                        else: ui.label(item.get('name','影片'))
                        ui.button(icon='close',on_click=lambda key=key,item=item:(state[key].remove(item),render_preview())).props('flat round dense')
    async def upload(e,key):
        if state['writing'] or state.get('edit_cloud')!=state['cloud']: return
        generation=state['generation'];state['busy']+=1;save_btn.disable()
        try:
            data=await e.file.read(); item=await run.io_bound(photo,data) if key=='photos' else await run.io_bound(video,data,e.file.name)
            if generation==state['generation']: state[key].append(item);render_preview()
        except Exception as ex: ui.notify(str(ex),type='negative')
        finally:
            state['busy']-=1
            if not state['busy']: save_btn.enable()
    async def upload_photo(e): await upload(e,'photos')
    async def upload_video(e): await upload(e,'videos')
    photo_upload.on_upload(upload_photo);video_upload.on_upload(upload_video)
    async def save():
        if state['refreshing']:
            ui.notify('正在更新雲端資料，請再按一次儲存');return
        if state['busy'] or state['writing'] or state.get('edit_cloud')!=state['cloud']: return
        state['writing']=True;save_btn.disable();local_btn.disable();cloud_btn.disable();import_btn.disable()
        try:
            p=dict(state['edit']);p.update(name=(name.value or '').strip(),status=status.value,visitedDate=when.value or None,rating=rating.value or None,notes=notes.value or None,videoUrl=youtube.value or None,photos=state['photos'],videos=state['videos'])
            if state['cloud']:
                api,identity=await cloud_client()
                # 驗證基本欄位後才上傳，避免無效表單產生孤兒檔。
                if not p['name'] or p['status'] not in STATUS: raise ValueError('名稱或狀態無效')
                for key,kind in (('photos','photo'),('videos','video')):
                    for i,item in enumerate(p[key]):
                        if item.get('url','').startswith('/local-media/'):
                            identity=await run.io_bound(auth.identity,sid)
                            p[key][i]=await run.io_bound(cloud_media.upload,item,kind,identity['token'])
                api,identity=await cloud_client()
                await run.io_bound(api.save,p,identity)
            else: store.save(p,p.get('id'))
            editor.close();ui.notify('已儲存到雲端' if state['cloud'] else '已儲存到本機')
        except Exception as e: ui.notify(str(e),type='negative')
        finally: state['writing']=False;save_btn.enable();local_btn.enable();cloud_btn.enable();import_btn.enable()
        if state['cloud']: await refresh_cloud()
        else: render()
    async def delete():
        if state['refreshing']:
            ui.notify('正在更新雲端資料，請再按一次確認');return
        if state['writing'] or state['busy'] or state.get('edit_cloud')!=state['cloud']: return
        state['writing']=True;local_btn.disable();cloud_btn.disable();import_btn.disable()
        try:
            if state['edit'].get('id'):
                if state['cloud']:
                    api,_=await cloud_client();await run.io_bound(api.delete,state['edit'])
                else: store.delete(state['edit']['id'])
            confirm_delete.close();editor.close();ui.notify('已刪除雲端景點' if state['cloud'] else '已刪除本機景點')
        except Exception as e: ui.notify(str(e),type='negative')
        finally: state['writing']=False;local_btn.enable();cloud_btn.enable();import_btn.enable()
        if state['cloud']: await refresh_cloud()
        else: render()
    async def poll():
        try: events=await map_view.drain()
        except Exception: return
        for event in events or []:
            kind=event.get('type')
            if kind=='map_click': open_editor({'lat':event['lat'],'lng':event['lng']})
            elif kind=='marker':
                p=next((p for p in rows_all() if p['id']==event['id']),None)
                if p: show_detail(p)
            elif kind=='map_error':
                state['ready']=False;map_notice.set_text(event['message']);map_notice.set_visibility(True)
            elif kind=='error': ui.notify(event['message'],type='warning')
    render()
    await ui.context.client.connected()
    try:
        await map_view.init();state['ready']=True;render();map_notice.set_visibility(False)
    except Exception as e:
        state['ready']=False;map_notice.set_text('地圖初始化失敗。請查看 Chrome Console，確認金鑰、網域及網路設定。');map_notice.set_visibility(True)
    if login_mode=='cloud': await enter_cloud()
    elif login_mode=='import':
        try:
            api,_=await cloud_client(); rows=await run.io_bound(api.all)
            n=await run.io_bound(store.import_copies,rows);render();ui.notify(f'已匯入 {n} 筆本機副本')
        except Exception as e: ui.notify(str(e),type='negative')
        finally: auth.logout(sid)
    ui.timer(.6,poll)
    async def auto_refresh(): await refresh_cloud(quiet=True)
    ui.timer(15,auto_refresh)

if __name__ in ('__main__','__mp_main__'):
    # 開發時自動重新載入：存檔 .py 後伺服器自動重啟，瀏覽器頁面會自動重新整理（APP_RELOAD=0 可關閉）
    ui.run(host='127.0.0.1',port=int(os.getenv('APP_PORT','8788')),title='家庭旅行地圖 NiceGUI',reload=os.getenv('APP_RELOAD','1')!='0',show=False)

