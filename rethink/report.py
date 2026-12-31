"""Publish a portable edition of the review with a local time and cost model."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent

def build_report(out):
    body = subprocess.check_output(['pandoc','--wrap=none','-f','gfm','-t','html5',
                                    str(ROOT/'README.md')]).decode('utf-8')
    heads = re.findall(r'<h2 id="([^"]+)">([^<]+)</h2>',body)
    assert len(heads)==10 and '<!-- BUDGET -->' in body
    toc=''.join(f'<a href="#{key}">{name}</a>' for key,name in heads)
    body=body.replace('<table>', '<div class="table"><table>').replace('</table>','</table></div>')
    shell=(ROOT/'report-shell.html').read_text(encoding='utf-8')
    shell,calculator=shell.split('<!-- INSERT -->')
    html=shell.replace('<!-- NAV -->',toc).replace('<!-- BODY -->',body.replace('<!-- BUDGET -->',calculator))
    out.parent.mkdir(exist_ok=True, parents=True)
    out.write_text(html,encoding='utf-8')
    return out

if __name__=='__main__':
    print(build_report(Path(sys.argv[1])))
