"""Bundle the studio models into a self-contained HTML file and CAD archive."""
import base64, json, struct, sys
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root=Path(__file__).resolve().parent

def build(out):
    dims=json.loads((out/'checks.json').read_text())
    data={}
    def enc(b):
        return base64.b64encode(b).decode('ascii')
    for c,v in dims.items():
        mesh=(out/(c+'.glb')).read_bytes()
        magic,ver,size,n=struct.unpack_from('<4sIII',mesh)
        assert magic==b'glTF' and ver==2 and size==len(mesh)
        doc=json.loads(mesh[20:20+n])
        assert doc['buffers'][0]['byteLength']==size-n-28
        bounds=doc['accessors'][::3]
        span=[round((max(a['max'][i] for a in bounds)-min(a['min'][i] for a in bounds))*1000,3)
              for i in (0,2,1)]
        assert all(abs(x-y)<.1 for x,y in zip(span,v['envelope_mm'])),span
        photo=subprocess.check_output(['convert',str(out/(c+'.png')),'-resize','1380x','-quality','90','jpg:-'])
        data[c]=dict(dim=v['envelope_mm'],glb=enc(mesh),photo='data:image/jpeg;base64,'+enc(photo))
    html=(root/'viewer.html').read_text().replace('/*DATA*/',json.dumps(data))
    for marker,path in [('RIG',root.parent/'rethink/model.js'),('PANEL',root/'control.js'),('INTERACT',root/'interact.js')]:
        html=html.replace('/*'+marker+'*/',path.read_text(encoding='utf-8'))
    (out/'forms.html').write_text(html,encoding='utf-8')
    with ZipFile(out/'models.zip','w',ZIP_DEFLATED,compresslevel=8) as z:
        for c in 'FABC':
            for ext in ('.glb','.step','.png'):
                z.write(out/(c+ext),c+ext)
        z.write(out/'checks.json','checks.json')
        for filename in ('F-clearance.json','F-spacer-study.step'):
            z.write(out/filename,filename)
        if (root/'README.md').exists():
            z.write(root/'README.md','README.md')

if __name__=='__main__':
    build(Path(sys.argv[1]))
