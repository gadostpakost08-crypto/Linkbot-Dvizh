"""Собирает автономную демонстрацию из интерфейса Mini App. Настройки сервера не читаются."""
from base64 import b64encode
from pathlib import Path
import sys

demo = Path(__file__).resolve().parent
root = demo.parent
web = root / 'web'
html = (web / 'index.html').read_text()
style = (web / 'style.css').read_text() + '\n' + (demo / 'preview.css').read_text()
scripts = (demo / 'preview.js').read_text() + '\n' + (web / 'app.js').read_text()
a, rest = html.split('<!-- DEMO-START -->')
app, b = rest.split('<!-- DEMO-END -->')
fallback = """<div class="hero"><img src="/banner.jpg" alt="ДВИЖ"></div>
<div class="panel"><h2>Интерактивное демо</h2><p>Если кнопки не появились, открой этот HTML-файл в браузере с поддержкой JavaScript. Встроенный просмотрщик может отключать интерактивные элементы.</p></div>"""
app = app.replace('</main>', fallback + '</main>')
html = a + (demo / 'frame.html').read_text().replace('{{APP}}', app) + b
html = html.replace('<link rel="stylesheet" href="/style.css">','<style>' + style + '</style>')
html = html.replace('<script src="https://telegram.org/js/telegram-web-app.js?65"></script>', '')
html = html.replace('<script src="/app.js"></script>', '<script>' + scripts + '</script>')
html = html.replace('ДВИЖ · Ссылки', 'ДВИЖ · Интерактивное демо')
for f, mime in [('400Regular.woff','font/woff'),('700Bold.woff','font/woff'),('icons.webp','image/webp'),('banner.jpg','image/jpeg')]:
    binary = ((root if f == 'banner.jpg' else web) / f).read_bytes()
    html = html.replace('/' + f,'data:' + mime + ';base64,' + b64encode(binary).decode())
html = html.replace('</body>', '<!--' + (web / 'OFL.txt').read_text().replace('--','—') + '-->\n</body>')
Path(sys.argv[1] if len(sys.argv)>1 else 'DVIZH_Demo.html').write_text(html, encoding='utf-8')
