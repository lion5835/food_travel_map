"""集中管理外觀：CSS 仍由瀏覽器渲染。"""
from nicegui import ui
SIDEBAR_WIDTH=300
MAP_STYLE={'photoSize':44,'pinSize':20,'dotSize':16,'dotColor':'#4D9DE0'}
PRIMARY='#37B87C'
CSS = '''body {background:#f9fafb;color:#26221c;} .nicegui-content{padding:0;gap:0;} .travel-layout{display:flex;width:100%;height:calc(100dvh - 64px);gap:0;flex-wrap:nowrap;} .travel-sidebar{width:300px;min-width:250px;overflow:auto;background:white;padding:12px;} .travel-main{flex:1;min-width:0;position:relative;overflow:hidden;} #travel-map{height:100%;width:100%;} .map-tools{position:absolute;top:12px;left:12px;right:60px;z-index:5;pointer-events:none;display:flex;justify-content:space-between;align-items:flex-start;gap:8px;} .map-tools > *{pointer-events:auto;background:white;border-radius:12px;padding:4px;} @media(max-width:768px){.travel-layout{flex-direction:column;} .travel-sidebar{width:100%;height:180px;min-height:180px;} .map-tools{flex-wrap:wrap;right:52px;} }'''
def apply():
    ui.colors(primary=PRIMARY)
    ui.add_css(CSS.replace('width:300px',f'width:{SIDEBAR_WIDTH}px'))
