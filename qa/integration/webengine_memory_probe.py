"""Qt WebEngine renderer memory on trivial animated pages (no HRFlow, no Astra code): re-test this on any
new Qt WebEngine version before relying on the host's periodic collection (see WEBENGINE_HOST_CHECK.md).

usage: python qa/integration/webengine_memory_probe.py still|css|waapi|svg SECONDS [--gc]
--gc starts the engine with gc exposed and collects every 5 s, as the HRFlow host does.
Measured 2026-11-29 (Qt WebEngine 6.12, 60 s, no --gc): still 0, css 0.2, waapi 60.9, svg 12.9 MB/min.
The window opens on a monitor other than the primary when there is one, without taking the focus.
"""

import json
import os
import sys

os.environ["QT_QPA_PLATFORM"] = "windows"
if "--gc" in sys.argv[3:]:
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--js-flags=--expose-gc"
import psutil
from PySide6.QtCore import QEventLoop, Qt, QTimer, QUrl
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QApplication

kind, seconds, with_gc = sys.argv[1], int(sys.argv[2]), "--gc" in sys.argv[3:]
PAGES = {
    "css": """<style>body{background:#111}div{width:40px;height:40px;background:#e96;margin:8px;display:inline-block;
animation:s 2s ease-in-out infinite alternate}@keyframes s{to{transform:translateX(200px) rotate(45deg);opacity:.3}}</style>
<body>"""
    + "<div></div>" * 30,
    "waapi": """<style>body{background:#111}i{position:absolute;width:3px;height:3px;background:#fff}</style><body><script>
function star(){const p=document.createElement('i');p.style.left=Math.random()*98+'%';p.style.top=Math.random()*90+'%';
document.body.append(p);const a=p.animate([{opacity:0},{opacity:1},{opacity:0}],{duration:800+Math.random()*1200,fill:'both'});
a.onfinish=()=>{p.remove();star()}}for(let i=0;i<12;i++)star()</script>""",
    "svg": """<body style="background:#111"><svg width="900" height="300" viewBox="0 0 900 300"><path id="p" stroke="#e96"
fill="none" stroke-width="2" d="M0 150 C 300 150 600 150 900 150"/></svg><script>
const p=document.getElementById('p');(function f(t){const y=150+60*Math.sin(t/700);
p.setAttribute('d','M0 150 C 300 '+y.toFixed(2)+' 600 '+(300-y).toFixed(2)+' 900 150');requestAnimationFrame(f)})(0)</script>""",
    "still": "<body style='background:#111;color:#eee'>still page</body>",
}
psutil.Process().cpu_affinity(list(range(12)))
app = QApplication([])
other = [s for s in app.screens() if s != app.primaryScreen()]
g = (other[0] if other else app.primaryScreen()).availableGeometry()
v = QWebEngineView()
v.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
v.resize(1200, 700)
v.move(g.x() + 40, g.y() + 40)
v.setHtml(PAGES[kind], QUrl("about:blank"))
v.show()


def idle(s):
    loop = QEventLoop()
    QTimer.singleShot(int(s * 1000), loop.quit)
    loop.exec()


def renderer_mb():
    tot = 0
    for p in psutil.Process().children(recursive=True):
        try:
            if "QtWebEngineProcess" in p.name() and "--type=renderer" in " ".join(p.cmdline()):
                tot += p.memory_info().private
        except psutil.Error:
            pass
    return round(tot / 2**20, 1)


if with_gc:
    collector = QTimer()
    collector.timeout.connect(
        lambda: v.page().runJavaScript("typeof gc==='function'&&gc()", 1, lambda _r: None)
    )
    collector.start(5000)
idle(5)
series = [renderer_mb()]
for _ in range(seconds // 10):
    idle(10)
    series.append(renderer_mb())
print(
    json.dumps(
        {
            "page": kind,
            "gc": with_gc,
            "renderer_mb": series,
            "growth_mb_per_min": round((series[-1] - series[0]) / seconds * 60, 1),
        }
    )
)
v.close()
