"""Produce a private, standalone browser preview with an in-browser demo adapter."""
from pathlib import Path
import json
import sys
ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app" / "static"
html = (STATIC / "index.html").read_text()
css = (STATIC / "styles.css").read_text()
js = (STATIC / "app.js").read_text()
seed = json.loads((ROOT / "app" / "seed.json").read_text())
html = html.replace('<link rel="stylesheet" href="/static/styles.css">', '<style>\n' + css + '\n</style>')
html = html.replace('<script defer src="/static/app.js"></script>', '')
script = '<script>window.ATLAS_PREVIEW=true; window.ATLAS_SEED=' + json.dumps(seed).replace("</", "<\\/") + ';\n' + js.replace("</script", "<\\/script") + '\n</script>'
html = html.replace('</body>', script + '\n</body>')
destination = Path(sys.argv[1]) if len(sys.argv)>1 else ROOT / "atlas-preview.html"
destination.write_text('\n'.join(line.rstrip() for line in html.splitlines())+'\n')
print(destination.resolve())
