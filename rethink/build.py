"""Assemble a portable offline trial, no install or server required."""
from pathlib import Path
import sys

def build(out):
    root = Path(__file__).parent
    page = (root/'index.html').read_text(encoding='utf-8')
    for path in ['model.js', 'app.js', 'style.css']:
        data = (root/path).read_text(encoding='utf-8')
        if path.endswith('.js'):
            old, new = f'<script src="{path}"></script>', f'<script>\n{data}\n</script>'
        else:
            old, new = f'<link rel="stylesheet" href="{path}">', f'<style>\n{data}\n</style>'
        assert page.count(old) == 1
        page = page.replace(old, new)
    assert ' src=' not in page and ' href=' not in page
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding='utf-8')
    return out

if __name__ == '__main__':
    print(build(Path(sys.argv[1])))
