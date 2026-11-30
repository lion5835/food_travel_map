"""Python 地圖介面；唯一必要 JS 在 assets/bridge.js。"""
import json, os
from nicegui import ui
from config import MAP_KEY, MAP_IDS, PRESETS
from theme import MAP_STYLE
class MapView:
    def _call(self,method,*args):
        return ui.run_javascript('return window.travel.'+method+'('+','.join(json.dumps(a,ensure_ascii=True) for a in args)+')',timeout=30)
    def init(self): return self._call('init',{'key':os.getenv('GOOGLE_MAPS_KEY',MAP_KEY),'ids':MAP_IDS,'combo':PRESETS['回憶'],'style':MAP_STYLE})
    def set_type(self,value): return self._call('setType',value)
    def set_zoom(self,zoom): return self._call('setZoom',zoom)
    def set_center(self,lat,lng): return self._call('setCenter',lat,lng)
    def locate(self,zoom=16): return self._call('locate',zoom)
    def render(self,rows,colors): return self._call('render',rows,colors)
    def focus(self,place): return self._call('focus',place)
    def build(self,combo): return self._call('build',combo)
    def drain(self): return self._call('drain')
